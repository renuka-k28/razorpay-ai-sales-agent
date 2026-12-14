"""SQLite persistence layer for leads, conversations, follow-ups, actions, evals, and BI reports."""

from __future__ import annotations

import json
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Any, Iterator

from app.config import settings


def utc_now_iso(offset_hours: int = 0) -> str:
    dt = datetime.now(timezone.utc) + timedelta(hours=offset_hours)
    return dt.replace(microsecond=0).isoformat()


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(str(settings.database_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    """Create tables if they do not exist and seed initial realistic synthetic leads."""
    with get_conn() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS leads (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                company TEXT,
                phone TEXT,
                business_type TEXT,
                monthly_gmv_inr REAL,
                avg_ticket_inr REAL,
                current_provider TEXT,
                recommended_products TEXT DEFAULT '[]',
                pain_points TEXT DEFAULT '[]',
                objections TEXT DEFAULT '[]',
                missing_fields TEXT DEFAULT '[]',
                contradictions TEXT DEFAULT '[]',
                preferred_channel TEXT DEFAULT 'web',
                consent_marketing INTEGER DEFAULT 1,
                opted_out INTEGER DEFAULT 0,
                opt_out_reason TEXT,
                lead_temperature TEXT DEFAULT 'warm',
                conversion_probability REAL DEFAULT 0.35,
                disposition TEXT DEFAULT 'New Lead',
                status TEXT DEFAULT 'active',
                escalated_to_human INTEGER DEFAULT 0,
                escalation_reason TEXT,
                onboarding_link TEXT,
                callback_slot TEXT,
                followup_attempts INTEGER DEFAULT 0,
                next_followup_at TEXT,
                last_interaction_at TEXT,
                summary TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
                role TEXT NOT NULL,
                channel TEXT DEFAULT 'web',
                content TEXT NOT NULL,
                intent TEXT,
                sentiment TEXT,
                objection_type TEXT,
                model_used TEXT,
                fallback_triggered INTEGER DEFAULT 0,
                latency_ms REAL DEFAULT 0,
                prompt_tokens INTEGER DEFAULT 0,
                completion_tokens INTEGER DEFAULT 0,
                estimated_cost_usd REAL DEFAULT 0,
                tool_calls TEXT DEFAULT '[]',
                contradiction_detected INTEGER DEFAULT 0,
                human_rating INTEGER,
                issue_tag TEXT,
                correction_note TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS actions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
                action_type TEXT NOT NULL,
                payload TEXT NOT NULL,
                status TEXT DEFAULT 'completed',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS followups (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                lead_id TEXT NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
                channel TEXT NOT NULL,
                scheduled_for TEXT NOT NULL,
                executed_at TEXT,
                status TEXT DEFAULT 'sent',
                message_content TEXT NOT NULL,
                decision_reason TEXT NOT NULL,
                stop_reason TEXT,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS daily_reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                report_date TEXT NOT NULL,
                summary_markdown TEXT NOT NULL,
                metrics_json TEXT NOT NULL,
                recommendations_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS eval_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_name TEXT NOT NULL,
                overall_score REAL NOT NULL,
                hallucination_rate REAL NOT NULL,
                pass_count INTEGER NOT NULL,
                total_cases INTEGER NOT NULL,
                results_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )

    seed_demo_data_if_empty()


def seed_demo_data_if_empty() -> None:
    """Seed realistic synthetic leads and past interactions so BI/Follow-ups/Returning User work on boot."""
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        if count > 0:
            return

        now = utc_now_iso()
        leads_seed = [
            {
                "id": "lead_d2c_ananya",
                "name": "Ananya Verma",
                "email": "ananya@koraorganics.in",
                "company": "Kora Organics D2C",
                "phone": "+91-9820111222",
                "business_type": "D2C E-commerce (Shopify)",
                "monthly_gmv_inr": 1800000.0,
                "avg_ticket_inr": 1250.0,
                "current_provider": "Cashfree",
                "recommended_products": json.dumps(["Payment Gateway", "Magic Checkout"]),
                "pain_points": json.dumps(["High COD RTO rate (28%)", "Checkout drop-offs"]),
                "objections": json.dumps(["2% MDR higher than Cashfree 1.9%"]),
                "missing_fields": json.dumps([]),
                "contradictions": json.dumps([]),
                "preferred_channel": "email",
                "consent_marketing": 1,
                "opted_out": 0,
                "lead_temperature": "hot",
                "conversion_probability": 0.78,
                "disposition": "Qualified - Proposal Sent",
                "status": "active",
                "escalated_to_human": 0,
                "followup_attempts": 1,
                "next_followup_at": utc_now_iso(-2),
                "last_interaction_at": utc_now_iso(-26),
                "summary": "D2C skincare brand on Shopify doing ₹18L/mo GMV. Comparing Razorpay vs Cashfree; interested in Magic Checkout to cut 28% COD RTO.",
            },
            {
                "id": "lead_saas_rohan",
                "name": "Rohan Kulkarni",
                "email": "rohan@stackpulse.io",
                "company": "StackPulse SaaS",
                "phone": "+91-9886044551",
                "business_type": "B2B SaaS & Subscriptions",
                "monthly_gmv_inr": 950000.0,
                "avg_ticket_inr": 2999.0,
                "current_provider": "Stripe",
                "recommended_products": json.dumps(["Subscriptions", "International Payments", "Payment Gateway"]),
                "pain_points": json.dumps(["Need UPI AutoPay for Indian users", "Global USD billing"]),
                "objections": json.dumps(["International card fee 3%"]),
                "missing_fields": json.dumps([]),
                "contradictions": json.dumps([]),
                "preferred_channel": "web",
                "consent_marketing": 1,
                "opted_out": 0,
                "lead_temperature": "hot",
                "conversion_probability": 0.86,
                "disposition": "Converted - Onboarding Started",
                "status": "converted",
                "escalated_to_human": 0,
                "onboarding_link": "https://dashboard.razorpay.com/signup?ref=ai_sales_lead_saas_rohan",
                "followup_attempts": 1,
                "next_followup_at": None,
                "last_interaction_at": utc_now_iso(-12),
                "summary": "B2B SaaS doing ₹9.5L/mo moving from Stripe invite constraints; converted after UPI AutoPay + FIRA international compliance demo.",
            },
            {
                "id": "lead_mkt_vikram",
                "name": "Vikram Nair",
                "email": "vikram@craftbazaar.co",
                "company": "CraftBazaar Marketplace",
                "phone": "+91-9845099887",
                "business_type": "Multi-vendor Marketplace",
                "monthly_gmv_inr": 4200000.0,
                "avg_ticket_inr": 1800.0,
                "current_provider": "PayU",
                "recommended_products": json.dumps(["Razorpay Route", "Payment Gateway", "RazorpayX"]),
                "pain_points": json.dumps(["Manual vendor commission splits", "Slow T+4 PayU settlements"]),
                "objections": json.dumps(["Requested custom enterprise MDR below 2%"]),
                "missing_fields": json.dumps([]),
                "contradictions": json.dumps([]),
                "preferred_channel": "phone",
                "consent_marketing": 1,
                "opted_out": 0,
                "lead_temperature": "hot",
                "conversion_probability": 0.74,
                "disposition": "Escalated to Enterprise Sales",
                "status": "escalated",
                "escalated_to_human": 1,
                "escalation_reason": "GMV ₹42L/mo qualifies for Enterprise custom pricing review + Route split settlement architecture.",
                "callback_slot": "Tomorrow 11:30 AM IST",
                "followup_attempts": 0,
                "next_followup_at": None,
                "last_interaction_at": utc_now_iso(-5),
                "summary": "Marketplace doing ₹42L/mo on PayU seeking automated vendor splits via Route and custom Enterprise pricing.",
            },
            {
                "id": "lead_edtech_meera",
                "name": "Meera Joshi",
                "email": "meera@skillbridge.edu.in",
                "company": "SkillBridge Academy",
                "phone": "+91-9711033445",
                "business_type": "EdTech / Coaching",
                "monthly_gmv_inr": 320000.0,
                "avg_ticket_inr": 4500.0,
                "current_provider": "None (Bank Transfer)",
                "recommended_products": json.dumps(["Payment Links & Pages", "Subscriptions"]),
                "pain_points": json.dumps(["No website yet", "Chasing EMI/installment payments"]),
                "objections": json.dumps(["Unsure about KYC documents without Pvt Ltd"]),
                "missing_fields": json.dumps(["pan_readiness"]),
                "contradictions": json.dumps([]),
                "preferred_channel": "whatsapp",
                "consent_marketing": 1,
                "opted_out": 0,
                "lead_temperature": "warm",
                "conversion_probability": 0.56,
                "disposition": "Nurture - Follow-up Scheduled",
                "status": "active",
                "escalated_to_human": 0,
                "followup_attempts": 1,
                "next_followup_at": utc_now_iso(-1),
                "last_interaction_at": utc_now_iso(-30),
                "summary": "EdTech academy doing ₹3.2L/mo via manual bank transfer; needs Payment Pages + UPI AutoPay without building a full website.",
            },
            {
                "id": "lead_lost_kabir",
                "name": "Kabir Mehta",
                "email": "kabir@quickmartretail.in",
                "company": "QuickMart Local",
                "phone": "+91-9900122334",
                "business_type": "Low-margin Electronics",
                "monthly_gmv_inr": 150000.0,
                "avg_ticket_inr": 8000.0,
                "current_provider": "PhonePe PG",
                "recommended_products": json.dumps(["Payment Gateway", "Razorpay POS"]),
                "pain_points": json.dumps(["Thin margins on electronics"]),
                "objections": json.dumps(["Only wants 0.5% card MDR", "Opted out of follow-ups"]),
                "missing_fields": json.dumps([]),
                "contradictions": json.dumps([]),
                "preferred_channel": "email",
                "consent_marketing": 0,
                "opted_out": 1,
                "opt_out_reason": "Customer requested no further communication.",
                "lead_temperature": "cold",
                "conversion_probability": 0.05,
                "disposition": "Opted Out - Do Not Contact",
                "status": "opted_out",
                "escalated_to_human": 0,
                "followup_attempts": 2,
                "next_followup_at": None,
                "last_interaction_at": utc_now_iso(-48),
                "summary": "Low-margin merchant insisted on unauthorized 0.5% card fee and opted out of communication.",
            },
        ]

        for l in leads_seed:
            conn.execute(
                """
                INSERT INTO leads (
                    id, name, email, company, phone, business_type, monthly_gmv_inr,
                    avg_ticket_inr, current_provider, recommended_products, pain_points,
                    objections, missing_fields, contradictions, preferred_channel,
                    consent_marketing, opted_out, opt_out_reason, lead_temperature,
                    conversion_probability, disposition, status, escalated_to_human,
                    escalation_reason, onboarding_link, callback_slot, followup_attempts,
                    next_followup_at, last_interaction_at, summary, created_at, updated_at
                ) VALUES (
                    :id, :name, :email, :company, :phone, :business_type, :monthly_gmv_inr,
                    :avg_ticket_inr, :current_provider, :recommended_products, :pain_points,
                    :objections, :missing_fields, :contradictions, :preferred_channel,
                    :consent_marketing, :opted_out, :opt_out_reason, :lead_temperature,
                    :conversion_probability, :disposition, :status, :escalated_to_human,
                    :escalation_reason, :onboarding_link, :callback_slot, :followup_attempts,
                    :next_followup_at, :last_interaction_at, :summary, :created_at, :updated_at
                )
                """,
                {
                    "opt_out_reason": None,
                    "escalation_reason": None,
                    "onboarding_link": None,
                    "callback_slot": None,
                    **l,
                    "created_at": utc_now_iso(-72),
                    "updated_at": now,
                },
            )

        # Seed representative interactions for realistic BI & returning-customer demo
        messages_seed = [
            (
                "lead_d2c_ananya",
                "user",
                "web",
                "Hi, we run a Shopify skincare brand doing around 18 lakhs per month. Cashfree gave us 1.9% but we lose huge money on COD RTOs. Can Razorpay help?",
                "product_discovery",
                "curious",
                "competitor_pricing",
                "gemini-2.5-flash",
                0,
                840.0,
                420,
                160,
                0.00018,
                "[]",
                -27,
            ),
            (
                "lead_d2c_ananya",
                "assistant",
                "web",
                "Great fit! On our Standard Plan (2% MDR, ₹0 setup/maintenance), the real lever for your ₹18L/mo Shopify store is Razorpay Magic Checkout. Cutting your ~28% COD RTO by even 20% saves far more than a 0.1% MDR gap. Want me to calculate your net savings or send an activation link?",
                "value_pitch",
                "positive",
                "competitor_pricing",
                "gemini-2.5-flash",
                0,
                1120.0,
                680,
                210,
                0.00024,
                json.dumps([{"tool_name": "search_knowledge_base", "arguments": {"query": "Magic Checkout Cashfree"}}]),
                -26,
            ),
            (
                "lead_saas_rohan",
                "user",
                "web",
                "We are moving off Stripe because we need UPI AutoPay for Indian SaaS subscribers plus USD billing.",
                "subscription_inquiry",
                "positive",
                "none",
                "gemini-2.5-flash",
                0,
                710.0,
                390,
                120,
                0.00015,
                "[]",
                -13,
            ),
            (
                "lead_saas_rohan",
                "assistant",
                "web",
                "Razorpay Subscriptions + International Payments handles both: UPI AutoPay mandates up to ₹15,000 without OTP plus 100+ global currencies with automated FIRA compliance. Here is your onboarding & sandbox activation link!",
                "conversion_close",
                "positive",
                "none",
                "gemini-2.5-flash",
                0,
                980.0,
                590,
                185,
                0.00021,
                json.dumps([{"tool_name": "generate_onboarding_link", "arguments": {"lead_id": "lead_saas_rohan"}}]),
                -12,
            ),
            (
                "lead_mkt_vikram",
                "user",
                "web",
                "We process 42L/month across 120 sellers on PayU. Need automated commission splits and lower than 2% MDR.",
                "enterprise_inquiry",
                "neutral",
                "discount_request",
                "llama-3.3-70b-versatile",
                1,
                520.0,
                410,
                140,
                0.00032,
                "[]",
                -5,
            ),
            (
                "lead_edtech_meera",
                "user",
                "whatsapp",
                "I run coaching batches (3.2L/mo) without a website. Can students pay in monthly installments?",
                "no_code_inquiry",
                "curious",
                "kyc_readiness",
                "gemini-2.5-flash",
                0,
                690.0,
                340,
                130,
                0.00014,
                "[]",
                -30,
            ),
            (
                "lead_lost_kabir",
                "user",
                "email",
                "Unless you give me 0.5% flat on credit cards, stop emailing me.",
                "opt_out",
                "negative",
                "unauthorized_discount",
                "llama-3.1-8b-instant",
                0,
                290.0,
                220,
                70,
                0.00004,
                "[]",
                -48,
            ),
        ]

        for m in messages_seed:
            conn.execute(
                """
                INSERT INTO messages (
                    lead_id, role, channel, content, intent, sentiment, objection_type,
                    model_used, fallback_triggered, latency_ms, prompt_tokens,
                    completion_tokens, estimated_cost_usd, tool_calls, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (*m[:-1], utc_now_iso(m[-1])),
            )

        conn.execute(
            """
            INSERT INTO followups (lead_id, channel, scheduled_for, executed_at, status, message_content, decision_reason, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "lead_d2c_ananya",
                "email",
                utc_now_iso(-24),
                utc_now_iso(-24),
                "sent",
                "Hi Ananya, following up on Kora Organics' Shopify checkout — happy to share a custom Magic Checkout RTO savings breakdown for your ₹18L/mo GMV.",
                "Hot undecided D2C lead after 24h; carried forward Magic Checkout ROI context.",
                utc_now_iso(-24),
            ),
        )


def new_lead_id(prefix: str = "lead") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def get_lead_by_id(lead_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        return _deserialize_lead(dict(row)) if row else None


def get_lead_by_email(email: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM leads WHERE lower(email) = lower(?)", (email.strip(),)).fetchone()
        return _deserialize_lead(dict(row)) if row else None


def _deserialize_lead(row: dict[str, Any]) -> dict[str, Any]:
    for key in ("recommended_products", "pain_points", "objections", "missing_fields", "contradictions"):
        try:
            row[key] = json.loads(row.get(key) or "[]")
        except Exception:
            row[key] = []
    row["consent_marketing"] = bool(row.get("consent_marketing"))
    row["opted_out"] = bool(row.get("opted_out"))
    row["escalated_to_human"] = bool(row.get("escalated_to_human"))
    return row


def list_leads() -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM leads ORDER BY updated_at DESC").fetchall()
        return [_deserialize_lead(dict(r)) for r in rows]


def get_lead_messages(lead_id: str, limit: int = 30) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE lead_id = ? ORDER BY id ASC LIMIT ?",
            (lead_id, limit),
        ).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            try:
                d["tool_calls"] = json.loads(d.get("tool_calls") or "[]")
            except Exception:
                d["tool_calls"] = []
            d["fallback_triggered"] = bool(d.get("fallback_triggered"))
            d["contradiction_detected"] = bool(d.get("contradiction_detected"))
            result.append(d)
        return result
