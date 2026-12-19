"""
Demo data seed script — inserts interview-specific fixtures.

Run AFTER scripts/seed.py (requires base users + institution to exist).

Usage (from server/ with venv active):
    python scripts/seed_demo_data.py

Idempotent: safe to run multiple times. Skips rows that already exist.

Creates:
  - 5 job roles (SWE Backend, SWE Frontend, Data Scientist, PM, DevOps)
  - 1 evaluation rubric (Standard Software Interview Rubric)
  - 5 interview configurations linked to Demo College institution
  - 2 question banks (General SWE, Data Science Fundamentals)
  - 14 questions across both banks
  - 6 learning resources
"""

import asyncio
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from typing import cast

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.models.enums import (
    BankStatus,
    ConfigurationScope,
    ConfigurationStatus,
    DifficultyLevel,
    QuestionBankScope,
    QuestionStatus,
    QuestionType,
    ResourceType,
    RubricStatus,
)
from app.models.identity import AppUser
from app.models.institution import Institution
from app.models.interview_config import (
    EvaluationRubric,
    InterviewConfiguration,
    JobRole,
    Question,
    QuestionBank,
    QuestionBankItem,
)
from app.models.recommendation import LearningResource

# ---------------------------------------------------------------------------
# Fixture data
# ---------------------------------------------------------------------------

JOB_ROLES = [
    {
        "role_key": "swe-backend",
        "display_name": "Software Engineer — Backend",
        "description": "Backend development with focus on APIs, databases and distributed systems.",
        "seniority_level": "MID",
    },
    {
        "role_key": "swe-frontend",
        "display_name": "Software Engineer — Frontend",
        "description": "Frontend development with React, TypeScript and modern web tooling.",
        "seniority_level": "MID",
    },
    {
        "role_key": "data-scientist",
        "display_name": "Data Scientist",
        "description": "Machine learning, statistical analysis and data-driven product insights.",
        "seniority_level": "MID",
    },
    {
        "role_key": "product-manager",
        "display_name": "Product Manager",
        "description": "Product strategy, roadmap planning and cross-functional leadership.",
        "seniority_level": "MID",
    },
    {
        "role_key": "devops-engineer",
        "display_name": "DevOps Engineer",
        "description": "CI/CD pipelines, cloud infrastructure, monitoring and reliability.",
        "seniority_level": "MID",
    },
]

RUBRIC_DIMENSIONS = [
    {
        "code": "TECH_ACCURACY",
        "name": "Technical Accuracy",
        "weight": 0.40,
        "description": "Correctness of technical knowledge and solutions",
    },
    {
        "code": "PROBLEM_SOLVING",
        "name": "Problem Solving",
        "weight": 0.30,
        "description": "Structured approach to breaking down and solving problems",
    },
    {
        "code": "COMM_CLARITY",
        "name": "Communication Clarity",
        "weight": 0.20,
        "description": "Clear explanation of thought process and ideas",
    },
    {
        "code": "BEHAVIOURAL",
        "name": "Behavioural Competency",
        "weight": 0.10,
        "description": "Real examples demonstrating soft skills and teamwork",
    },
]

