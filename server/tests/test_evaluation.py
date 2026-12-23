"""Phase 10 — Evaluation & Report pipeline tests.

Covers:
- EvalAgentOutput / DimensionScore schema validation
- AgentRunner: tool execution, unknown tool, max turns exceeded
- run_evaluation: mocked AgentRunner, DB row creation
- generate_report: mocked AgentRunner, report payload
- Report / evaluation / recommendation endpoints: ownership check
- Consent grant + revoke
- Tool helpers: get_evaluation_summary, search_learning_resources
"""

import json
import uuid
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.agent import AgentRunner, ToolDefinition
from app.services.evaluation import DimensionScore, EvalAgentOutput
from app.services.llm import AgentTurn, LLMError, ToolCall
from app.services.report import RecommendationItem, ReportAgentOutput

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_db() -> AsyncMock:
    db = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalars.return_value.all.return_value = []
    db.execute.return_value = mock_result
    db.add = MagicMock()
    db.get = AsyncMock(return_value=None)
    return db


def _make_adapter(turns: list[AgentTurn]) -> MagicMock:
    adapter = MagicMock()
    adapter.complete_with_tools = AsyncMock(side_effect=turns)
    return adapter


def _run_id() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Schema tests
# ---------------------------------------------------------------------------

def test_dimension_score_valid() -> None:
    d = DimensionScore(
        dimension_code="DSA",
        score=75.0,
        confidence=0.9,
        rationale="Good explanation",
    )
    assert d.score == 75.0
    assert d.evidence_response_ids == []


def test_eval_agent_output_defaults() -> None:
    out = EvalAgentOutput()
    assert out.technical == []
    assert out.technical_insufficient is False
    assert out.overall_notes == ""


def test_eval_agent_output_with_dimensions() -> None:
    dim = DimensionScore(dimension_code="SYSTEM", score=80.0, confidence=0.8, rationale="OK")
    out = EvalAgentOutput(technical=[dim], technical_insufficient=False)
    assert len(out.technical) == 1
    assert out.technical[0].dimension_code == "SYSTEM"


def test_report_agent_output_defaults() -> None:
    out = ReportAgentOutput(
        executive_summary="Good",
        strengths=["Python"],
        areas_for_improvement=["System design"],
        knowledge_gaps=["Distributed systems"],
    )
    assert out.recommendations == []
    assert out.speech_feedback_summary == ""


def test_recommendation_item_default_priority() -> None:
    r = RecommendationItem(
        competency_name="DSA",
        recommendation_text="Study trees",
        rationale="Weak in trees",
    )
    assert r.priority == 3


# ---------------------------------------------------------------------------
# AgentRunner tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_agent_runner_direct_answer() -> None:
    """Agent returns final answer on first turn (no tool calls)."""
    final_json = json.dumps(EvalAgentOutput().model_dump())
    turn = AgentTurn(content=final_json, tool_calls=None, usage={})
    adapter = _make_adapter([turn])

    db = _make_db()
    runner = AgentRunner(
        db=db, adapter=adapter, tools=[],
        llm_run_id=_run_id(), model="test", max_tokens=100, temperature=0.0,
    )

    messages: list[dict[str, Any]] = [{"role": "user", "content": "evaluate"}]
    result = await runner.run(messages, EvalAgentOutput)
    assert isinstance(result, EvalAgentOutput)


@pytest.mark.asyncio
async def test_agent_runner_executes_tool_then_answers() -> None:
    """Agent calls one tool, gets result, then returns final answer."""
    tool_call = ToolCall(id="tc-1", name="my_tool", arguments={"x": 1})
    turn1 = AgentTurn(content=None, tool_calls=[tool_call], usage={})
    final_json = json.dumps(EvalAgentOutput().model_dump())
    turn2 = AgentTurn(content=final_json, tool_calls=None, usage={})

    adapter = _make_adapter([turn1, turn2])
    db = _make_db()

    tool_called = []

    async def my_tool(x: int) -> dict[str, Any]:
        tool_called.append(x)
        return {"result": x * 2}

    tool = ToolDefinition(
        name="my_tool",
        description="a test tool",
        parameters_schema={"type": "object", "properties": {"x": {"type": "integer"}}},
        fn=my_tool,
    )

    runner = AgentRunner(
        db=db, adapter=adapter, tools=[tool],
        llm_run_id=_run_id(), model="test", max_tokens=100, temperature=0.0,
    )
    messages: list[dict[str, Any]] = [{"role": "user", "content": "go"}]
    result = await runner.run(messages, EvalAgentOutput)

    assert isinstance(result, EvalAgentOutput)
    assert tool_called == [1]


