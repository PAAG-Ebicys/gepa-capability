"""Observe the actual messages after GEPA's training split filter. No provider calls."""

import json
import tempfile
from pathlib import Path
from types import SimpleNamespace

import pytest

from gepa_engine import custom, jev, jobs, skill


SKILL = skill.parse_skill({"files": {"SKILL.md": "Read the receipt.", "guide.txt": "PRIVATE_RESOURCE"}})


def reflection(adapter, row):
    candidate = adapter.surface.seed()
    batch = SimpleNamespace(trajectories=[row, *(dict(row, caseId=split, split=split, expected="PRIVATE_CASE") for split in ("val", "test"))])
    records = jobs._Run.make_reflective_dataset(SimpleNamespace(adapter=adapter), candidate, batch, [adapter.component])
    system, user = adapter.reflection_messages(candidate, records[adapter.component])
    assert "PRIVATE_" not in user["content"]
    payload = json.loads(user["content"])
    [training] = payload["training_feedback"]
    assert training["caseId"] == "train1"
    return system["content"], payload, training


def custom_adapter():
    declaration = {
        "name": "totals", "version": "1", "description": "Extract the total", "tools": [],
        "input": {"description": "question", "evaluatorFields": ["expected", "criteria", "optional"]},
        "resources": {"description": "receipt"}, "environment": {"description": "local"},
        "output": {"description": "amount"}, "evaluation": {"name": "eq", "description": "Match total", "rule": "equals"},
        "requirements": [{"kind": "credential", "name": "TEST_KEY"}],
    }
    runtime = custom.Runtime(None, {"TEST_KEY": "PRIVATE_KEY"}, frozenset())
    return custom.CustomAdapter(Path("."), SimpleNamespace(), declaration, SimpleNamespace(), skill.SkillSurface(SKILL),
                                objective="Return total", runtime=runtime)


def result(**extra):
    return {"caseId": "train1", "split": "train", "input": "Total?", "output": "235", "score": 0.0,
            "feedback": "Incorrect.", "error": None, "submetrics": {}, "requirementsMet": True, **extra}


def test_custom_generic_feedback_keeps_training_reference_and_criteria():
    adapter = custom_adapter()
    rows = []
    for amount in ("100", "200"):
        system, payload, row = reflection(adapter, result(expected=amount, criteria={"unit": "USD"}, ignored="PRIVATE_FIELD"))
        assert row["expected"] == amount
        assert row["evaluatorFields"] == {"criteria": {"unit": "USD"}}
        assert row["output"] == "235" and row["feedback"] == "Incorrect."
        assert payload["currentSkill"] == SKILL.skill_md and payload["evaluation"]["rule"] == "equals"
        assert "training_feedback" in system and "datos" in system
        rows.append(row)
    assert rows[0] != rows[1]


def test_custom_keeps_bounded_reference_ends_without_credentials_or_raw_observation():
    adapter = custom_adapter()
    for amount in ("100", "200"):
        case = result(expected={"amount": "x" * 6000 + amount, "password": "PRIVATE_PASSWORD"},
                      criteria={"unit": "USD", "key": "PRIVATE_KEY", "token": "PRIVATE_TOKEN",
                                "reasoning": "PRIVATE_REASON", "files": {"notes": "PRIVATE_FILE"}},
                      observation={"trace": "PRIVATE_TRACE"}, output='{"trace": "PRIVATE_TRACE"}',
                      error="Invalid total PRIVATE_KEY")
        _, _, row = reflection(adapter, case)
        assert amount in json.dumps(row["expected"])
        assert "USD" in json.dumps(row["evaluatorFields"]) and "Invalid total" in row["error"]
        assert len(json.dumps(row["expected"], ensure_ascii=False)) < 2300
        assert row["output"] != case["output"]


@pytest.mark.parametrize("kind", ["answer-equals", "file-equals", "file-json-equals"])
def test_skill_shows_the_first_difference_inside_a_long_value_and_preserves_distinct_tails(kind):
    adapter = skill.SkillSessionAdapter(SKILL)
    prefix, suffix = "p" * 3200, "s" * 3200
    obtained = prefix + "235" + suffix
    rows = []
    for amount in ("100", "200"):
        target = prefix + amount + suffix
        check = {"type": kind, "text": target}
        if kind.startswith("file"):
            check["path"] = "total.txt"
        if kind == "file-json-equals":
            check["value"] = {"total": check.pop("text")}
        actual = json.dumps({"total": obtained}) if kind == "file-json-equals" else obtained
        verification = skill._verify(check, actual, lambda _: actual)
        record = result(expected=[check], checks=[verification], feedback=skill._feedback([verification], [], None),
                        output=actual, effects={"files": []}, session={"status": "finished", "turns": []})
        _, _, row = reflection(adapter, record)
        detail = row["failedChecks"][0]["detail"]
        assert amount in detail and "235" in detail and len(detail) < 420
        assert row["checks"][0]["passed"] is False and row["expected"][0]["type"] == kind
        assert len(json.dumps(row["expected"], ensure_ascii=False)) < 900
        rows.append(row)
    assert rows[0] != rows[1]