# question_key, question_type, difficulty_level, question_text, reference_answer, tags (stored in expected_answer_criteria)
SWE_QUESTIONS = [
    (
        "swe-stack-vs-queue",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.EASY,
        "Explain the difference between a stack and a queue.",
        "A stack is LIFO (Last In First Out): push adds to the top, pop removes from the top. "
        "A queue is FIFO (First In First Out): enqueue adds to the rear, dequeue removes from the front. "
        "Stack use cases: function call stack, undo operations. Queue use cases: task scheduling, BFS.",
        ["data-structures", "fundamentals"],
    ),
    (
        "swe-binary-search-complexity",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.MEDIUM,
        "What is the time complexity of binary search and why?",
        "O(log n). Binary search halves the search space at each step. With n elements, "
        "it takes at most log₂(n) comparisons to find the target or confirm it is absent. "
        "Space complexity is O(1) iteratively, O(log n) recursively due to call stack.",
        ["algorithms", "complexity", "searching"],
    ),
    (
        "swe-prod-debug",
        QuestionType.EXPERIENCE,
        DifficultyLevel.MEDIUM,
        "Describe a time you debugged a difficult production issue.",
        "Strong answers follow the STAR format: Situation (what was broken, impact), "
        "Task (your responsibility), Action (systematic steps: logs, metrics, hypothesis, isolation), "
        "Result (fix deployed, incident post-mortem, preventive measures added).",
        ["behavioural", "debugging", "production"],
    ),
    (
        "swe-url-shortener-design",
        QuestionType.SYSTEM_DESIGN,
        DifficultyLevel.HARD,
        "How would you design a URL shortener service?",
        "Cover: requirements (read-heavy, low latency), data model (short_code → long_url), "
        "encoding strategy (base62 or hash + collision handling), storage (key-value store like Redis + DB), "
        "scalability (CDN for reads, sharding), analytics (click tracking async), "
        "API endpoints (POST /shorten, GET /{code}), 301 vs 302 redirects.",
        ["system-design", "scalability", "databases"],
    ),
    (
        "swe-solid-principles",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.HARD,
        "What are SOLID principles? Give an example of each.",
        "S — Single Responsibility: a class has one reason to change. "
        "O — Open/Closed: open for extension, closed for modification (use interfaces). "
        "L — Liskov Substitution: subtypes must be substitutable for base types. "
        "I — Interface Segregation: many specific interfaces > one general interface. "
        "D — Dependency Inversion: depend on abstractions, not concretions.",
        ["oop", "design-principles", "solid"],
    ),
    (
        "swe-learn-new-tech",
        QuestionType.BEHAVIOURAL,
        DifficultyLevel.EASY,
        "Tell me about a time you had to learn a new technology quickly.",
        "Strong answers show: concrete technology named, timeline, learning approach "
        "(docs, tutorials, small project), how it was applied, and reflection on what worked.",
        ["behavioural", "learning", "adaptability"],
    ),
    (
        "swe-sql-vs-nosql",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.MEDIUM,
        "What is the difference between SQL and NoSQL databases?",
        "SQL: relational, ACID, schema-on-write, strong consistency, vertical scaling. "
        "NoSQL: document/key-value/column/graph, BASE, schema-on-read, horizontal scaling, "
        "eventual consistency. When to use: SQL for complex queries and transactions; "
        "NoSQL for massive scale, flexible schema, or specific access patterns.",
        ["databases", "sql", "nosql"],
    ),
    (
        "swe-tech-disagreement",
        QuestionType.BEHAVIOURAL,
        DifficultyLevel.MEDIUM,
        "How do you handle disagreements with teammates about technical decisions?",
        "Look for: data-driven approach (benchmarks, prototypes), active listening, "
        "willingness to defer to others' expertise, escalation path when stuck, "
        "documenting the decision and rationale regardless of outcome.",
        ["behavioural", "teamwork", "communication"],
    ),
]

