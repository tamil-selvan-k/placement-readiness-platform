"""
Seed script — creates baseline fixture data in the database.

Usage (from server/ with venv active):
    python scripts/seed.py
    python scripts/seed.py --reset   # drops all seed rows first (by email/slug)

What it creates:
  - 1 Super Admin user
  - 1 sample Institution
  - 1 Admin/Trainer user linked to that institution
  - 2 Student users linked to that institution
  - Credit wallets for both students (100 credits each)

All passwords default to the values in SEED_* env vars or the literals below.
Change them before running against a real environment.
"""

import argparse
import asyncio
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

# Allow running from project root or server/ directory
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings
from app.models.audit import AuditLog
from app.models.credit import CreditAllocationBatch, CreditTransaction, StudentCreditWallet
from app.models.enums import (
    AccountStatus,
    CreditTransactionType,
    InstitutionStatus,
    MembershipSource,
    MembershipStatus,
    ProfileStatus,
    UserRoleCode,
)
from app.models.identity import AppUser, StudentProfile, TrainerProfile, UserRole
from app.models.institution import (
    Institution,
    InstitutionTransferRequest,
    StudentInstitutionMembership,
    TrainerScopeGrant,
)
from app.models.interview_config import EvaluationRubric, InterviewConfiguration, QuestionBank
from app.models.report import ReportExport
from app.models.session import TrainingSession
from app.services.auth import hash_password

# ---------------------------------------------------------------------------
# Fixture definitions
# ---------------------------------------------------------------------------

SUPER_ADMIN = {
    "email": "superadmin@prp.com",
    "password": "SuperAdmin@123",
    "display_name": "Super Admin",
    "role": UserRoleCode.SUPER_ADMIN,
}

INSTITUTION = {
    "name": "Demo College",
    "slug": "demo-college",
    "institution_type": "engineering_college",
}

TRAINER = {
    "email": "trainer@prp.com",
    "password": "Trainer@123",
    "display_name": "Demo Trainer",
    "role": UserRoleCode.ADMIN,
}

STUDENTS = [
    {
        "email": "alice.kumar@prp.com",
        "password": "Student@123",
        "display_name": "Alice Kumar",
    },
    {
        "email": "bob.rajan@prp.com",
        "password": "Student@123",
        "display_name": "Bob Rajan",
    },
]

INITIAL_CREDITS = 5


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def get_or_create_user(
    db: AsyncSession, email: str, password: str, display_name: str
) -> tuple[AppUser, bool]:
    result = await db.execute(select(AppUser).where(AppUser.email == email))
    user = result.scalar_one_or_none()
    if user:
        return user, False
    user = AppUser(
        id=uuid.uuid4(),
        email=email,
        password_hash=hash_password(password),
        display_name=display_name,
        account_status=AccountStatus.ACTIVE,
    )
    db.add(user)
    await db.flush()
    return user, True


async def assign_role(db: AsyncSession, user_id: uuid.UUID, role: UserRoleCode) -> None:
    result = await db.execute(
        select(UserRole).where(
            UserRole.user_id == user_id,
            UserRole.role_code == role,
            UserRole.revoked_at.is_(None),
        )
    )
    if result.scalar_one_or_none():
        return
    db.add(UserRole(id=uuid.uuid4(), user_id=user_id, role_code=role))
    await db.flush()


async def ensure_student_profile(db: AsyncSession, user_id: uuid.UUID) -> None:
    result = await db.execute(
        select(StudentProfile).where(StudentProfile.user_id == user_id)
    )
    if result.scalar_one_or_none():
        return
    db.add(
        StudentProfile(
            id=uuid.uuid4(),
            user_id=user_id,
            profile_status=ProfileStatus.ACTIVE,
        )
    )
    await db.flush()


async def ensure_trainer_profile(db: AsyncSession, user_id: uuid.UUID) -> None:
    result = await db.execute(
        select(TrainerProfile).where(TrainerProfile.user_id == user_id)
    )
    if result.scalar_one_or_none():
        return
    db.add(
        TrainerProfile(
            id=uuid.uuid4(),
            user_id=user_id,
            profile_status=ProfileStatus.ACTIVE,
        )
    )
    await db.flush()