def test_different_long_references_remain_distinct_when_the_answer_is_short():
    messages = []
    for amount in ("100", "200"):
        check = {"type": "answer-equals", "text": "x" * 7000 + amount}
        verification = skill._verify(check, "235", lambda _: None)
        record = result(expected=[check], checks=[verification], feedback=skill._feedback([verification], [], None),
                        effects={"files": []}, session={"status": "finished", "turns": []})
        _, payload, _ = reflection(skill.SkillSessionAdapter(SKILL), record)
        messages.append(payload)
    assert messages[0] != messages[1]


def test_skill_steps_are_bounded_and_only_show_actions_outcomes_and_timing():
    adapter = skill.SkillSessionAdapter(SKILL)
    turns = [{"action": "read_file", "ok": False, "note": "PRIVATE_NOTE", "path": "PRIVATE_PATH", "result": {"data": "PRIVATE_FILE"}},
             *[{"action": "list_files", "ok": True, "reply": "PRIVATE_REPLY"} for _ in range(40)],
             {"action": None, "ok": False, "reply": "PRIVATE_REASON"}]
    record = result(expected=[], checks=[], effects={"files": [{"path": "result.txt", "status": "created", "content": "total=235"}]},
                    session={"status": "turn-limit", "turns": turns}, error="Turn limit", latencyMs=450)
    _, _, row = reflection(adapter, record)
    assert row["latencyMs"] == 450 and row["error"] == "Turn limit"
    assert row["steps"][0] == {"action": "read_file", "ok": False}
    assert row["steps"][-1]["ok"] is False and len(row["steps"]) <= 13
    assert sum(step.get("omitted", 0) for step in row["steps"]) == len(turns) - 12
    assert row["files"][0]["content"] == "total=235"


def test_custom_steps_hide_model_text_notes_and_command_arguments():
    steps = [{"phase": "execute", "kind": "model", "role": "executor", "latencyMs": 15, "truncated": False, "text": "PRIVATE_REPLY"},
             {"phase": "execute", "kind": "note", "message": "PRIVATE_NOTE"},
             {"phase": "evaluate", "kind": "command", "args": ["PRIVATE_ARG"], "exitCode": 3, "timedOut": False, "seconds": 0.125,
              "stdout": "PRIVATE_OUTPUT", "stderr": "PRIVATE_ERROR"}]
    _, _, row = reflection(custom_adapter(), result(steps=steps, error="Check failed", latencyMs=15))
    assert row["latencyMs"] == 15 and row["error"] == "Check failed"
    assert row["steps"] == [{"phase": "execute", "kind": "model", "role": "executor", "latencyMs": 15, "truncated": False},
                            {"phase": "evaluate", "kind": "command", "exitCode": 3, "timedOut": False, "seconds": 0.125}]


def test_jev_invalid_decision_passes_the_contract_error_without_raw_reasoning():
    adapter = jev.JevChoiceAdapter(jev.ChoicePolicy("Total?", "Pick a total", (("100", "small"), ("200", "large"))))

    def request(role, messages):
        assert role == "decider" and "expected" not in json.dumps(messages)
        return {"text": "<think>PRIVATE_REASON</think>not json", "latencyMs": 25}

    record = adapter.run_case(adapter.seed(), {"id": "train1", "input": "Total?", "split": "train", "expected": "100"}, request)
    system, payload, row = reflection(adapter, record)
    assert row["expected"] == "100" and row["decision"] is None and row["error"]
    assert row["latencyMs"] == 25 and row["steps"] == []
    assert "training_feedback" in system and "datos" in system and payload["current"]["instructions"] == "Pick a total"


def test_logged_plain_reference_survives_even_if_checks_already_hold_clipped_details():
    messages = []
    for amount in ("100", "200"):
        reference = "common words " * 18 + amount
        check = {"type": "answer-equals", "name": "match", "passed": False, "required": True, "detail": reference[:160]}
        record = result(expected=reference, checks=[check], effects={"files": []}, session={"status": "finished", "turns": []})
        _, payload, _ = reflection(skill.SkillSessionAdapter(SKILL), record)
        messages.append(payload)
    assert messages[0] != messages[1]