@pytest.mark.asyncio
async def test_agent_runner_unknown_tool_logs_error_continues() -> None:
    """Unknown tool name → error result stored, loop continues."""
    tool_call = ToolCall(id="tc-x", name="nonexistent", arguments={})
    turn1 = AgentTurn(content=None, tool_calls=[tool_call], usage={})
    final_json = json.dumps(EvalAgentOutput().model_dump())
    turn2 = AgentTurn(content=final_json, tool_calls=None, usage={})

    adapter = _make_adapter([turn1, turn2])
    db = _make_db()

    runner = AgentRunner(
        db=db, adapter=adapter, tools=[],
        llm_run_id=_run_id(), model="test", max_tokens=100, temperature=0.0,
    )
    result = await runner.run([{"role": "user", "content": "go"}], EvalAgentOutput)
    assert isinstance(result, EvalAgentOutput)

    # The tool_row.status should have been FAILED — verify add was called
    assert db.add.called


@pytest.mark.asyncio
async def test_agent_runner_max_turns_raises() -> None:
    """When max turns exceeded without final answer, LLMError is raised."""
    tool_call = ToolCall(id="tc-loop", name="loop_tool", arguments={})

    async def loop_tool() -> dict[str, Any]:
        return {}

    tool = ToolDefinition(
        name="loop_tool",
        description="loops forever",
        parameters_schema={"type": "object", "properties": {}},
        fn=loop_tool,
    )

    # Always returns a tool call → never final answer
    adapter = MagicMock()
    adapter.complete_with_tools = AsyncMock(
        return_value=AgentTurn(content=None, tool_calls=[tool_call], usage={})
    )

    db = _make_db()
    runner = AgentRunner(
        db=db, adapter=adapter, tools=[tool],
        llm_run_id=_run_id(), model="test", max_tokens=100, temperature=0.0,
    )
    with pytest.raises(LLMError, match="maximum turns"):
        await runner.run([{"role": "user", "content": "loop"}], EvalAgentOutput)

    # messages_history must be persisted even on the aborted path
    assert db.execute.called


@pytest.mark.asyncio
async def test_agent_runner_max_turns_persists_messages_history() -> None:
    """messages_history is written to llm_run before LLMError is raised on max turns."""
    import sqlalchemy as sa

    tool_call = ToolCall(id="tc-loop2", name="loop_tool", arguments={})

    async def loop_tool() -> dict[str, Any]:
        return {}

    tool = ToolDefinition(
        name="loop_tool", description="loops", parameters_schema={"type": "object", "properties": {}}, fn=loop_tool
    )
    adapter = MagicMock()
    adapter.complete_with_tools = AsyncMock(
        return_value=AgentTurn(content=None, tool_calls=[tool_call], usage={})
    )

    db = _make_db()
    execute_calls: list[Any] = []
    original_execute = db.execute

    async def capture_execute(stmt: Any, *args: Any, **kwargs: Any) -> Any:
        execute_calls.append(stmt)
        return await original_execute(stmt, *args, **kwargs)

    db.execute = capture_execute

    runner = AgentRunner(
        db=db, adapter=adapter, tools=[tool],
        llm_run_id=_run_id(), model="test", max_tokens=100, temperature=0.0,
    )
    with pytest.raises(LLMError):
        await runner.run([{"role": "user", "content": "loop"}], EvalAgentOutput)

    # At least one UPDATE statement should have been issued for messages_history
    update_calls = [c for c in execute_calls if isinstance(c, sa.sql.dml.Update)]
    assert len(update_calls) >= 1


