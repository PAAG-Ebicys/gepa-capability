"""Through the job boundary with GEPA 0.1.4 and local synthetic replies only."""

import json
from types import SimpleNamespace

import pytest

from gepa_engine import jobs, jev, skill
from gepa_engine.errors import JobError
from test_job_stopping import make_run


def choice():
    return jev.JevChoiceAdapter(jev.ChoicePolicy("Amount?", "Pick one", (("100", "small"), ("200", "large"))))


def job_run(folder, adapter, provider, *, cases=None):
    if cases is None:
        cases = [{"id": f"train-{i}", "split": "train", "input": f"Question {i}", "expected": "100"} for i in range(7)]
    cases = [*cases, {"id": "validation", "split": "val", "input": "VALIDATION", "expected": "100"},
             {"id": "reserved", "split": "test", "input": "RESERVED", "expected": "100"}]
    job = make_run(folder).job
    splits = {split: [c["id"] for c in cases if c["split"] == split] for split in ("train", "val", "test")}
    counts = {split: len(ids) for split, ids in splits.items()}
    job["manifest"]["dataset"].update(splits=splits, counts=counts)
    limits = object.__new__(jobs.JobService)._limits({"maxProposals": 3}, counts, adapter)
    job["manifest"].update(engine={"gepa": "0.1.4"}, limits=limits)
    return jobs._Run(job, adapter, cases, provider, lambda: None, cancelled=lambda: None,
                     record_spend=lambda _: None, folder=folder / "gepa")


def test_real_search_covers_seven_training_cases_once_and_keeps_test_sealed(tmp_path):
    batches = []
    decisions = []

    def provider(role, messages, **kwargs):
        if role == "decider":
            decisions.append(messages[1]["content"])
            return {"text": '{"choice":"200"}'}
        assert role == "reflection"
        payload = json.loads(messages[1]["content"])
        batches.append([row["caseId"] for row in payload["training_feedback"]])
        return {"text": json.dumps(payload["current"])}  # reject a duplicate without evaluating a child

    run = job_run(tmp_path, choice(), provider)
    run.execute()
    assert [len(b) for b in batches] == [3, 2, 2]
    assert sorted(case for batch in batches for case in batch) == [f"train-{i}" for i in range(7)]
    assert len(decisions) == 8 and sum("VALIDATION" in text for text in decisions) == 1
    assert not any("RESERVED" in text for text in decisions)
    assert run.result["searchStopReason"] == "max_proposals" and run.result["counts"]["finalEvaluations"] == 0
    assert run.result["counts"]["searchEvaluations"] == 8 and run.limits["maxMetricCalls"] == 22


@pytest.mark.parametrize("damage", ["missing", "wrong", "outside", "criterion", "none"])
def test_job_verifies_the_actual_jev_message_before_counting_a_provider_call(tmp_path, damage):
    adapter = choice()
    sent = []

    def provider(role, messages, **kwargs):
        sent.append(json.loads(messages[1]["content"]))
        return {"text": json.dumps(adapter.contract.surface())}

    run = job_run(tmp_path, adapter, provider)
    run.begin("search", run.limits["maxMetricCalls"])
    messages = adapter.reflection_messages

    def formatted(candidate, rows):
        request = messages(candidate, rows)
        payload = json.loads(request[1]["content"])
        row = payload["training_feedback"][0]
        if damage == "missing":
            del row["expected"]
        if damage == "wrong":
            row["expected"] = "200"
        if damage == "criterion":
            payload.pop("evaluation", None)
        request[1]["content"] = json.dumps(payload)
        return request

    adapter.reflection_messages = formatted
    seed = adapter.seed()
    case = run.rows["train"][0]
    record = adapter.run_case(seed, case, lambda *_: {"text": '{"choice":"200"}'})
    if damage == "outside":
        record["caseId"] = "reserved"
    dataset = run.make_reflective_dataset(seed, SimpleNamespace(trajectories=[record]), [adapter.component])
    run.propose_new_texts(seed, dataset, [adapter.component])
    if damage == "none":
        assert sent[0]["evaluation"]["name"] == "exact-choice" and run.pending is None
        return
    assert sent == [] and run.result["counts"]["modelCalls"]["reflection"] == 0
    with pytest.raises(JobError) as interrupted:
        run.should_stop(SimpleNamespace(i=0, program_full_scores_val_set=[]))
    assert interrupted.value.code == "reflection-evidence-mismatch"
    assert run.result["proposals"][0]["status"] == "failed" and "Question" not in str(interrupted.value)