DS_QUESTIONS = [
    (
        "ds-bias-variance",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.MEDIUM,
        "What is the bias-variance tradeoff?",
        "Bias: error from wrong assumptions (underfitting). "
        "Variance: error from sensitivity to small fluctuations (overfitting). "
        "As model complexity increases, bias decreases and variance increases. "
        "Optimal model minimises total error = bias² + variance + irreducible noise.",
        ["machine-learning", "model-evaluation", "theory"],
    ),
    (
        "ds-overfitting",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.MEDIUM,
        "Explain overfitting and how to prevent it.",
        "Overfitting: model memorises training data, fails to generalise. "
        "Prevention: more training data, regularisation (L1/L2), dropout, early stopping, "
        "simpler model, cross-validation, data augmentation.",
        ["machine-learning", "regularisation", "generalisation"],
    ),
    (
        "ds-cross-validation",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.EASY,
        "What is cross-validation and why do we use it?",
        "CV splits data into k folds, trains on k-1 folds and validates on the held-out fold, "
        "repeating k times and averaging metrics. Use it to get a reliable estimate of "
        "generalisation performance without wasting data on a fixed validation set.",
        ["model-evaluation", "validation", "statistics"],
    ),
    (
        "ds-missing-data",
        QuestionType.SCENARIO,
        DifficultyLevel.MEDIUM,
        "How would you handle missing data in a dataset?",
        "First understand why data is missing (MCAR/MAR/MNAR). "
        "Options: deletion (listwise/pairwise), imputation (mean/median/mode, KNN, model-based), "
        "indicator variable, or leaving as-is for tree-based models. "
        "Choice depends on missingness mechanism and downstream model.",
        ["data-cleaning", "imputation", "preprocessing"],
    ),
    (
        "ds-precision-recall",
        QuestionType.FUNDAMENTAL,
        DifficultyLevel.HARD,
        "Explain the difference between precision and recall.",
        "Precision = TP / (TP + FP): of all predicted positives, how many are truly positive. "
        "Recall = TP / (TP + FN): of all actual positives, how many did the model find. "
        "Tradeoff: raising threshold increases precision, reduces recall. "
        "F1 = harmonic mean of both. Use precision when false positives are costly; "
        "recall when false negatives are costly (e.g. disease detection).",
        ["metrics", "classification", "evaluation"],
    ),
    (
        "ds-proud-project",
        QuestionType.PROJECT,
        DifficultyLevel.EASY,
        "Describe a data project you're proud of.",
        "Strong answers cover: problem statement, data sources and size, "
        "preprocessing steps, model/analysis choice and why, evaluation metrics, "
        "results and business impact, what was learned or would be done differently.",
        ["behavioural", "project", "portfolio"],
    ),
]

INTERVIEW_CONFIGS = [
    {
        "name": "Software Engineer — Backend Interview",
        "role_key": "swe-backend",
        "duration_minutes": 45,
        "difficulty": DifficultyLevel.MEDIUM,
        "max_followups": 2,
    },
    {
        "name": "Software Engineer — Frontend Interview",
        "role_key": "swe-frontend",
        "duration_minutes": 45,
        "difficulty": DifficultyLevel.MEDIUM,
        "max_followups": 2,
    },
    {
        "name": "Data Scientist Interview",
        "role_key": "data-scientist",
        "duration_minutes": 60,
        "difficulty": DifficultyLevel.HARD,
        "max_followups": 3,
    },
    {
        "name": "Product Manager Interview",
        "role_key": "product-manager",
        "duration_minutes": 45,
        "difficulty": DifficultyLevel.MEDIUM,
        "max_followups": 2,
    },
    {
        "name": "DevOps Engineer Interview",
        "role_key": "devops-engineer",
        "duration_minutes": 40,
        "difficulty": DifficultyLevel.MEDIUM,
        "max_followups": 2,
    },
]

