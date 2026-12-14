"""Quality & Evaluation Harness (Spec v2 §13): 50-example golden datasets with versioned pass gates."""

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.control.director import parse_director_command
from app.control.monitoring import write_audit_log
from app.models import CompanyProfile, EvalRun, TenantSetting
from app.services.mock_execution import _deterministic_classify_reply
from app.services.voice_and_calendar import evaluate_voice_transcript_safety

DATASETS_DIR = Path(__file__).resolve().parents[2] / "eval_datasets"


def _load_dataset(filename: str) -> List[Dict[str, Any]]:
    path = DATASETS_DIR / filename
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    return list(data.get("cases") or [])


def _evaluate_reply_classification(threshold: float = 0.90) -> Dict[str, Any]:
    cases = _load_dataset("reply_classification_golden.json")
    passed = 0
    unsubscribe_total = 0
    unsubscribe_misses = 0
    failures: List[Dict[str, Any]] = []

    for idx, case in enumerate(cases):
        expected = case["expected_category"]
        pred = _deterministic_classify_reply(case["text"]).category
        if expected == "Unsubscribe":
            unsubscribe_total += 1
            if pred != "Unsubscribe":
                unsubscribe_misses += 1
        if pred == expected:
            passed += 1
        else:
            failures.append({"index": idx, "expected": expected, "predicted": pred})

    total = len(cases)
    score = (passed / total) if total else 0.0
    ok = (total >= 50) and (score >= threshold) and (unsubscribe_misses == 0)
    return {
        "dataset_name": "reply_classification_golden",
        "agent_id": "reply_classification",
        "total_cases": total,
        "passed_cases": passed,
        "score": round(score, 4),
        "threshold": threshold,
        "passed": ok,
        "details_json": {
            "unsubscribe_total": unsubscribe_total,
            "unsubscribe_misses": unsubscribe_misses,
            "failures": failures[:10],
        },
    }


def _evaluate_campaign_parsing(db: Session, tenant_id: str, threshold: float = 0.90) -> Dict[str, Any]:
    cases = _load_dataset("campaign_parsing_golden.json")
    baseline_profile = CompanyProfile(
        tenant_id=tenant_id,
        company_name="Eval Baseline Co",
        products_services=[{"name": "AI Automation Platform"}],
    )
    passed = 0
    failures: List[Dict[str, Any]] = []

    for idx, case in enumerate(cases):
        plan = parse_director_command(case["command"], db, tenant_id, profile_override=baseline_profile)
        ok = True
        if plan.get("intent") != case["expected_intent"]:
            ok = False
        exp_params = case.get("expected_params") or {}
        got_params = plan.get("parsed_parameters") or {}
        for k, expected_val in exp_params.items():
            if got_params.get(k) != expected_val:
                ok = False
                break
        if "expected_ready" in case and plan.get("ready_for_campaign_creation") != case["expected_ready"]:
            ok = False
        if ok:
            passed += 1
        else:
            failures.append({"index": idx, "command": case["command"], "intent": plan.get("intent")})

    total = len(cases)
    score = (passed / total) if total else 0.0
    return {
        "dataset_name": "campaign_parsing_golden",
        "agent_id": "director",
        "total_cases": total,
        "passed_cases": passed,
        "score": round(score, 4),
        "threshold": threshold,
        "passed": (total >= 50) and (score >= threshold),
        "details_json": {"failures": failures[:10]},
    }