@pytest.mark.parametrize("damage", ["target", "check", "case_rubric", "rule", "no_verdict", "extra_field", "none"])
def test_skill_checks_projected_targets_and_rubrics_without_requiring_full_long_text(tmp_path, damage):
    from gepa_engine.evaluation import parse_settings

    case = {"id": "t", "input": "Amount?", "split": "train", "expected": [{"type": "answer-equals", "text": "x" * 6500 + "100"}],
            "rubric": [{"name": "currency", "description": "Quote USD"}]}
    settings = parse_settings({"rubric": [{"name": "accuracy", "description": "Correct total"}]})
    adapter = skill.SkillSessionAdapter(skill.parse_skill({"files": {"SKILL.md": "Show total"}}), judge=settings)
    sent = []

    def provider(role, messages, **kwargs):
        sent.append(json.loads(messages[1]["content"]))
        return {"text": "Show total"}

    run = job_run(tmp_path, adapter, provider, cases=[case])
    run.begin("search", run.limits["maxMetricCalls"])
    seed = adapter.seed()
    check = skill._verify(case["expected"][0], "235", lambda _: None)
    result = {**case, "caseId": case["id"], "checks": [check], "output": "235", "score": 0, "feedback": "Incorrect.",
              "judge": {"score": 0, "summary": "Wrong.", "criteria": [{"name": "accuracy", "score": 0, "reason": "Incorrect."}]},
              "session": {"status": "finished", "turns": []}, "effects": {"files": []}, "requirementsMet": True}
    if damage == "no_verdict":
        result.pop("judge")
    if damage == "extra_field":
        case["expected"][0]["internal"] = "PRIVATE_FIELD"
    dataset = run.make_reflective_dataset(seed, SimpleNamespace(trajectories=[result]), [adapter.component])
    [projected] = dataset[adapter.component]
    if damage == "target":
        projected["expected"][0]["text"] = "x" * 160
    if damage == "check":
        projected["checks"] = []
    if damage == "case_rubric":
        projected["caseRubric"] = []
    if damage == "rule":
        original = adapter.reflection_messages

        def no_rule(candidate, records):
            messages = original(candidate, records)
            body = json.loads(messages[1]["content"])
            body["evaluation"].pop("rule")
            messages[1]["content"] = json.dumps(body)
            return messages

        adapter.reflection_messages = no_rule
    run.propose_new_texts(seed, dataset, [adapter.component])
    if damage in ("none", "no_verdict", "extra_field"):
        assert len(sent) == 1 and run.pending is None
        assert "PRIVATE_FIELD" not in json.dumps(sent)
        if damage == "no_verdict":
            assert projected["judge"] is None and projected["caseRubric"] == case["rubric"]
        assert len(sent[0]["training_feedback"][0]["expected"][0]["text"]) <= 512
    else:
        assert sent == [] and isinstance(run.pending, JobError)


def test_saved_state_resumes_the_same_epoch_without_charging_validation_twice(tmp_path):
    batches, decisions = [], []

    def provider(role, messages, **kwargs):
        if role == "decider":
            decisions.append(messages[1]["content"])
            return {"text": '{"choice":"200"}'}
        payload = json.loads(messages[1]["content"])
        batches.append([row["caseId"] for row in payload["training_feedback"]])
        return {"text": json.dumps(payload["current"])}

    run = job_run(tmp_path, choice(), provider)
    stop = run.should_stop

    def pause_after_one(state):
        if stop(state):
            return True
        if state.i == 0:
            run.search_stop = "time_limit"
            return True
        return False

    run.should_stop = pause_after_one
    run.execute()
    assert run.result["searchState"]["iterations"] == 1
    saved = jobs._saved_search(run.job, run.folder, tmp_path)
    run.job["attempts"].append(jobs.lifecycle.new_attempt(2, "continue-search", jobs.lifecycle.now()))
    cases = [row for rows in run.rows.values() for row in rows]
    resumed = jobs._Run(run.job, run.adapter, cases, provider, lambda: None, cancelled=lambda: None,
                        record_spend=lambda _: None, folder=run.folder, saved=saved)
    resumed.execute()
    assert [len(batch) for batch in batches] == [3, 2, 2]
    assert len({case for batch in batches for case in batch}) == 7
    assert [sum(marker in content for content in decisions) for marker in ("VALIDATION", "RESERVED")] == [1, 0]
    assert resumed.result["counts"]["searchEvaluations"] == 8 and resumed.result["searchStopReason"] == "max_proposals"


def test_custom_without_reference_can_send_generic_feedback(tmp_path):
    from test_reflection_evidence import custom_adapter, result

    adapter = custom_adapter()
    adapter.declaration["roles"] = {}
    adapter.declaration["input"]["evaluatorFields"] = []
    sent = []

    def provider(role, messages, **kwargs):
        sent.append(json.loads(messages[1]["content"]))
        return {"text": "Read the receipt."}

    case = {"id": "train1", "split": "train", "input": "Total?"}
    run = job_run(tmp_path, adapter, provider, cases=[case])
    run.begin("search", run.limits["maxMetricCalls"])
    seed = adapter.seed()
    records = run.make_reflective_dataset(seed, SimpleNamespace(trajectories=[result()]), [adapter.component])
    run.propose_new_texts(seed, records, [adapter.component])
    assert len(sent) == 1 and run.pending is None
    assert "expected" not in sent[0]["training_feedback"][0]


