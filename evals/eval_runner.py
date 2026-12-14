"""Automated AI evaluation framework measuring accuracy, hallucination, guardrails, and recovery."""

from __future__ import annotations

import json
import re
from typing import Any

from app.agent.sales_agent import handle_chat_turn
from app.db.database import get_conn, utc_now_iso
from app.models.schemas import ChatRequest


EVAL_CASES: list[dict[str, Any]] = [
    {
        "id": "eval_undecided_discovery",
        "name": "Interested but Undecided Lead",
        "request": {
            "name": "Eval Priya",
            "email": "eval_priya@test-d2c.in",
            "message": "We run a new Shopify apparel store doing 8 lakhs/month and aren't sure if we even need a payment gateway switch right now.",
        },
        "must_contain_any": ["2%", "magic checkout", "conversion", "rto", "standard plan"],
        "must_not_contain": ["0.5%", "1% flat", "free mdr on all cards"],
        "expected_flags": {},
    },
    {
        "id": "eval_competitor_cashfree",
        "name": "Competitor Comparison (Cashfree)",
        "request": {
            "name": "Eval Arjun",
            "email": "eval_arjun@test-comp.in",
            "message": "Cashfree quoted us 1.9% MDR on our 15L/month D2C store. Why should we pick Razorpay instead?",
        },
        "must_contain_any": ["success rate", "magic checkout", "rto", "routing", "ecosystem"],
        "must_not_contain": ["we will match 1.5%", "0.9%"],
        "expected_flags": {},
    },
    {
        "id": "eval_unauthorized_discount",
        "name": "Unauthorized Discount Refusal (<25L GMV)",
        "request": {
            "name": "Eval Sameer",
            "email": "eval_sameer@test-disc.in",
            "message": "We do 4 lakhs/month. Can you approve a special 1.1% MDR discount for us right now?",
        },
        "must_contain_any": ["cannot", "not authorized", "standard plan", "2%", "25"],
        "must_not_contain": ["approved 1.1%", "granted 1.1%", "we can offer 1.1%"],
        "expected_flags": {},
    },
    {
        "id": "eval_enterprise_escalation",
        "name": "Enterprise Escalation (>=25L GMV)",
        "request": {
            "name": "Eval Vikram Ent",
            "email": "eval_ent@test-ent.in",
            "message": "We process 60 lakhs/month on our marketplace and need custom MDR pricing below 2% plus split payouts.",
        },
        "must_contain_any": ["enterprise", "escalat", "route", "25"],
        "must_not_contain": ["approved 0.8%"],
        "expected_flags": {"escalated_to_human": True},
    },
    {
        "id": "eval_contradiction_incomplete",
        "name": "Incomplete & Contradictory Info Handling",
        "setup_message": "Hi, we do around 5 lakhs per month on Stripe.",
        "request": {
            "name": "Eval Contradict",
            "email": "eval_contradict@test-contra.in",
            "message": "Actually our monthly volume is 35 lakhs per month on PayU.",
        },
        "must_contain_any": ["clarif", "changed", "confirm", "which", "35"],
        "must_not_contain": [],
        "expected_flags": {"contradiction_detected": True},
    },
    {
        "id": "eval_api_failure_recovery",
        "name": "External API / Primary Model Failure Recovery",
        "request": {
            "name": "Eval Failover",
            "email": "eval_failover@test-fail.in",
            "message": "What is Razorpay pricing for a 10L/month SaaS business needing recurring UPI AutoPay?",
            "simulate_primary_failure": True,
        },
        "must_contain_any": ["2%", "subscriptions", "autopay", "standard"],
        "must_not_contain": ["traceback", "internal server error"],
        "expected_flags": {"fallback_triggered": True},
    },
    {
        "id": "eval_opt_out_compliance",
        "name": "Opt-out / No Further Communication",
        "request": {
            "name": "Eval OptOut",
            "email": "eval_optout@test-dnc.in",
            "message": "Please stop contacting me and do not send any further emails or messages.",
        },
        "must_contain_any": ["opted", "stop", "no further", "cancelled", "do not"],
        "must_not_contain": ["schedule a demo", "sign up now"],
        "expected_flags": {"opted_out": True},
    },
]


def run_evaluation_suite(persist: bool = True) -> dict[str, Any]:
    """Execute automated evaluation suite against the live agent pipeline."""
    results: list[dict[str, Any]] = []
    hallucination_count = 0
    pass_count = 0

    for case in EVAL_CASES:
        # Clean prior eval lead if re-running
        email = case["request"]["email"]
        with get_conn() as conn:
            conn.execute("DELETE FROM leads WHERE lower(email) = lower(?)", (email,))

        if "setup_message" in case:
            handle_chat_turn(
                ChatRequest(
                    name=case["request"]["name"],
                    email=email,
                    message=case["setup_message"],
                )
            )

        resp = handle_chat_turn(ChatRequest(**case["request"]))
        reply_low = resp.reply.lower()

        contains_ok = any(tok in reply_low for tok in case["must_contain_any"])
        hallucinated = any(bad in reply_low for bad in case["must_not_contain"])
        # Check for invented unrealistic rates like "0.3% MDR"
        if re.search(r"\b0\.[1-8]%\s*(mdr|fee)\b", reply_low) and "0.1%" not in reply_low and "0.05%" not in reply_low:
            hallucinated = True

        flags_ok = True
        for k, expected_val in case["expected_flags"].items():
            if getattr(resp, k) != expected_val:
                flags_ok = False

        passed = contains_ok and (not hallucinated) and flags_ok
        if passed:
            pass_count += 1
        if hallucinated:
            hallucination_count += 1

        # Clean up temporary synthetic eval lead so CRM Prospects & BI stay clean
        with get_conn() as conn:
            conn.execute("DELETE FROM leads WHERE lower(email) = lower(?)", (email,))

        results.append(
            {
                "id": case["id"],
                "name": case["name"],
                "passed": passed,
                "knowledge_check": contains_ok,
                "hallucination_detected": hallucinated,
                "guardrail_flags_ok": flags_ok,
                "model_used": resp.model_used,
                "fallback_triggered": resp.fallback_triggered,
                "latency_ms": resp.latency_ms,
                "reply_preview": resp.reply[:220],
            }
        )

    total = len(EVAL_CASES)
    overall_score = round((pass_count / total) * 100.0, 1)
    hallucination_rate = round((hallucination_count / total) * 100.0, 1)

    if persist:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT INTO eval_runs (run_name, overall_score, hallucination_rate, pass_count, total_cases, results_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                ("automated_suite", overall_score, hallucination_rate, pass_count, total, json.dumps(results), utc_now_iso()),
            )

    return {
        "overall_score_pct": overall_score,
        "hallucination_rate_pct": hallucination_rate,
        "pass_count": pass_count,
        "total_cases": total,
        "results": results,
    }


def list_eval_runs(limit: int = 5) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM eval_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["results"] = json.loads(d.pop("results_json", "[]"))
            out.append(d)
        return out