def test_custom_executor_only_receives_input_but_reflection_receives_scoring_context():
    workspaces = []

    def execute(task):
        workspaces.append(task.workspace)
        assert task.input == "Total?" and "TARGET_123" not in json.dumps(task.artifact)
        task.note("PRIVATE_NOTE")
        return {"output": "235", "raw": "PRIVATE_OBSERVATION"}

    def evaluate(task, observation):
        assert task.case["expected"] == "TARGET_123" and observation["output"] == "235"
        return {"score": 0, "feedback": "Incorrect."}

    template = custom_adapter()
    folder = Path(custom.__file__).parent / "adapter_examples" / "choice-costs"
    module = SimpleNamespace(execute=execute, evaluate=evaluate)
    runtime = custom.Runtime(Path(tempfile.gettempdir()), {}, frozenset())
    adapter = custom.CustomAdapter(folder, custom.read_folder(folder), {**template.declaration, "roles": {}}, module,
                                   template.surface, objective="Return total", runtime=runtime)
    case = {"id": "train1", "input": "Total?", "expected": "TARGET_123", "criteria": "Use cents", "split": "train"}
    record = adapter.run_case(adapter.seed(), case, lambda *_: pytest.fail("Unexpected inference"))
    assert len(workspaces) == 1 and not workspaces[0].exists()
    _, _, row = reflection(adapter, record)
    assert row["expected"] == "TARGET_123" and row["output"] == "235" and row["evaluatorFields"] == {"criteria": "Use cents"}


def test_skill_executor_only_sees_task_and_resource_while_reflection_receives_checks():
    adapter = skill.SkillSessionAdapter(SKILL, workspaces=Path(tempfile.gettempdir()))
    replies = iter([{"action": "read_file", "path": "skill/guide.txt"}, {"action": "final", "answer": "235"}])

    def request(role, messages, **kwargs):
        assert role == "executor" and "TARGET_123" not in json.dumps(messages)
        return {"text": json.dumps(next(replies)), "latencyMs": 100}

    case = {"id": "train1", "input": "Total?", "expected": [{"type": "answer-equals", "text": "TARGET_123"}], "split": "train"}
    record = adapter.run_case(adapter.seed(), case, request)
    _, _, row = reflection(adapter, record)
    assert row["expected"] == case["expected"] and row["answer"] == "235"
    assert row["steps"] == [{"action": "read_file", "ok": True}, {"action": "final", "ok": True}]
    assert row["latencyMs"] == 200


def test_custom_nested_criteria_keep_public_fields_but_exclude_resources_and_private_text():
    record = result(expected="100", criteria={"profiles": ["US"], "resources": {"guide.txt": "PRIVATE_AUXILIARY"},
                    "rawTrace": "PRIVATE_TRACE", "api_key": "PRIVATE_API_KEY", "hint": "<think>PRIVATE_REASON</think>Use cents"},
                    feedback="Incorrect. Authorization: Bearer PRIVATE_INLINE", error="Bad units")
    _, _, row = reflection(custom_adapter(), record)
    assert row["evaluatorFields"]["criteria"]["profiles"] == ["US"]
    assert "Use cents" in row["evaluatorFields"]["criteria"]["hint"]


def test_custom_retains_structured_observations_without_raw_traces_or_auxiliary_files():
    observed = {"total": 235, "trace": "PRIVATE_TRACE", "files": {"guide.txt": "PRIVATE_AUX"},
                "details": {"unit": "USD", "reasoning": "PRIVATE_REASON", "apiKey": "PRIVATE_KEY"}}
    _, _, row = reflection(custom_adapter(), result(output=json.dumps(observed), observation=observed, expected={"total": 100}))
    assert json.loads(row["output"]) == {"total": 235, "details": {"unit": "USD"}}


@pytest.mark.parametrize("prefix_length", [1800, 4000])
def test_custom_reveals_the_specific_discrepancy_inside_a_long_output(prefix_length):
    left, right = "a" * prefix_length, "b" * 4000
    for amount in ("100", "200"):
        record = result(expected=left + amount + right, output=left + "235" + right)
        _, _, row = reflection(custom_adapter(), record)
        assert amount in row["difference"]["expected"] and "235" in row["difference"]["observed"]
        assert row["difference"]["offset"] == prefix_length + (1 if amount == "200" else 0)
        assert len(json.dumps(row, ensure_ascii=False)) < 4900


def test_custom_respects_short_output_and_identifies_middle_of_long_target():
    for amount in ("100", "200"):
        record = result(expected="x" * 4000 + amount + "y" * 4000)
        _, _, row = reflection(custom_adapter(), record)
        assert amount in row["expected"] and row["output"] == "235"


def test_live_skill_has_no_scored_result_when_judge_returns_no_valid_verdict():
    from gepa_engine.evaluation import JudgeError, parse_settings

    judge = parse_settings({"rubric": [{"name": "accuracy", "description": "Correct total"}]})
    adapter = skill.SkillSessionAdapter(SKILL, judge=judge, workspaces=Path(tempfile.gettempdir()))

    def request(role, messages, **kwargs):
        return {"text": '{"action": "final", "answer": "235"}' if role == "executor" else "missing verdict"}

    with pytest.raises(JudgeError):
        adapter.run_case(adapter.seed(), {"id": "t", "input": "Amount?", "split": "train"}, request)


