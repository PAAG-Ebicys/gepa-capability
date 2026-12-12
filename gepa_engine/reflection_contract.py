"""Check the rendered training evidence against the engine's contract before any reflection call."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from copy import deepcopy
from typing import Any

from . import custom, jev, skill
from .artifacts import Adapter
from .datasets import canonical_json
from .errors import JobError
from .reflection_evidence import public


def _require(ok: bool, field: str) -> None:
    if not ok:
        raise JobError(f"La solicitud de reflexión perdió o alteró la evidencia de entrenamiento ({field}). "
                       "Se detuvo antes de enviarla.", "reflection-evidence-mismatch")


def _skill_case(row: Mapping[str, Any], case: Mapping[str, Any], judged: bool) -> None:
    # Compare against the authorized projection. Long checks are excerpts, never the full file.
    targets = case.get("expected", [])
    expected = skill.reflection_targets(targets)
    _require(canonical_json(row.get("expected")) == canonical_json(expected), "expected")
    checks = row.get("checks", [])
    _require(isinstance(checks, list) and len(checks) >= len(targets), "checks")
    for target, check in zip(targets, checks):
        _require(isinstance(check, dict) and check.get("type") == target["type"]
                 and check.get("name") == public(skill.check_name(target))
                 and check.get("required") is bool(target.get("required"))
                 and isinstance(check.get("passed"), bool), "checks")
    if judged:
        _require(row.get("caseRubric") == public(case.get("rubric", [])) and "judge" in row
                 and (row["judge"] is None or isinstance(row["judge"], dict)), "caseRubric")


def checked_messages(adapter: Adapter, candidate: Mapping[str, str], records: list[dict[str, Any]],
                     training: Sequence[Mapping[str, Any]]) -> list[dict[str, str]]:
    """Verify what will actually be sent. Do not parse natural-language feedback or log case values."""
    messages = adapter.reflection_messages(dict(candidate), deepcopy(records))
    try:
        [body] = [m["content"] for m in messages if m["role"] == "user"]
        payload = json.loads(body)
    except (TypeError, ValueError, KeyError):
        raise JobError("La solicitud de reflexión no tiene un único mensaje de datos válido.", "reflection-evidence-mismatch") from None
    _require(isinstance(payload, dict) and bool(records) and
             canonical_json(payload.get("training_feedback")) == canonical_json(records), "training_feedback")
    if isinstance(adapter, (jev.JevChoiceAdapter, skill.SkillSessionAdapter, custom.CustomAdapter)):
        surface = adapter.surface
        if isinstance(surface, skill.SkillSurface):
            _require(payload.get("currentSkill") == surface.decode(candidate), "currentSkill")
        elif isinstance(surface, jev.PolicySurface):
            _require(payload.get("current") == surface.decode(candidate).surface(), "current")
    if isinstance(adapter, jev.JevChoiceAdapter):
        _require(payload.get("evaluation") == jev.EVALUATOR, "evaluation")
    elif isinstance(adapter, skill.SkillSessionAdapter):
        evaluator = adapter.evaluator()
        evaluation = payload.get("evaluation")
        _require(isinstance(evaluation, dict) and evaluation.get("rule") == evaluator["aggregation"]["rule"]
                 and evaluation.get("rubric") == evaluator.get("rubric"), "evaluation")
    elif isinstance(adapter, custom.CustomAdapter):
        declared = adapter.declaration["evaluation"]
        _require(payload.get("evaluation") == {"evaluator": declared["name"], "description": declared["description"],
                                               "rule": declared["rule"]}, "evaluation")
    cases = {case["id"]: case for case in training}
    for row in records:
        identifier = row.get("caseId", "")
        _require(isinstance(identifier, str) and identifier in cases, "caseId")
        case = cases[identifier]
        if isinstance(adapter, jev.JevChoiceAdapter):
            _require(row.get("expected") == case["expected"], "expected")
        elif isinstance(adapter, skill.SkillSessionAdapter):
            _skill_case(row, case, adapter.judge is not None)
        elif isinstance(adapter, custom.CustomAdapter):
            targets = custom.reflection_targets(adapter, case)
            sent = {key: row[key] for key in ("expected", "evaluatorFields") if key in row}
            _require(canonical_json(sent) == canonical_json(targets), "evaluatorFields")
    return messages