async def ensure_membership(
    db: AsyncSession, student_profile_id: uuid.UUID, institution_id: uuid.UUID
) -> None:
    result = await db.execute(
        select(StudentInstitutionMembership).where(
            StudentInstitutionMembership.student_profile_id == student_profile_id,
            StudentInstitutionMembership.institution_id == institution_id,
        )
    )
    if result.scalar_one_or_none():
        return
    db.add(
        StudentInstitutionMembership(
            id=uuid.uuid4(),
            student_profile_id=student_profile_id,
            institution_id=institution_id,
            membership_status=MembershipStatus.ACTIVE,
            membership_source=MembershipSource.REGISTRATION,
            starts_at=datetime.now(UTC),
        )
    )
    await db.flush()


async def ensure_wallet(
    db: AsyncSession, student_profile_id: uuid.UUID, credits: int
) -> None:
    result = await db.execute(
        select(StudentCreditWallet).where(
            StudentCreditWallet.student_profile_id == student_profile_id
        )
    )
    existing = result.scalar_one_or_none()
    if existing:
        # Always ensure the seed account has the expected credits.
        # Skip if a seed transaction already exists (true idempotency).
        tx_key = f"seed-initial-grant-{student_profile_id}"
        tx_exists = await db.scalar(
            select(CreditTransaction).where(CreditTransaction.idempotency_key == tx_key)
        )
        if not tx_exists:
            delta = credits - existing.balance_credits
            # Only top up — never reduce a balance that already exceeds the seed amount.
            if delta > 0:
                existing.balance_credits = credits
                existing.ledger_version += 1
                db.add(CreditTransaction(
                    id=uuid.uuid4(),
                    wallet_id=existing.id,
                    transaction_type=CreditTransactionType.INITIAL_GRANT,
                    credit_delta=delta,
                    balance_after=credits,
                    idempotency_key=tx_key,
                    created_at=datetime.now(UTC),
                ))
                await db.flush()
        return
    wallet_id = uuid.uuid4()
    wallet = StudentCreditWallet(
        id=wallet_id,
        student_profile_id=student_profile_id,
        balance_credits=credits,
        ledger_version=1,
    )
    db.add(wallet)
    await db.flush()
    db.add(CreditTransaction(
        id=uuid.uuid4(),
        wallet_id=wallet_id,
        transaction_type=CreditTransactionType.INITIAL_GRANT,
        credit_delta=credits,
        balance_after=credits,
        idempotency_key=f"seed-initial-grant-{student_profile_id}",
        created_at=datetime.now(UTC),
    ))
    await db.flush()


# ---------------------------------------------------------------------------
# Reset helpers
# ---------------------------------------------------------------------------