# ---------------------------------------------------------------------------
# run_evaluation tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_run_evaluation_success_creates_rows() -> None:
    """run_evaluation: EvalAgent success → EvaluationResult rows written."""
    from app.services.evaluation import run_evaluation

    output = EvalAgentOutput(
        technical=[
            DimensionScore(
                dimension_code="DSA", score=70.0, confidence=0.8, rationale="OK"
            )
        ],
        communication=[
            DimensionScore(
                dimension_code="CLARITY", score=60.0, confidence=0.7, rationale="Fine"
            )
        ],
    )

    db = _make_db()
    mock_attempt = MagicMock()
    mock_attempt.resolved_configuration_snapshot = {}
    mock_attempt.student_profile_id = str(uuid.uuid4())
    db.get = AsyncMock(return_value=mock_attempt)

    with patch("app.services.evaluation.create_llm_adapter"), \
         patch("app.services.evaluation.get_or_create_template", new_callable=AsyncMock) as mock_tmpl, \
         patch("app.services.evaluation.AgentRunner") as MockRunner:

        mock_tmpl.return_value = MagicMock(id=str(uuid.uuid4()))
        instance = AsyncMock()
        instance.run = AsyncMock(return_value=output)
        MockRunner.return_value = instance

        await run_evaluation(db, str(uuid.uuid4()))

    assert db.add.called
    assert db.commit.called


@pytest.mark.asyncio
async def test_run_evaluation_llm_failure_commits_failed_status() -> None:
    """run_evaluation: LLMError → LLMRun marked FAILED, early return."""
    from app.services.evaluation import run_evaluation

    db = _make_db()
    mock_attempt = MagicMock()
    mock_attempt.resolved_configuration_snapshot = {}
    db.get = AsyncMock(return_value=mock_attempt)

    with patch("app.services.evaluation.create_llm_adapter"), \
         patch("app.services.evaluation.get_or_create_template", new_callable=AsyncMock) as mock_tmpl, \
         patch("app.services.evaluation.AgentRunner") as MockRunner:

        mock_tmpl.return_value = MagicMock(id=str(uuid.uuid4()))
        instance = AsyncMock()
        instance.run = AsyncMock(side_effect=LLMError("boom"))
        MockRunner.return_value = instance

        await run_evaluation(db, str(uuid.uuid4()))

    assert db.commit.called


@pytest.mark.asyncio
async def test_run_evaluation_missing_attempt_returns_early() -> None:
    """run_evaluation: attempt not found → returns without error."""
    from app.services.evaluation import run_evaluation

    db = _make_db()
    db.get = AsyncMock(return_value=None)

    # Should not raise
    await run_evaluation(db, str(uuid.uuid4()))
    assert not db.commit.called


# ---------------------------------------------------------------------------
# generate_report tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_report_success() -> None:
    """generate_report: ReportAgent success → InterviewReport READY."""
    from app.services.report import generate_report

    output = ReportAgentOutput(
        executive_summary="Strong candidate",
        strengths=["Python", "DSA"],
        areas_for_improvement=["System design"],
        knowledge_gaps=["Distributed systems"],
        recommendations=[
            RecommendationItem(
                competency_name="System Design",
                recommendation_text="Study distributed systems",
                rationale="Weak area",
            )
        ],
    )

    db = _make_db()
    mock_attempt = MagicMock()
    mock_attempt.student_profile_id = str(uuid.uuid4())
    db.get = AsyncMock(return_value=mock_attempt)

    with patch("app.services.report.create_llm_adapter"), \
         patch("app.services.report.get_or_create_template", new_callable=AsyncMock) as mock_tmpl, \
         patch("app.services.report.AgentRunner") as MockRunner:

        mock_tmpl.return_value = MagicMock(id=str(uuid.uuid4()))
        instance = AsyncMock()
        instance.run = AsyncMock(return_value=output)
        MockRunner.return_value = instance

        await generate_report(db, str(uuid.uuid4()))

    assert db.add.called
    assert db.commit.called


@pytest.mark.asyncio
async def test_generate_report_llm_failure_marks_failed() -> None:
    """generate_report: LLMError → report FAILED, commits."""
    from app.services.report import generate_report

    db = _make_db()
    mock_attempt = MagicMock()
    mock_attempt.student_profile_id = str(uuid.uuid4())
    db.get = AsyncMock(return_value=mock_attempt)

    with patch("app.services.report.create_llm_adapter"), \
         patch("app.services.report.get_or_create_template", new_callable=AsyncMock) as mock_tmpl, \
         patch("app.services.report.AgentRunner") as MockRunner:

        mock_tmpl.return_value = MagicMock(id=str(uuid.uuid4()))
        instance = AsyncMock()
        instance.run = AsyncMock(side_effect=LLMError("fail"))
        MockRunner.return_value = instance

        await generate_report(db, str(uuid.uuid4()))

    assert db.commit.called


