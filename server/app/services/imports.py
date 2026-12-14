"""Student CSV import service."""

import csv
import io
import uuid
from datetime import datetime, timezone

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.exceptions import NotFoundError, ValidationError
from app.models.enums import ImportStatus
from app.models.session import StudentImportJob, TrainingSession
from app.schemas.sessions import ImportJobResponse, ImportPreviewResponse, ImportPreviewRow

REQUIRED_COLUMNS = {"email", "display_name"}


async def upload_import_csv(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
    trainer_profile_id: uuid.UUID,
    file: UploadFile,
    student_group_id: uuid.UUID | None = None,
) -> ImportPreviewResponse:
    """Upload a CSV, validate rows, and return a preview. Creates a StudentImportJob row."""
    # Validate session belongs to institution
    s_result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if s_result.scalar_one_or_none() is None:
        raise NotFoundError("TrainingSession", str(session_id))

    content_bytes = await file.read()
    try:
        content = content_bytes.decode("utf-8-sig")  # handle BOM
    except UnicodeDecodeError as err:
        raise ValidationError("CSV file must be UTF-8 encoded") from err

    reader = csv.DictReader(io.StringIO(content))
    if reader.fieldnames is None:
        raise ValidationError("CSV file has no headers")

    headers = {h.strip().lower() for h in reader.fieldnames}
    missing = REQUIRED_COLUMNS - headers
    if missing:
        raise ValidationError(f"CSV missing required columns: {', '.join(sorted(missing))}")

    # Store the file first
    from app.services.files import upload_file as _upload

    # Re-create an UploadFile-like for the file service
    file.file.seek(0)
    file_asset = await _upload(db, file, None)  # type: ignore[arg-type]

    # Parse rows
    rows: list[ImportPreviewRow] = []
    seen_emails: set[str] = set()
    for i, row in enumerate(reader, start=1):
        email = row.get("email", "").strip()
        display_name = row.get("display_name", "").strip()
        error: str | None = None

        if not email:
            error = "email is required"
        elif "@" not in email:
            error = "email is invalid"
        elif not display_name:
            error = "display_name is required"
        elif email.lower() in seen_emails:
            error = "duplicate email in CSV"
        else:
            seen_emails.add(email.lower())

        rows.append(
            ImportPreviewRow(
                row_number=i,
                email=email,
                display_name=display_name,
                is_valid=error is None,
                error=error,
            )
        )

    valid_rows = sum(1 for r in rows if r.is_valid)
    invalid_rows = len(rows) - valid_rows

    # Create import job
    idempotency_key = str(uuid.uuid4())
    job = StudentImportJob(
        training_session_id=session_id,
        student_group_id=student_group_id,
        uploaded_file_asset_id=file_asset.id,
        created_by_trainer_id=trainer_profile_id,
        import_status=ImportStatus.VALIDATING,
        idempotency_key=idempotency_key,
        total_rows=len(rows),
        succeeded_rows=0,
        failed_rows=0,
        created_at=datetime.now(timezone.utc),
    )
    db.add(job)
    await db.commit()
    await db.refresh(job)

    return ImportPreviewResponse(
        job_id=job.id,
        total_rows=len(rows),
        valid_rows=valid_rows,
        invalid_rows=invalid_rows,
        rows=rows,
    )