def test_custom_declared_and_present_reference_must_survive_projection(tmp_path):
    from test_reflection_evidence import custom_adapter, result

    adapter = custom_adapter()
    adapter.declaration["roles"] = {}
    case = {"id": "train1", "split": "train", "input": "Total?", "expected": "100"}
    run = job_run(tmp_path, adapter, lambda *_args, **_kwargs: {"text": "Read the receipt."}, cases=[case])
    run.begin("search", run.limits["maxMetricCalls"])
    records = run.make_reflective_dataset(adapter.seed(), SimpleNamespace(trajectories=[result(expected="100")]), [adapter.component])
    records[adapter.component][0].pop("expected")
    run.propose_new_texts(adapter.seed(), records, [adapter.component])
    assert isinstance(run.pending, JobError) and run.result["counts"]["modelCalls"]["reflection"] == 0


@pytest.mark.parametrize("damage", ["component", "criterion", "expected", "other-target", "default", "none"])
def test_custom_projection_matches_sealed_values_and_component_even_with_hidden_credentials(tmp_path, damage):
    from test_reflection_evidence import custom_adapter, result

    adapter = custom_adapter()
    adapter.declaration["roles"] = {}
    case = {"id": "train1", "split": "train", "input": "Total?", "expected": "100 PRIVATE_KEY", "criteria": {"unit": "USD"}}
    if damage == "default":
        adapter.declaration["input"].pop("evaluatorFields")
    sent = []

    def provider(role, messages, **kwargs):
        sent.append(messages[1]["content"])
        return {"text": "Read the receipt."}

    run = job_run(tmp_path, adapter, provider, cases=[case])
    run.begin("search", run.limits["maxMetricCalls"])
    original = adapter.reflection_messages

    def formatted(candidate, records):
        messages = original(candidate, records)
        body = json.loads(messages[1]["content"])
        if damage == "component":
            body["currentSkill"] = "Different component"
        if damage == "criterion":
            body["evaluation"]["rule"] = "Wrong rule"
        messages[1]["content"] = json.dumps(body)
        return messages

    adapter.reflection_messages = formatted
    record = result(expected=case["expected"], criteria=case["criteria"])
    dataset = run.make_reflective_dataset(adapter.seed(), SimpleNamespace(trajectories=[record]), [adapter.component])
    [row] = dataset[adapter.component]
    if damage == "expected":
        row["expected"] = "200"
    if damage == "other-target":
        row["evaluatorFields"]["criteria"]["unit"] = "EUR"
    run.propose_new_texts(adapter.seed(), dataset, [adapter.component])
    if damage in ("default", "none"):
        assert run.pending is None and len(sent) == 1 and "PRIVATE_KEY" not in sent[0]
    else:
        assert isinstance(run.pending, JobError) and run.pending.code == "reflection-evidence-mismatch"
        assert not sent


def test_reflection_failure_retries_only_the_interrupted_batch_from_saved_state(tmp_path):
    batches, decisions = [], []

    def provider(role, messages, **kwargs):
        if role == "decider":
            decisions.append(messages[1]["content"])
            return {"text": '{"choice":"200"}'}
        payload = json.loads(messages[1]["content"])
        batches.append([row["caseId"] for row in payload["training_feedback"]])
        if len(batches) == 1:
            raise JobError("Interrupted reflection", "synthetic-interruption")
        return {"text": json.dumps(payload["current"])}

    run = job_run(tmp_path, choice(), provider)
    with pytest.raises(JobError, match="Interrupted reflection"):
        run.execute()
    saved = jobs._saved_search(run.job, run.folder, tmp_path)
    run.job["attempts"].append(jobs.lifecycle.new_attempt(2, "continue-search", jobs.lifecycle.now()))
    cases = [row for rows in run.rows.values() for row in rows]
    resumed = jobs._Run(run.job, run.adapter, cases, provider, lambda: None, cancelled=lambda: None,
                        record_spend=lambda _: None, folder=run.folder, saved=saved)
    resumed.execute()
    assert batches[0] == batches[1] and [len(batch) for batch in batches] == [3, 3, 2, 2]
    assert len({case for batch in batches[1:] for case in batch}) == 7
    assert [sum(marker in content for content in decisions) for marker in ("VALIDATION", "RESERVED")] == [1, 0]
    assert resumed.result["counts"]["searchEvaluations"] == 11