# ---------------------------------------------------------------------------
# Tool helper tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_get_evaluation_summary_empty() -> None:
    """get_evaluation_summary with no rows returns empty dict."""
    from app.services.report import _make_tools

    db = _make_db()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(return_value=mock_result)

    tools = {t.name: t for t in _make_tools(db, str(uuid.uuid4()))}
    result = await tools["get_evaluation_summary"].fn()
    assert result == {}


@pytest.mark.asyncio
async def test_search_learning_resources_returns_list() -> None:
    """search_learning_resources returns a list (possibly empty)."""
    from app.services.report import _make_tools

    db = _make_db()
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    db.execute = AsyncMock(return_value=mock_result)

    tools = {t.name: t for t in _make_tools(db, str(uuid.uuid4()))}
    result = await tools["search_learning_resources"].fn(skill_gaps=["Python"], limit=3)
    assert isinstance(result, list)


@pytest.mark.asyncio
async def test_search_learning_resources_passes_skill_gaps_filter() -> None:
    """search_learning_resources sends a WHERE clause when skill_gaps is non-empty."""
    from app.services.report import _make_tools

    db = _make_db()
    execute_stmts: list[Any] = []
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    async def capture(stmt: Any, *args: Any, **kwargs: Any) -> Any:
        execute_stmts.append(stmt)
        return mock_result

    db.execute = capture

    tools = {t.name: t for t in _make_tools(db, str(uuid.uuid4()))}
    await tools["search_learning_resources"].fn(skill_gaps=["Python", "DSA"], limit=5)

    assert len(execute_stmts) == 1
    # SQLAlchemy compiles .ilike() as lower(col) LIKE lower(:param) on the default
    # dialect — either form proves the filter was applied.
    compiled = str(execute_stmts[0].compile(compile_kwargs={"literal_binds": False}))
    assert "LIKE" in compiled.upper()


@pytest.mark.asyncio
async def test_search_learning_resources_empty_gaps_no_filter() -> None:
    """search_learning_resources with no skill_gaps returns all active resources."""
    from app.services.report import _make_tools

    db = _make_db()
    execute_stmts: list[Any] = []
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []

    async def capture(stmt: Any, *args: Any, **kwargs: Any) -> Any:
        execute_stmts.append(stmt)
        return mock_result

    db.execute = capture
    tools = {t.name: t for t in _make_tools(db, str(uuid.uuid4()))}
    await tools["search_learning_resources"].fn(skill_gaps=[], limit=5)

    assert len(execute_stmts) == 1
    compiled = str(execute_stmts[0].compile(compile_kwargs={"literal_binds": False}))
    assert "ilike" not in compiled.lower()


@pytest.mark.asyncio
async def test_get_responses_empty() -> None:
    """get_responses with no rows returns empty list."""
    from app.services.evaluation import _make_tools

    db = _make_db()
    mock_result = MagicMock()
    mock_result.all.return_value = []
    db.execute = AsyncMock(return_value=mock_result)

    tools = {t.name: t for t in _make_tools(db, str(uuid.uuid4()))}
    result = await tools["get_responses"].fn()
    assert result == []


# ---------------------------------------------------------------------------
# ARQ pipeline job smoke test
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_arq_pipeline_job_calls_both() -> None:
    """arq_worker.run_post_interview_pipeline calls run_evaluation then generate_report."""
    import uuid as _uuid

    from app.workers.arq_worker import run_post_interview_pipeline

    mock_db_session = AsyncMock()
    mock_report = MagicMock()
    mock_report.report_status = "PENDING"
    mock_result = MagicMock()
    mock_result.scalar_one_or_none.return_value = mock_report
    mock_db_session.execute = AsyncMock(return_value=mock_result)
    mock_db_session.commit = AsyncMock()
    mock_db_session.add = MagicMock()

    mock_ctx_mgr = AsyncMock()
    mock_ctx_mgr.__aenter__ = AsyncMock(return_value=mock_db_session)
    mock_ctx_mgr.__aexit__ = AsyncMock(return_value=False)

    with patch("app.database.async_session_factory", return_value=mock_ctx_mgr), \
         patch("app.services.evaluation.run_evaluation", new_callable=AsyncMock) as mock_eval, \
         patch("app.services.report.generate_report", new_callable=AsyncMock) as mock_report_fn:
        ctx: dict[str, int] = {"job_try": 1}
        await run_post_interview_pipeline(ctx, str(_uuid.uuid4()))
        mock_eval.assert_awaited_once()
        mock_report_fn.assert_awaited_once()


