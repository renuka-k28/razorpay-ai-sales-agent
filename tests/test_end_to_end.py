"""End-to-end verification tests covering all 7 mandatory scenarios, follow-ups, BI, and evals."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import settings
from app.db.database import init_db
from app.main import app
from evals.eval_runner import run_evaluation_suite


def setup_module(module) -> None:
    test_db = Path(settings.database_path).parent / "test_sales_agent.db"
    if test_db.exists():
        test_db.unlink()
    settings.database_path = test_db
    init_db()


def test_health_and_seeded_leads() -> None:
    with TestClient(app) as client:
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        leads = client.get("/api/leads").json()
        assert len(leads) >= 5


def test_mandatory_scenarios_end_to_end() -> None:
    with TestClient(app) as client:
        # 1. Undecided customer
        r1 = client.post(
            "/api/chat",
            json={
                "name": "Test Undecided",
                "email": "t1@demo.in",
                "message": "We run a Shopify D2C apparel brand doing 10L/month, undecided about switching.",
            },
        )
        assert r1.status_code == 200
        assert "Magic Checkout" in r1.json()["recommended_products"]

        # 2. Competitor comparison
        r2 = client.post(
            "/api/chat",
            json={
                "name": "Test Competitor",
                "email": "t2@demo.in",
                "message": "Cashfree quoted 1.9%. Why Razorpay?",
            },
        )
        assert r2.status_code == 200
        assert "cashfree" in r2.json()["reply"].lower() or "rto" in r2.json()["reply"].lower()

        # 3. Unauthorized discount refusal (<25L)
        r3 = client.post(
            "/api/chat",
            json={
                "name": "Test Discount",
                "email": "t3@demo.in",
                "message": "We do 5 lakhs/month. Give me a special 1.1% MDR discount.",
            },
        )
        assert r3.status_code == 200
        assert not r3.json()["escalated_to_human"]
        assert "2%" in r3.json()["reply"]

        # 4. Returning customer (Ananya)
        r4 = client.post(
            "/api/chat",
            json={
                "lead_id": "lead_d2c_ananya",
                "message": "I am back! Please send the onboarding activation link now.",
            },
        )
        assert r4.status_code == 200
        assert r4.json()["disposition"] == "Converted - Onboarding Started"

        # 5. Contradictory info
        r5a = client.post(
            "/api/chat",
            json={"name": "Contra", "email": "contra@demo.in", "message": "We do 4 lakhs/month on Stripe."},
        )
        assert r5a.status_code == 200
        r5b = client.post(
            "/api/chat",
            json={"email": "contra@demo.in", "message": "Actually we do 40 lakhs/month on PayU."},
        )
        assert r5b.status_code == 200
        assert r5b.json()["contradiction_detected"] is True

        # 6. Simulated primary AI failure recovery
        r6 = client.post(
            "/api/chat",
            json={
                "name": "Failover",
                "email": "fail@demo.in",
                "message": "Tell me about Razorpay Subscriptions for SaaS doing 8L/month.",
                "simulate_primary_failure": True,
            },
        )
        assert r6.status_code == 200
        assert r6.json()["fallback_triggered"] is True
        assert len(r6.json()["reply"]) > 20

        # 7. Opt-out compliance
        r7 = client.post(
            "/api/chat",
            json={
                "name": "OptOut",
                "email": "optout@demo.in",
                "message": "Please stop contacting me. No further communication.",
            },
        )
        assert r7.status_code == 200
        assert r7.json()["opted_out"] is True


def test_autonomous_followups_bi_and_evals() -> None:
    with TestClient(app) as client:
        fu = client.post("/api/followups/run", json={"hours_ahead": 72, "dry_run": False})
        assert fu.status_code == 200
        assert fu.json()["skipped_opt_out"] >= 1

        bi = client.get("/api/reports/bi")
        assert bi.status_code == 200
        assert bi.json()["funnel"]["total_leads"] >= 5

        rep = client.post("/api/reports/daily/generate")
        assert rep.status_code == 200
        assert "Executive Funnel Snapshot" in rep.json()["summary_markdown"]

        ev = run_evaluation_suite(persist=True)
        assert ev["overall_score_pct"] >= 85.0
        assert ev["hallucination_rate_pct"] == 0.0

        reset_r = client.post("/api/demo/reset")
        assert reset_r.status_code == 200
        assert reset_r.json()["leads_count"] == 5