async def execute_import(
    db: AsyncSession,
    session_id: uuid.UUID,
    institution_id: uuid.UUID,
    job_id: uuid.UUID,
    trainer_profile_id: uuid.UUID,
) -> ImportJobResponse:
    """Execute a previously validated import job."""
    # Validate session
    s_result = await db.execute(
        select(TrainingSession).where(
            TrainingSession.id == session_id,
            TrainingSession.institution_id == institution_id,
        )
    )
    if s_result.scalar_one_or_none() is None:
        raise NotFoundError("TrainingSession", str(session_id))

    j_result = await db.execute(
        select(StudentImportJob).where(
            StudentImportJob.id == job_id,
            StudentImportJob.training_session_id == session_id,
        )
    )
    job = j_result.scalar_one_or_none()
    if job is None:
        raise NotFoundError("ImportJob", str(job_id))

    if job.import_status not in (ImportStatus.VALIDATING, ImportStatus.UPLOADED):
        raise ValidationError(f"Import job is not in a runnable state: {job.import_status.value}")

    # Mark as processing
    now = datetime.now(timezone.utc)
    job.import_status = ImportStatus.PROCESSING
    job.started_at = now
    await db.flush()

    # Read the uploaded CSV
    from app.models.file import FileAsset

    fa = await db.get(FileAsset, job.uploaded_file_asset_id)
    if fa is None:
        job.import_status = ImportStatus.FAILED
        await db.commit()
        raise NotFoundError("FileAsset", str(job.uploaded_file_asset_id))

    import os

    file_path = os.path.join("/tmp/uploads", f"{fa.object_key.replace('/', '_')}")
    try:
        with open(file_path, "rb") as f:
            content = f.read().decode("utf-8-sig")
    except (OSError, UnicodeDecodeError) as err:
        job.import_status = ImportStatus.FAILED
        await db.commit()
        raise ValidationError("Could not read uploaded CSV file") from err

    reader = csv.DictReader(io.StringIO(content))
    rows = list(reader)

    succeeded = 0
    failed = 0

    for row in rows:
        email = row.get("email", "").strip()
        display_name = row.get("display_name", "").strip()
        if not email or "@" not in email or not display_name:
            failed += 1
            continue

        try:
            # Import student: register or find existing, then enroll
            from app.models.enums import AccountStatus, MembershipSource, ProfileStatus
            from app.models.identity import AppUser, StudentProfile
            from app.models.institution import StudentInstitutionMembership
            from app.models.session import SessionEnrollment
            from app.services.auth import hash_password

            # Find or create user
            user_result = await db.execute(
                select(AppUser).where(AppUser.email == email)
            )
            user = user_result.scalar_one_or_none()
            if user is None:
                import secrets

                user = AppUser(
                    email=email,
                    password_hash=hash_password(secrets.token_urlsafe(16)),
                    display_name=display_name,
                    account_status=AccountStatus.ACTIVE,
                )
                db.add(user)
                await db.flush()

                from app.models.enums import UserRoleCode
                from app.models.identity import UserRole

                role = UserRole(user_id=user.id, role_code=UserRoleCode.STUDENT)
                db.add(role)

                sp = StudentProfile(user_id=user.id, profile_status=ProfileStatus.ACTIVE)
                db.add(sp)
                await db.flush()
            else:
                sp_result = await db.execute(
                    select(StudentProfile).where(StudentProfile.user_id == user.id)
                )
                sp_or_none = sp_result.scalar_one_or_none()
                if sp_or_none is None:
                    from app.models.enums import ProfileStatus as _PS

                    sp = StudentProfile(user_id=user.id, profile_status=_PS.ACTIVE)
                    db.add(sp)
                    await db.flush()
                else:
                    sp = sp_or_none

            # Create/get institution membership
            existing_mb = await db.execute(
                select(StudentInstitutionMembership).where(
                    StudentInstitutionMembership.student_profile_id == sp.id,
                    StudentInstitutionMembership.institution_id == institution_id,
                    StudentInstitutionMembership.membership_status == "ACTIVE",
                )
            )
            mb = existing_mb.scalar_one_or_none()
            if mb is None:
                mb = StudentInstitutionMembership(
                    student_profile_id=sp.id,
                    institution_id=institution_id,
                    starts_at=now,
                    membership_status="ACTIVE",
                    membership_source=MembershipSource.REGISTRATION,
                )
                db.add(mb)
                await db.flush()

            # Create/get session enrollment
            enroll_result = await db.execute(
                select(SessionEnrollment).where(
                    SessionEnrollment.training_session_id == session_id,
                    SessionEnrollment.student_institution_membership_id == mb.id,
                    SessionEnrollment.membership_status == "ACTIVE",
                )
            )
            se = enroll_result.scalar_one_or_none()
            if se is None:
                se = SessionEnrollment(
                    training_session_id=session_id,
                    student_institution_membership_id=mb.id,
                    membership_status="ACTIVE",
                    enrolled_at=now,
                    created_at=now,
                    source_import_job_id=job.id,
                )
                db.add(se)
                await db.flush()

            # Create group membership if group is specified
            if job.student_group_id is not None:
                from app.models.session import GroupMembership

                dup = await db.execute(
                    select(GroupMembership).where(
                        GroupMembership.student_group_id == job.student_group_id,
                        GroupMembership.session_enrollment_id == se.id,
                        GroupMembership.membership_status == "ACTIVE",
                    )
                )
                if dup.scalar_one_or_none() is None:
                    gm = GroupMembership(
                        student_group_id=job.student_group_id,
                        session_enrollment_id=se.id,
                        membership_status="ACTIVE",
                        joined_at=now,
                        created_at=now,
                    )
                    db.add(gm)

            succeeded += 1
        except Exception:
            failed += 1

    job.succeeded_rows = succeeded
    job.failed_rows = failed
    job.completed_at = datetime.now(timezone.utc)
    job.import_status = (
        ImportStatus.COMPLETED if failed == 0 else ImportStatus.PARTIALLY_FAILED
    )
    await db.commit()
    await db.refresh(job)
    return _job_to_response(job)


def _job_to_response(job: StudentImportJob) -> ImportJobResponse:
    return ImportJobResponse(
        id=job.id,
        training_session_id=job.training_session_id,
        student_group_id=job.student_group_id,
        import_status=job.import_status.value,
        total_rows=job.total_rows,
        succeeded_rows=job.succeeded_rows,
        failed_rows=job.failed_rows,
        created_at=job.created_at,
    )