@pytest.mark.asyncio
async def test_pipeline_not_enqueued_when_already_completed() -> None:
    """_complete_interview must NOT enqueue a pipeline job if the attempt
    is already COMPLETED (i.e. transitioned is False)."""
    from unittest.mock import AsyncMock, MagicMock, patch

    enqueue_calls: list[Any] = []

    mock_pool = AsyncMock()
    mock_pool.enqueue_job = AsyncMock(side_effect=lambda *a, **kw: enqueue_calls.append(a))

    mock_ws = AsyncMock()
    mock_db = AsyncMock()
    mock_state_manager = MagicMock()
    mock_attempt_id = uuid.uuid4()

    with patch("app.routers.ws.svc") as mock_svc, \
         patch("app.routers.ws.get_arq_pool", new_callable=AsyncMock, return_value=mock_pool):
        # Simulate attempt already COMPLETED → transition is skipped → no enqueue
        mock_svc.get_attempt = AsyncMock(return_value=MagicMock(attempt_status="COMPLETED"))
        mock_svc.transition_attempt = AsyncMock()
        mock_svc.record_event = AsyncMock()

        from app.routers.ws import _complete_interview
        await _complete_interview(mock_ws, mock_db, mock_state_manager, mock_attempt_id)

    assert len(enqueue_calls) == 0, "Pipeline must not be enqueued when attempt was already COMPLETED"


@pytest.mark.asyncio
async def test_weighted_score_stored_in_report_payload() -> None:
    """generate_report stores overall_weighted_score = tech*0.98 + comm*0.02 in payload."""
    from app.services.report import generate_report

    output = ReportAgentOutput(
        executive_summary="Good",
        strengths=["Python"],
        areas_for_improvement=["System design"],
        knowledge_gaps=["Distributed"],
    )

    # Mock eval results with known scores
    mock_tech_eval = MagicMock()
    mock_tech_eval.id = str(uuid.uuid4())
    mock_tech_eval.score = 80.0

    mock_comm_eval = MagicMock()
    mock_comm_eval.id = str(uuid.uuid4())
    mock_comm_eval.score = 50.0

    db = _make_db()
    mock_attempt = MagicMock()
    mock_attempt.student_profile_id = str(uuid.uuid4())
    db.get = AsyncMock(return_value=mock_attempt)

    # execute calls: first → upsert existence check (None), second → tech eval, third → comm eval
    call_count = 0
    async def mock_execute(stmt: Any, *args: Any, **kwargs: Any) -> Any:
        nonlocal call_count
        call_count += 1
        result = MagicMock()
        if call_count == 1:
            # upsert check: no existing report
            result.scalar_one_or_none.return_value = None
            result.scalars.return_value.all.return_value = []
        elif call_count == 2:
            result.scalar_one_or_none.return_value = mock_tech_eval
            result.scalars.return_value.all.return_value = []
        elif call_count == 3:
            result.scalar_one_or_none.return_value = mock_comm_eval
            result.scalars.return_value.all.return_value = []
        else:
            result.scalar_one_or_none.return_value = None
            result.scalars.return_value.all.return_value = []
        return result

    db.execute = mock_execute

    report_rows: list[Any] = []

    def capture_add(obj: Any) -> None:
        report_rows.append(obj)

    db.add = capture_add

    with patch("app.services.report.create_llm_adapter"), \
         patch("app.services.report.get_or_create_template", new_callable=AsyncMock) as mock_tmpl, \
         patch("app.services.report.AgentRunner") as MockRunner:

        mock_tmpl.return_value = MagicMock(id=str(uuid.uuid4()))
        instance = AsyncMock()
        instance.run = AsyncMock(return_value=output)
        MockRunner.return_value = instance

        await generate_report(db, str(uuid.uuid4()))

    # Find the InterviewReport among added rows
    from app.models.report import InterviewReport
    report_obj = next((r for r in report_rows if isinstance(r, InterviewReport)), None)
    assert report_obj is not None
    assert report_obj.report_payload is not None
    assert "overall_weighted_score" in report_obj.report_payload
    expected = 80.0 * 0.98 + 50.0 * 0.02
    assert abs(report_obj.report_payload["overall_weighted_score"] - expected) < 0.001