LEARNING_RESOURCES = [
    {
        "title": "CS Fundamentals — Data Structures",
        "description": "Comprehensive guide to arrays, linked lists, trees, graphs and hash tables with complexity analysis.",
        "resource_type": ResourceType.COURSE,
        "provider_name": "PlaceReady Learn",
        "resource_url": "https://learn.placeready.io/cs-fundamentals",
        "difficulty_level": DifficultyLevel.EASY,
        "estimated_minutes": 180,
    },
    {
        "title": "System Design Primer",
        "description": "Step-by-step approach to designing scalable distributed systems for interview scenarios.",
        "resource_type": ResourceType.DOCUMENTATION,
        "provider_name": "PlaceReady Learn",
        "resource_url": "https://learn.placeready.io/system-design",
        "difficulty_level": DifficultyLevel.HARD,
        "estimated_minutes": 240,
    },
    {
        "title": "Behavioural Interview Guide — STAR Method",
        "description": "Master the Situation-Task-Action-Result framework with worked examples for common questions.",
        "resource_type": ResourceType.ARTICLE,
        "provider_name": "PlaceReady Learn",
        "resource_url": "https://learn.placeready.io/star-method",
        "difficulty_level": DifficultyLevel.EASY,
        "estimated_minutes": 45,
    },
    {
        "title": "Python for Data Science",
        "description": "Hands-on course covering NumPy, Pandas, Scikit-learn and data visualisation essentials.",
        "resource_type": ResourceType.COURSE,
        "provider_name": "PlaceReady Learn",
        "resource_url": "https://learn.placeready.io/python-data-science",
        "difficulty_level": DifficultyLevel.MEDIUM,
        "estimated_minutes": 300,
    },
    {
        "title": "Communication Skills for Engineers",
        "description": "Techniques for clear technical communication: explaining complex concepts, structuring answers.",
        "resource_type": ResourceType.VIDEO,
        "provider_name": "PlaceReady Learn",
        "resource_url": "https://learn.placeready.io/comm-skills",
        "difficulty_level": DifficultyLevel.EASY,
        "estimated_minutes": 90,
    },
    {
        "title": "Resume Writing for Tech Roles",
        "description": "ATS-friendly resume templates and tips for highlighting projects, impact and skills effectively.",
        "resource_type": ResourceType.ARTICLE,
        "provider_name": "PlaceReady Learn",
        "resource_url": "https://learn.placeready.io/resume-writing",
        "difficulty_level": DifficultyLevel.EASY,
        "estimated_minutes": 30,
    },
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


async def get_institution(db: AsyncSession) -> Institution | None:
    result = await db.execute(select(Institution).where(Institution.slug == "demo-college"))
    return result.scalar_one_or_none()


async def get_trainer_user(db: AsyncSession) -> AppUser | None:
    result = await db.execute(select(AppUser).where(AppUser.email == "trainer@prp.com"))
    return result.scalar_one_or_none()


async def upsert_job_roles(db: AsyncSession) -> dict[str, JobRole]:
    inserted = 0
    skipped = 0
    roles: dict[str, JobRole] = {}
    for data in JOB_ROLES:
        result = await db.execute(select(JobRole).where(JobRole.role_key == data["role_key"]))
        role = result.scalar_one_or_none()
        if role:
            skipped += 1
        else:
            role = JobRole(
                id=uuid.uuid4(),
                role_key=data["role_key"],
                display_name=data["display_name"],
                description=data["description"],
                seniority_level=data["seniority_level"],
                is_active=True,
            )
            db.add(role)
            await db.flush()
            inserted += 1
        roles[data["role_key"]] = role
    print(f"  job_role: {inserted} inserted, {skipped} already existed")
    return roles


async def upsert_rubric(
    db: AsyncSession, institution: Institution, trainer: AppUser
) -> EvaluationRubric:
    rubric_name = "Standard Software Interview Rubric"
    result = await db.execute(
        select(EvaluationRubric).where(EvaluationRubric.name == rubric_name)
    )
    rubric = result.scalar_one_or_none()
    if rubric:
        print("  evaluation_rubric: 0 inserted, 1 already existed")
        return rubric
    now = datetime.now(UTC)
    rubric = EvaluationRubric(
        id=uuid.uuid4(),
        name=rubric_name,
        institution_id=institution.id,
        rubric_status=RubricStatus.PUBLISHED,
        created_by_user_id=trainer.id,
        revision_number=1,
        evaluation_logic_version="RUBRIC_LOGIC_V1",
        dimensions=RUBRIC_DIMENSIONS,
        published_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(rubric)
    await db.flush()
    print("  evaluation_rubric: 1 inserted, 0 already existed")
    return rubric


async def upsert_interview_configs(
    db: AsyncSession,
    institution: Institution,
    trainer: AppUser,
    job_roles: dict[str, JobRole],
    rubric: EvaluationRubric,
) -> None:
    inserted = 0
    skipped = 0
    now = datetime.now(UTC)
    for cfg in INTERVIEW_CONFIGS:
        result = await db.execute(
            select(InterviewConfiguration).where(
                InterviewConfiguration.name == cfg["name"],
                InterviewConfiguration.institution_id == institution.id,
            )
        )
        existing = result.scalar_one_or_none()
        if existing:
            skipped += 1
            continue
        config = InterviewConfiguration(
            id=uuid.uuid4(),
            name=cfg["name"],
            scope_type=ConfigurationScope.INSTITUTION,
            institution_id=institution.id,
            configuration_status=ConfigurationStatus.ACTIVE,
            created_by_user_id=trainer.id,
            default_duration_minutes=cfg["duration_minutes"],
            difficulty_level=cfg["difficulty"],
            max_followups_per_question=cast("int", cfg["max_followups"]),
            max_followups_per_section=cast("int", cfg["max_followups"]) * 2,
            evaluation_rubric_id=rubric.id,
            technical_weight=0.98,
            communication_weight=0.02,
            behavioural_in_overall=False,
            scoring_formula_version="TECH_98_COMM_02_V1",
            technical_enabled=True,
            communication_enabled=True,
            coding_enabled=True,
            system_design_enabled=True,
            behavioural_enabled=True,
            core_concepts_enabled=True,
            revision_number=1,
            schema_version=1,
            published_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(config)
        await db.flush()
        inserted += 1
    print(f"  interview_configuration: {inserted} inserted, {skipped} already existed")


async def upsert_global_config(
    db: AsyncSession,
    trainer: AppUser,
    rubric: EvaluationRubric,
) -> None:
    """Seed one GLOBAL-scoped fallback configuration so any student can start an interview."""
    now = datetime.now(UTC)
    result = await db.execute(
        select(InterviewConfiguration).where(
            InterviewConfiguration.scope_type == ConfigurationScope.GLOBAL,
            InterviewConfiguration.configuration_status == ConfigurationStatus.ACTIVE,
        )
    )
    if result.scalar_one_or_none():
        print("  global_config: already existed")
        return
    db.add(InterviewConfiguration(
        id=uuid.uuid4(),
        name="General Software Interview (Global)",
        scope_type=ConfigurationScope.GLOBAL,
        institution_id=None,
        configuration_status=ConfigurationStatus.ACTIVE,
        created_by_user_id=trainer.id,
        default_duration_minutes=45,
        difficulty_level="MEDIUM",
        max_followups_per_question=2,
        max_followups_per_section=4,
        evaluation_rubric_id=rubric.id,
        technical_weight=0.98,
        communication_weight=0.02,
        behavioural_in_overall=False,
        scoring_formula_version="TECH_98_COMM_02_V1",
        technical_enabled=True,
        communication_enabled=True,
        coding_enabled=True,
        system_design_enabled=True,
        behavioural_enabled=True,
        core_concepts_enabled=True,
        revision_number=1,
        schema_version=1,
        published_at=now,
        created_at=now,
        updated_at=now,
    ))
    await db.flush()
    print("  global_config: 1 inserted")


async def upsert_question_banks(
    db: AsyncSession,
    institution: Institution,
    trainer: AppUser,
) -> "tuple[QuestionBank, QuestionBank]":
    now = datetime.now(UTC)
    banks = []
    inserted = 0
    skipped = 0
    for name in ["General Software Engineering", "Data Science Fundamentals"]:
        result = await db.execute(select(QuestionBank).where(QuestionBank.name == name))
        bank = result.scalar_one_or_none()
        if bank:
            skipped += 1
        else:
            bank = QuestionBank(
                id=uuid.uuid4(),
                name=name,
                description=f"Curated question bank for {name} interviews.",
                scope_type=QuestionBankScope.INSTITUTION,
                institution_id=institution.id,
                created_by_user_id=trainer.id,
                bank_status=BankStatus.PUBLISHED,
                bank_key=uuid.uuid4(),
                version_number=1,
                published_at=now,
                created_at=now,
                updated_at=now,
            )
            db.add(bank)
            await db.flush()
            inserted += 1
        banks.append(bank)
    print(f"  question_bank: {inserted} inserted, {skipped} already existed")
    return banks[0], banks[1]


async def upsert_questions(
    db: AsyncSession,
    trainer: AppUser,
    swe_bank: QuestionBank,
    ds_bank: QuestionBank,
) -> None:
    now = datetime.now(UTC)
    q_inserted = 0
    q_skipped = 0
    item_inserted = 0
    item_skipped = 0

    async def _upsert_question_and_item(
        q_data: "tuple[object, ...]",
        bank: QuestionBank,
        sort_order: int,
    ) -> None:
        nonlocal q_inserted, q_skipped, item_inserted, item_skipped
        q_key, q_type, difficulty, text, reference, tags = q_data
        result = await db.execute(
            select(Question).where(
                Question.question_key == q_key, Question.version_number == 1
            )
        )
        question = result.scalar_one_or_none()
        if not question:
            question = Question(
                id=uuid.uuid4(),
                question_key=q_key,
                question_status=QuestionStatus.PUBLISHED,
                created_by_user_id=trainer.id,
                version_number=1,
                question_type=q_type,
                question_text=text,
                difficulty_level=difficulty,
                reference_answer=reference,
                expected_answer_criteria={"tags": tags},
                estimated_duration_seconds=120,
                published_at=now,
                created_at=now,
            )
            db.add(question)
            await db.flush()
            q_inserted += 1
        else:
            q_skipped += 1

        result2 = await db.execute(
            select(QuestionBankItem).where(
                QuestionBankItem.question_bank_id == bank.id,
                QuestionBankItem.question_id == question.id,
            )
        )
        item = result2.scalar_one_or_none()
        if not item:
            db.add(
                QuestionBankItem(
                    id=uuid.uuid4(),
                    question_bank_id=bank.id,
                    question_id=question.id,
                    sort_order=sort_order,
                    is_mandatory=False,
                    selection_weight=1.0,
                )
            )
            await db.flush()
            item_inserted += 1
        else:
            item_skipped += 1

    for idx, q_data in enumerate(SWE_QUESTIONS):
        await _upsert_question_and_item(q_data, swe_bank, idx + 1)

    for idx, q_data in enumerate(DS_QUESTIONS):
        await _upsert_question_and_item(q_data, ds_bank, idx + 1)

    print(f"  question: {q_inserted} inserted, {q_skipped} already existed")
    print(f"  question_bank_item: {item_inserted} inserted, {item_skipped} already existed")


async def upsert_learning_resources(db: AsyncSession) -> None:
    inserted = 0
    skipped = 0
    now = datetime.now(UTC)
    for data in LEARNING_RESOURCES:
        result = await db.execute(
            select(LearningResource).where(LearningResource.title == data["title"])
        )
        resource = result.scalar_one_or_none()
        if resource:
            skipped += 1
            continue
        db.add(
            LearningResource(
                id=uuid.uuid4(),
                title=data["title"],
                description=data["description"],
                resource_type=data["resource_type"],
                provider_name=data["provider_name"],
                resource_url=data["resource_url"],
                difficulty_level=data["difficulty_level"],
                estimated_minutes=data["estimated_minutes"],
                is_active=True,
                created_at=now,
                updated_at=now,
            )
        )
        await db.flush()
        inserted += 1
    print(f"  learning_resource: {inserted} inserted, {skipped} already existed")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


async def main() -> None:
    settings = get_settings()
    engine = create_async_engine(settings.DATABASE_URL, echo=False)
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with async_session() as db:
        institution = await get_institution(db)
        if not institution:
            print(
                "ERROR: 'Demo College' institution not found. "
                "Run scripts/seed.py first."
            )
            await engine.dispose()
            return

        trainer = await get_trainer_user(db)
        if not trainer:
            print(
                "ERROR: trainer@prp.com not found. "
                "Run scripts/seed.py first."
            )
            await engine.dispose()
            return

        print(f"Seeding demo data into institution: {institution.name} ({institution.id})")
        print()

        job_roles = await upsert_job_roles(db)
        rubric = await upsert_rubric(db, institution, trainer)
        await upsert_interview_configs(db, institution, trainer, job_roles, rubric)
        await upsert_global_config(db, trainer, rubric)
        swe_bank, ds_bank = await upsert_question_banks(db, institution, trainer)
        await upsert_questions(db, trainer, swe_bank, ds_bank)
        await upsert_learning_resources(db)

        await db.commit()
        print()
        print("Done. All demo data seeded successfully.")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