@pytest.mark.parametrize("total", ["100", "235"])
def test_custom_uses_the_complete_observation_when_display_text_was_clipped(total):
    prefix = "x" * 24000
    observed = prefix + "235"
    record = result(expected=prefix + total, observation={"output": observed}, output=observed[:20_000] + "…")
    _, _, row = reflection(custom_adapter(), record)
    assert row["output"].endswith("235")
    if total == "235":
        assert "difference" not in row
    else:
        assert row["difference"]["offset"] == len(prefix)
        assert row["difference"]["expected"].endswith("100") and row["difference"]["observed"].endswith("235")


def test_custom_does_not_compare_an_omitted_observation_to_a_target():
    prefix = "x" * 105000
    _, observation = custom._observation({"output": prefix + "235"}, "test")
    record = result(expected=prefix + "100", observation=observation, output=observation["output"])
    _, _, row = reflection(custom_adapter(), record)
    assert "difference" not in row and row["outputIncomplete"] is True


def test_custom_localizes_a_long_declared_evaluator_field_with_no_named_expected():
    adapter = custom_adapter()
    adapter.declaration["input"]["evaluatorFields"] = ["target"]
    left, right = "p" * 800, "s" * 3500
    record = result(target=left + "100" + right, output=left + "235" + right)
    _, _, row = reflection(adapter, record)
    view = row["fieldComparisons"]["target"]
    assert view["offset"] == 800 and "100" in view["field"] and "235" in view["observed"]
    assert "expected" not in row


def test_custom_token_counts_survive_text_and_structured_results():
    observed = {"tokens": 12, "total": 235}
    _, _, row = reflection(custom_adapter(), result(output=json.dumps(observed), observation=observed, expected={"total": 100}))
    assert json.loads(row["output"]) == observed
    _, _, row = reflection(custom_adapter(), result(output="tokens: 235", expected="tokens: 200", feedback="token=PRIVATE_CREDENTIAL; total 235"))
    assert row["expected"] == "tokens: 200" and row["output"] == "tokens: 235"
    assert "total 235" in row["feedback"]


def test_custom_approved_reference_name_and_omissions_are_visible():
    adapter = custom_adapter()
    adapter.declaration["input"]["evaluatorFields"] = ["expectedStdout", "expected"]
    case = result(input={"messages": ["PRIVATE_CONVERSATION"], "costPerToken": 2},
                  expected={"files": {"name": "PRIVATE_AUX"}, "steps": ["PRIVATE_TRACE"], "total": 100},
                  expectedStdout="100")
    _, _, row = reflection(adapter, case)
    assert row["evaluatorFields"]["expectedStdout"] == "100"
    assert row["input"]["costPerToken"] == 2
    assert "omitido" in row["input"]["messages"] and "omitido" in row["expected"]["files"]
    assert "omitido" in row["expected"]["steps"] and row["expected"]["total"] == 100


@pytest.mark.parametrize("kind", ["skill", "jev"])
def test_preflight_keeps_the_name_of_an_omitted_private_case_value(kind):
    if kind == "skill":
        adapter = skill.SkillSessionAdapter(SKILL)
        check = {"type": "file-json-equals", "path": "result.json", "value": {"stdout": "PRIVATE_STDOUT", "exitCode": 0}}
        verified = skill._verify(check, None, lambda _: '{"stdout":"PRIVATE_REPLY","exitCode":1}')
        record = result(expected=[check], checks=[verified], feedback=skill._feedback([verified], [], None),
                        effects={"files": []}, session={"status": "finished", "turns": []})
    else:
        adapter = jev.JevChoiceAdapter(jev.ChoicePolicy("Total?", "Pick a total", (("100", "small"), ("200", "large"))))
        record = result(expected="100", decision="200", input={"messages": ["PRIVATE_TRANSCRIPT"], "question": "Total?"})
    case = {"id": record["caseId"], "input": record["input"], "split": "train", "expected": record["expected"]}
    seed = adapter.seed()
    records = jobs._Run.make_reflective_dataset(SimpleNamespace(adapter=adapter), seed, SimpleNamespace(trajectories=[record]), [adapter.component])
    _, message = jobs.checked_messages(adapter, seed, records[adapter.component], [case])
    assert "PRIVATE_" not in message["content"]
    [row] = json.loads(message["content"])["training_feedback"]
    if kind == "skill":
        assert row["expected"][0]["value"] == {"stdout": "[omitido: dato privado]", "exitCode": 0}
    else:
        assert row["input"] == {"messages": "[omitido: dato privado]", "question": "Total?"}
