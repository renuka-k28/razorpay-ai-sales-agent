"""Autonomous follow-up decision engine respecting consent, opt-outs, cadence, and escalation."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.agent.tools import tool_escalate_to_human
from app.db.database import get_conn, list_leads, utc_now_iso
from app.llm.router import llm_router

MAX_FOLLOWUP_ATTEMPTS = 3


def _parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _compose_followup_message(lead: dict[str, Any], attempt_num: int) -> tuple[str, str]:
    prods = ", ".join(lead.get("recommended_products") or ["Razorpay Payment Gateway"])
    objs = ", ".join(lead.get("objections") or [])
    gmv = lead.get("monthly_gmv_inr")
    gmv_txt = f"₹{float(gmv)/100000:.1f}L/mo" if gmv else "your upcoming volume"

    prompt = (
        f"Write a concise (max 70 words) personalized Razorpay sales follow-up #{attempt_num} "
        f"via {lead.get('preferred_channel', 'email')} for {lead.get('name')} ({lead.get('company') or 'Prospect'}). "
        f"Context: {lead.get('summary')}. Products: {prods}. Objections: {objs or 'none'}. GMV: {gmv_txt}. "
        f"Return JSON: {{\"message\": \"...\", \"decision_reason\": \"...\"}}"
    )
    res = llm_router.generate(
        "You write crisp, respectful, non-pushy B2B fintech follow-ups grounded in prior context.",
        [{"role": "user", "content": prompt}],
        json_mode=True,
        prefer_fast=True,
    )
    if res.parsed_json and res.parsed_json.get("message"):
        return (
            str(res.parsed_json["message"]),
            str(res.parsed_json.get("decision_reason") or f"Follow-up #{attempt_num} via {lead.get('preferred_channel')}"),
        )

    # Deterministic context-carrying fallback
    if objs and "cashfree" in objs.lower():
        msg = (
            f"Hi {lead['name']}, following up on {lead.get('company') or 'your store'} ({gmv_txt}). "
            f"Beyond the 2% Standard Plan MDR (₹0 setup), {prods} can cut COD RTO losses and lift checkout conversion. "
            f"Want me to send your instant sandbox link or schedule a 10-min walkthrough?"
        )
    elif objs and "kyc" in objs.lower():
        msg = (
            f"Hi {lead['name']}, quick follow-up for {lead.get('company') or 'your academy'} — "
            f"you can start testing {prods} immediately with PAN + Bank details and go live without building a website. "
            f"Shall I share the onboarding checklist?"
        )
    else:
        msg = (
            f"Hi {lead['name']}, checking back in regarding {prods} for {gmv_txt}. "
            f"Happy to answer any pricing or integration questions—or send an instant sandbox link whenever you're ready."
        )
    reason = f"Attempt #{attempt_num} ({lead.get('lead_temperature')} lead) via {lead.get('preferred_channel')} carrying context: {prods}."
    return msg, reason


def run_autonomous_followups(hours_ahead: int = 24, dry_run: bool = False) -> dict[str, Any]:
    """Evaluate all leads and autonomously execute due follow-ups, stops, or escalations."""
    now_dt = datetime.now(timezone.utc)
    horizon_dt = _parse_iso(utc_now_iso(hours_ahead)) or now_dt
    leads = list_leads()

    decisions: list[dict[str, Any]] = []
    sent_count = 0
    stopped_count = 0
    escalated_count = 0
    skipped_opt_out = 0

    for lead in leads:
        lid = lead["id"]
        if lead.get("opted_out") or not lead.get("consent_marketing"):
            skipped_opt_out += 1
            decisions.append({"lead_id": lid, "name": lead["name"], "action": "skipped_opt_out", "reason": "Opt-out / consent withdrawn"})
            continue

        if lead.get("status") != "active":
            decisions.append({"lead_id": lid, "name": lead["name"], "action": "skipped_terminal", "reason": f"Status is {lead.get('status')}"})
            continue

        attempts = int(lead.get("followup_attempts") or 0)
        if attempts >= MAX_FOLLOWUP_ATTEMPTS:
            stopped_count += 1
            if not dry_run:
                with get_conn() as conn:
                    conn.execute(
                        "UPDATE leads SET status = 'lost', disposition = 'Lost - Unresponsive', next_followup_at = NULL, updated_at = ? WHERE id = ?",
                        (utc_now_iso(), lid),
                    )
                    conn.execute(
                        """
                        INSERT INTO followups (lead_id, channel, scheduled_for, executed_at, status, message_content, decision_reason, stop_reason, created_at)
                        VALUES (?, ?, ?, ?, 'stopped', '', ?, ?, ?)
                        """,
                        (
                            lid,
                            lead.get("preferred_channel", "email"),
                            utc_now_iso(),
                            utc_now_iso(),
                            "Max autonomous follow-up attempts reached.",
                            f"Stopped after {attempts} attempts with no conversion.",
                            utc_now_iso(),
                        ),
                    )
            decisions.append({"lead_id": lid, "name": lead["name"], "action": "stopped", "reason": f"Reached max {MAX_FOLLOWUP_ATTEMPTS} attempts"})
            continue

        # Escalate stalled high-GMV leads
        gmv = float(lead.get("monthly_gmv_inr") or 0)
        if gmv >= 2_500_000 and attempts >= 1:
            escalated_count += 1
            if not dry_run:
                tool_escalate_to_human(lid, "High-GMV lead stalled in autonomous nurture; human AE outreach triggered.", "high")
            decisions.append({"lead_id": lid, "name": lead["name"], "action": "escalated", "reason": "High GMV (>=₹25L/mo) stalled"})
            continue

        due_dt = _parse_iso(lead.get("next_followup_at")) or now_dt
        if due_dt > horizon_dt:
            decisions.append({"lead_id": lid, "name": lead["name"], "action": "not_due_yet", "reason": f"Next scheduled at {due_dt.isoformat()}"})
            continue

        next_attempt = attempts + 1
        channel = lead.get("preferred_channel") or "email"
        msg, reason = _compose_followup_message(lead, next_attempt)
        next_offset = 12 if lead.get("lead_temperature") == "hot" else 48
        next_due = utc_now_iso(next_offset) if next_attempt < MAX_FOLLOWUP_ATTEMPTS else None

        sent_count += 1
        if not dry_run:
            with get_conn() as conn:
                conn.execute(
                    """
                    INSERT INTO followups (lead_id, channel, scheduled_for, executed_at, status, message_content, decision_reason, created_at)
                    VALUES (?, ?, ?, ?, 'sent', ?, ?, ?)
                    """,
                    (lid, channel, due_dt.isoformat(), utc_now_iso(), msg, reason, utc_now_iso()),
                )
                conn.execute(
                    "UPDATE leads SET followup_attempts = ?, next_followup_at = ?, updated_at = ? WHERE id = ?",
                    (next_attempt, next_due, utc_now_iso(), lid),
                )

        decisions.append(
            {
                "lead_id": lid,
                "name": lead["name"],
                "action": "followup_sent" if not dry_run else "would_send",
                "channel": channel,
                "attempt": next_attempt,
                "message": msg,
                "reason": reason,
            }
        )

    return {
        "evaluated_leads": len(leads),
        "followups_sent": sent_count,
        "stopped_leads": stopped_count,
        "escalated_leads": escalated_count,
        "skipped_opt_out": skipped_opt_out,
        "dry_run": dry_run,
        "decisions": decisions,
    }


def list_followups(limit: int = 50) -> list[dict[str, Any]]:
    with get_conn() as conn:
        rows = conn.execute(
            """
            SELECT f.*, l.name AS lead_name, l.company, l.status AS lead_status, l.opted_out
            FROM followups f
            JOIN leads l ON l.id = f.lead_id
            ORDER BY f.id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