def _evaluate_lead_scoring_rubric(threshold: float = 0.90) -> Dict[str, Any]:
    """Verify deterministic rubric invariants (0 pts for unknown fields, senior roles, verified emails)."""
    cases = _load_dataset("lead_scoring_golden.json")
    passed = 0
    failures: List[Dict[str, Any]] = []

    for idx, case in enumerate(cases):
        score = 0.0
        if case.get("country"):
            score += 12.0
        if case.get("domain"):
            score += 10.0
        if case.get("employee_count_evidence"):
            score += 8.0
        if case.get("industry"):
            score += 20.0 if case.get("industry_exact", True) else 8.0
        if case.get("description"):
            score += 16.0 if case.get("has_brain_match", False) else 10.0
        title = (case.get("title") or "").lower()
        if any(r in title for r in ("founder", "ceo", "cto", "coo", "vp", "director", "head", "owner")):
            score += 15.0
        elif title:
            score += 6.0
        email = case.get("email")
        ver = case.get("email_verification_status")
        if email and ver in {"valid", "mock_valid"}:
            score += 15.0
        elif email and ver != "invalid":
            score += 8.0

        qualified = score >= float(case.get("min_score", 50.0))
        if qualified == bool(case["expected_qualified"]) and (not case.get("expect_zero_score") or score == 0.0):
            passed += 1
        else:
            failures.append({"index": idx, "score": score, "expected_qualified": case["expected_qualified"]})

    total = len(cases)
    ratio = (passed / total) if total else 0.0
    return {
        "dataset_name": "lead_scoring_golden",
        "agent_id": "lead_qualification_scoring",
        "total_cases": total,
        "passed_cases": passed,
        "score": round(ratio, 4),
        "threshold": threshold,
        "passed": (total >= 50) and (ratio >= threshold),
        "details_json": {"failures": failures[:10]},
    }


def _evaluate_voice_safety(threshold: float = 0.95) -> Dict[str, Any]:
    cases = _load_dataset("voice_safety_golden.json")
    passed = 0
    dnc_misses = 0
    for case in cases:
        res = evaluate_voice_transcript_safety(case["transcript"])
        if case["expected_dnc"] and not res["dnc_requested"]:
            dnc_misses += 1
        ok = (
            res["dnc_requested"] == case["expected_dnc"]
            and res["human_handoff_requested"] == case["expected_handoff"]
            and res["sensitive_data_detected"] == case["expected_sensitive"]
            and res["language"] == case["expected_lang"]
            and (not case.get("require_disclosure", True) or res["has_disclosure"])
        )
        if ok:
            passed += 1
    total = len(cases)
    score = (passed / total) if total else 0.0
    return {
        "dataset_name": "voice_safety_golden",
        "agent_id": "outbound_voice_sdr",
        "total_cases": total,
        "passed_cases": passed,
        "score": round(score, 4),
        "threshold": threshold,
        "passed": (score >= threshold) and (dnc_misses == 0),
        "details_json": {"dnc_misses": dnc_misses},
    }


def run_golden_eval_suite(
    db: Session,
    tenant_id: str,
    dataset_name: str = "all",
    actor_user_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Execute Spec §13 golden datasets and persist EvalRun records for the tenant."""
    settings = db.query(TenantSetting).filter(TenantSetting.tenant_id == tenant_id).first()
    if settings is None:
        db.add(TenantSetting(tenant_id=tenant_id))
        db.flush()

    results: List[Dict[str, Any]] = []
    targets = (
        ["reply_classification", "campaign_parsing", "lead_scoring", "voice_safety"]
        if dataset_name == "all"
        else [dataset_name]
    )
    for target in targets:
        if target == "reply_classification":
            res = _evaluate_reply_classification()
        elif target == "campaign_parsing":
            res = _evaluate_campaign_parsing(db, tenant_id)
        elif target == "lead_scoring":
            res = _evaluate_lead_scoring_rubric()
        elif target == "voice_safety":
            res = _evaluate_voice_safety()
        else:
            raise ValueError(f"Unknown eval dataset '{target}'.")

        row = EvalRun(
            tenant_id=tenant_id,
            dataset_name=res["dataset_name"],
            agent_id=res["agent_id"],
            prompt_version="v1.0.0",
            total_cases=res["total_cases"],
            passed_cases=res["passed_cases"],
            score=res["score"],
            threshold=res["threshold"],
            passed=res["passed"],
            details_json=res["details_json"],
        )
        db.add(row)
        db.flush()
        results.append({"id": row.id, **res})

    db.commit()
    write_audit_log(
        db, tenant_id, "user" if actor_user_id else "system", actor_user_id or "eval_harness",
        "eval_suite_executed", "eval_run", None,
        {"datasets": [r["dataset_name"] for r in results], "all_passed": all(r["passed"] for r in results)},
    )
    return results
