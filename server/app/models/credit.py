"""Credit management domain models: wallets, policies, batches, transactions, requests."""

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import TIMESTAMP
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.enums import (
    CreditBatchSource,
    CreditBatchStatus,
    CreditRequestStatus,
    CreditTransactionType,
)


class StudentCreditWallet(Base):
    __tablename__ = "student_credit_wallet"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_profile_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=False, unique=True
    )
    balance_credits: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    ledger_version: Mapped[int] = mapped_column(
        sa.BigInteger, nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    updated_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )


class CreditPolicyVersion(Base):
    __tablename__ = "credit_policy_version"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    version_number: Mapped[int] = mapped_column(sa.Integer, nullable=False, unique=True)
    initial_self_service_credits: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("5")
    )
    effective_from: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False
    )
    effective_until: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    created_by_user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False
    )
    change_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index("ix_credit_policy_version_effective", "effective_from", "effective_until"),
    )


class CreditAllocationBatch(Base):
    __tablename__ = "credit_allocation_batch"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    target_institution_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    target_student_profile_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_profile.id"), nullable=True
    )
    student_group_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("student_group.id"), nullable=True
    )
    credit_policy_version_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("credit_policy_version.id"), nullable=True
    )
    batch_source: Mapped[CreditBatchSource] = mapped_column(
        sa.Enum(CreditBatchSource, name="credit_batch_source", create_constraint=False, native_enum=False),
        nullable=False,
    )
    allocated_by_user_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=False
    )
    credits_per_student: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    target_count: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    batch_status: Mapped[CreditBatchStatus] = mapped_column(
        sa.Enum(CreditBatchStatus, name="credit_batch_status", create_constraint=False, native_enum=False),
        nullable=False,
        server_default="PENDING",
    )
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("ix_credit_alloc_batch_institution", "target_institution_id", "created_at"),
        Index("ix_credit_alloc_batch_profile", "target_student_profile_id", "created_at"),
        Index("ix_credit_alloc_batch_group", "student_group_id", "created_at"),
        Index("ix_credit_alloc_batch_policy", "credit_policy_version_id"),
    )


class CreditTransaction(Base):
    """Participates in composite ref:
    - credit_transaction.(reversal_of_transaction_id, wallet_id) > credit_transaction.(id, wallet_id) — P5.2
    """

    __tablename__ = "credit_transaction"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    wallet_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_credit_wallet.id"), nullable=False
    )
    allocation_batch_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("credit_allocation_batch.id"), nullable=True
    )
    credit_request_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("credit_request.id"), nullable=True
    )
    interview_attempt_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("interview_attempt.id"), nullable=True
    )
    # Composite Ref: (reversal_of_transaction_id, wallet_id) must match credit_transaction.(id, wallet_id) — enforced in P5.2
    reversal_of_transaction_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("credit_transaction.id"), nullable=True
    )
    transaction_type: Mapped[CreditTransactionType] = mapped_column(
        sa.Enum(
            CreditTransactionType,
            name="credit_transaction_type",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
    )
    credit_delta: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    balance_after: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    originating_institution_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("institution.id"), nullable=True
    )
    idempotency_key: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("app_user.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        UniqueConstraint("id", "wallet_id", name="uq_credit_transaction_id_wallet"),
        Index("ix_credit_transaction_wallet_created", "wallet_id", "created_at"),
        Index("ix_credit_transaction_attempt_type", "interview_attempt_id", "transaction_type"),
        Index("ix_credit_transaction_batch", "allocation_batch_id"),
        Index("ix_credit_transaction_request", "credit_request_id"),
        Index("ix_credit_transaction_reversal", "reversal_of_transaction_id"),
        Index("ix_credit_transaction_institution", "originating_institution_id", "created_at"),
    )


class CreditRequest(Base):
    __tablename__ = "credit_request"

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, primary_key=True, server_default=text("gen_random_uuid()")
    )
    student_institution_membership_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid, ForeignKey("student_institution_membership.id"), nullable=False
    )
    requested_credits: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    request_status: Mapped[CreditRequestStatus] = mapped_column(
        sa.Enum(
            CreditRequestStatus,
            name="credit_request_status",
            create_constraint=False,
            native_enum=False,
        ),
        nullable=False,
        server_default="PENDING",
    )
    reviewed_by_trainer_id: Mapped[uuid.UUID | None] = mapped_column(
        sa.Uuid, ForeignKey("trainer_profile.id"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        TIMESTAMP(timezone=True), nullable=True
    )
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    submitted_at: Mapped[datetime] = mapped_column(
        TIMESTAMP(timezone=True), nullable=False, server_default=text("now()")
    )

    __table_args__ = (
        Index(
            "ix_credit_request_membership_status",
            "student_institution_membership_id",
            "request_status",
            "submitted_at",
        ),
        Index("ix_credit_request_trainer_status", "reviewed_by_trainer_id", "request_status"),
    )