async def reset_seed_data(db: AsyncSession) -> None:
    """Remove rows created by this seed script (identified by known emails/slug)."""
    all_emails = (
        [SUPER_ADMIN["email"]]
        + [TRAINER["email"]]
        + [s["email"] for s in STUDENTS]
    )
    # Collect user IDs first
    result = await db.execute(select(AppUser.id).where(AppUser.email.in_(all_emails)))
    user_ids = [row[0] for row in result.fetchall()]

    # Collect student profile IDs
    sp_result = await db.execute(
        select(StudentProfile.id).where(StudentProfile.user_id.in_(user_ids))
    )
    sp_ids = [row[0] for row in sp_result.fetchall()]

    if sp_ids:
        await db.execute(
            delete(StudentCreditWallet).where(
                StudentCreditWallet.student_profile_id.in_(sp_ids)
            )
        )
        await db.execute(
            delete(StudentInstitutionMembership).where(
                StudentInstitutionMembership.student_profile_id.in_(sp_ids)
            )
        )
        await db.execute(delete(StudentProfile).where(StudentProfile.id.in_(sp_ids)))

    await db.execute(
        delete(TrainerProfile).where(TrainerProfile.user_id.in_(user_ids))
    )
    await db.execute(delete(UserRole).where(UserRole.user_id.in_(user_ids)))
    await db.execute(delete(AppUser).where(AppUser.id.in_(user_ids)))

    # Delete ALL rows that FK-reference the seed institution before dropping it.
    # Covers tables added by any user after seeding (not just seed-script rows).
    inst_result = await db.execute(
        select(Institution.id).where(Institution.slug == INSTITUTION["slug"])
    )
    inst_id = inst_result.scalar_one_or_none()
    if inst_id:
        # Nullable FK tables (set institution_id = NULL or delete rows)
        await db.execute(delete(AuditLog).where(AuditLog.institution_id == inst_id))
        await db.execute(delete(ReportExport).where(ReportExport.institution_id == inst_id))
        await db.execute(delete(InterviewConfiguration).where(InterviewConfiguration.institution_id == inst_id))
        await db.execute(delete(QuestionBank).where(QuestionBank.institution_id == inst_id))
        await db.execute(delete(EvaluationRubric).where(EvaluationRubric.institution_id == inst_id))
        await db.execute(delete(CreditAllocationBatch).where(CreditAllocationBatch.target_institution_id == inst_id))
        await db.execute(delete(CreditTransaction).where(CreditTransaction.originating_institution_id == inst_id))
        await db.execute(delete(TrainerScopeGrant).where(TrainerScopeGrant.institution_id == inst_id))
        await db.execute(delete(InstitutionTransferRequest).where(InstitutionTransferRequest.target_institution_id == inst_id))
        # NOT NULL FK tables
        await db.execute(delete(TrainingSession).where(TrainingSession.institution_id == inst_id))
        # Memberships (must come after membership-dependent tables above)
        await db.execute(
            delete(StudentInstitutionMembership).where(
                StudentInstitutionMembership.institution_id == inst_id
            )
        )
        await db.execute(delete(Institution).where(Institution.id == inst_id))

    await db.flush()
    print("  reset: seed rows removed")


# ---------------------------------------------------------------------------
# Main seed
# ---------------------------------------------------------------------------


async def seed(reset: bool = False) -> None:
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)  # type: ignore[call-overload]

    async with async_session() as db, db.begin():
            if reset:
                await reset_seed_data(db)

            # --- Super Admin ---
            admin, created = await get_or_create_user(db, **{k: v for k, v in SUPER_ADMIN.items() if k != "role"})
            await assign_role(db, admin.id, UserRoleCode(SUPER_ADMIN["role"]))
            print(f"  {'created' if created else 'exists '} super_admin: {admin.email}")

            # --- Institution ---
            inst_result = await db.execute(
                select(Institution).where(Institution.slug == INSTITUTION["slug"])
            )
            institution = inst_result.scalar_one_or_none()
            if not institution:
                institution = Institution(
                    id=uuid.uuid4(),
                    institution_status=InstitutionStatus.ACTIVE,
                    **INSTITUTION,
                )
                db.add(institution)
                await db.flush()
                print(f"  created  institution: {institution.slug}")
            else:
                print(f"  exists   institution: {institution.slug}")

            # --- Trainer ---
            trainer, created = await get_or_create_user(db, **{k: v for k, v in TRAINER.items() if k != "role"})
            await assign_role(db, trainer.id, UserRoleCode(TRAINER["role"]))
            await ensure_trainer_profile(db, trainer.id)
            print(f"  {'created' if created else 'exists '} trainer:    {trainer.email}")

            # --- Students ---
            for s_data in STUDENTS:
                student, created = await get_or_create_user(db, **s_data)
                await assign_role(db, student.id, UserRoleCode.STUDENT)
                await ensure_student_profile(db, student.id)

                # Fetch profile id for membership + wallet
                sp_result = await db.execute(
                    select(StudentProfile.id).where(StudentProfile.user_id == student.id)
                )
                sp_id = sp_result.scalar_one()

                await ensure_membership(db, sp_id, institution.id)
                await ensure_wallet(db, sp_id, INITIAL_CREDITS)
                print(f"  {'created' if created else 'exists '} student:    {student.email}  ({INITIAL_CREDITS} credits)")

    await engine.dispose()
    print("\nSeed complete.")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed baseline fixture data")
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Remove existing seed rows before inserting",
    )
    args = parser.parse_args()
    asyncio.run(seed(reset=args.reset))
