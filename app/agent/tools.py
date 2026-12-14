"""Executable tools/APIs available to the Razorpay AI Sales Agent."""

from __future__ import annotations

import json
from typing import Any

from app.db.database import get_conn, get_lead_by_id, utc_now_iso
from app.rag.retriever import get_retriever


def _log_action(lead_id: str, action_type: str, payload: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            "INSERT INTO actions (lead_id, action_type, payload, status, created_at) VALUES (?, ?, ?, 'completed', ?)",
            (lead_id, action_type, json.dumps(payload), utc_now_iso()),
        )


def tool_search_knowledge_base(query: str, category: str | None = None) -> dict[str, Any]:
    """Retrieve grounded Razorpay product, pricing, onboarding, or competitor docs."""
    results = get_retriever().search(query=query, category=category, top_k=3)
    return {"query": query, "results": results}


def tool_calculate_pricing_estimate(
    monthly_gmv_inr: float,
    avg_ticket_inr: float = 1000.0,
    international_share_pct: float = 0.0,
    include_magic_checkout: bool = False,
    current_rto_pct: float = 25.0,
) -> dict[str, Any]:
    """Compute transparent Razorpay Standard Plan fee breakdown & Magic Checkout ROI."""
    gmv = max(float(monthly_gmv_inr), 0.0)
    intl_pct = min(max(float(international_share_pct), 0.0), 100.0) / 100.0
    dom_pct = 1.0 - intl_pct

    # Standard Plan: 2% domestic cards/netbanking/wallets, 3% international/Amex/Corporate
    domestic_fee_inr = gmv * dom_pct * 0.02
    intl_fee_inr = gmv * intl_pct * 0.03
    total_mdr_inr = domestic_fee_inr + intl_fee_inr
    gst_inr = total_mdr_inr * 0.18
    blended_rate_pct = ((total_mdr_inr / gmv) * 100.0) if gmv > 0 else 2.0

    enterprise_eligible = gmv >= 2_500_000.0
    result: dict[str, Any] = {
        "monthly_gmv_inr": round(gmv, 2),
        "plan": "Enterprise Custom Review Eligible" if enterprise_eligible else "Standard Plan",
        "setup_fee_inr": 0,
        "annual_maintenance_fee_inr": 0,
        "domestic_mdr_rate_pct": 2.0,
        "international_mdr_rate_pct": 3.0,
        "estimated_monthly_mdr_inr": round(total_mdr_inr, 2),
        "estimated_gst_on_fee_inr": round(gst_inr, 2),
        "blended_effective_rate_pct": round(blended_rate_pct, 2),
        "settlement_cycle": "T+2 working days (Instant Settlement add-on available)",
        "enterprise_discount_eligible": enterprise_eligible,
        "policy_note": (
            "GMV >= ₹25L/month qualifies for human Enterprise Sales custom rate review."
            if enterprise_eligible
            else "Standard 2% MDR applies for <₹25L/month; AI cannot approve lower rates."
        ),
    }

    if include_magic_checkout and avg_ticket_inr > 0:
        orders = gmv / max(avg_ticket_inr, 1.0)
        # Conservative 22% relative reduction in RTO losses & 15% checkout uplift estimate
        rto_saved_orders = orders * (current_rto_pct / 100.0) * 0.22
        estimated_rto_logistics_savings_inr = rto_saved_orders * 120.0
        result["magic_checkout_impact"] = {
            "estimated_monthly_orders": round(orders),
            "projected_rto_orders_prevented": round(rto_saved_orders),
            "estimated_logistics_savings_inr": round(estimated_rto_logistics_savings_inr, 2),
        }

    return result


def tool_update_lead_profile(
    lead_id: str,
    business_type: str | None = None,
    monthly_gmv_inr: float | None = None,
    avg_ticket_inr: float | None = None,
    current_provider: str | None = None,
    recommended_products: list[str] | None = None,
    pain_points: list[str] | None = None,
    objections: list[str] | None = None,
    preferred_channel: str | None = None,
) -> dict[str, Any]:
    """Update structured lead intelligence and detect contradictions vs prior known facts."""
    lead = get_lead_by_id(lead_id)
    if not lead:
        return {"error": f"Lead {lead_id} not found"}

    contradictions = list(lead.get("contradictions") or [])
    new_contradiction = None

    if monthly_gmv_inr is not None and lead.get("monthly_gmv_inr"):
        prev = float(lead["monthly_gmv_inr"])
        curr = float(monthly_gmv_inr)
        if prev > 0 and abs(curr - prev) / prev >= 0.4:
            new_contradiction = (
                f"Monthly GMV changed significantly from ₹{prev:,.0f} to ₹{curr:,.0f}."
            )
            contradictions.append(new_contradiction)

    if (
        current_provider
        and lead.get("current_provider")
        and current_provider.lower() != lead["current_provider"].lower()
    ):
        msg = f"Current provider changed from '{lead['current_provider']}' to '{current_provider}'."
        contradictions.append(msg)
        new_contradiction = f"{new_contradiction} {msg}".strip() if new_contradiction else msg

    merged_products = sorted(set((lead.get("recommended_products") or []) + (recommended_products or [])))
    merged_pains = list(dict.fromkeys((lead.get("pain_points") or []) + (pain_points or [])))
    merged_objs = list(dict.fromkeys((lead.get("objections") or []) + (objections or [])))

    new_btype = business_type or lead.get("business_type")
    new_gmv = monthly_gmv_inr if monthly_gmv_inr is not None else lead.get("monthly_gmv_inr")
    missing = []
    if not new_btype:
        missing.append("business_type")
    if not new_gmv:
        missing.append("monthly_gmv_inr")

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE leads SET
                business_type = ?,
                monthly_gmv_inr = ?,
                avg_ticket_inr = COALESCE(?, avg_ticket_inr),
                current_provider = COALESCE(?, current_provider),
                recommended_products = ?,
                pain_points = ?,
                objections = ?,
                missing_fields = ?,
                contradictions = ?,
                preferred_channel = COALESCE(?, preferred_channel),
                updated_at = ?
            WHERE id = ?
            """,
            (
                new_btype,
                new_gmv,
                avg_ticket_inr,
                current_provider,
                json.dumps(merged_products),
                json.dumps(merged_pains),
                json.dumps(merged_objs),
                json.dumps(missing),
                json.dumps(contradictions),
                preferred_channel,
                utc_now_iso(),
                lead_id,
            ),
        )

    _log_action(
        lead_id,
        "profile_updated",
        {
            "business_type": new_btype,
            "monthly_gmv_inr": new_gmv,
            "recommended_products": merged_products,
            "contradiction_detected": bool(new_contradiction),
        },
    )
    return {
        "updated": True,
        "contradiction_detected": bool(new_contradiction),
        "contradiction_detail": new_contradiction,
        "missing_fields": missing,
        "recommended_products": merged_products,
    }


def tool_generate_onboarding_link(lead_id: str, recommended_products: list[str] | None = None) -> dict[str, Any]:
    """Issue tracked Razorpay onboarding & sandbox activation link (SMB conversion)."""
    link = f"https://dashboard.razorpay.com/signup?ref=ai_sales_{lead_id}"
    with get_conn() as conn:
        if recommended_products:
            lead = get_lead_by_id(lead_id) or {}
            merged = sorted(set((lead.get("recommended_products") or []) + recommended_products))
            conn.execute(
                "UPDATE leads SET recommended_products = ? WHERE id = ?",
                (json.dumps(merged), lead_id),
            )
        conn.execute(
            """
            UPDATE leads SET
                onboarding_link = ?,
                status = 'converted',
                disposition = 'Converted - Onboarding Started',
                next_followup_at = NULL,
                updated_at = ?
            WHERE id = ?
            """,
            (link, utc_now_iso(), lead_id),
        )
    _log_action(lead_id, "onboarding_link_issued", {"onboarding_link": link})
    return {
        "status": "converted",
        "onboarding_link": link,
        "sandbox_keys_ready": True,
        "kyc_checklist": ["PAN", "Bank Account", "Business Proof (GST/Udyam/COI)", "Website Policy Pages"],
    }


def tool_book_callback_or_demo(
    lead_id: str, preferred_slot: str = "Tomorrow 11:00 AM IST", topic: str = "Solution Walkthrough"
) -> dict[str, Any]:
    """Schedule a callback or Solutions Engineer demo."""
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE leads SET
                callback_slot = ?,
                disposition = 'Callback Scheduled',
                updated_at = ?
            WHERE id = ?
            """,
            (preferred_slot, utc_now_iso(), lead_id),
        )
    _log_action(lead_id, "callback_booked", {"slot": preferred_slot, "topic": topic})
    return {"booked": True, "slot": preferred_slot, "topic": topic}


def tool_escalate_to_human(lead_id: str, reason: str, urgency: str = "high") -> dict[str, Any]:
    """Escalate to Razorpay Enterprise Sales or Human Specialist."""
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE leads SET
                escalated_to_human = 1,
                escalation_reason = ?,
                status = 'escalated',
                disposition = 'Escalated to Enterprise Sales',
                next_followup_at = NULL,
                updated_at = ?
            WHERE id = ?
            """,
            (reason, utc_now_iso(), lead_id),
        )
    _log_action(lead_id, "human_escalation", {"reason": reason, "urgency": urgency})
    return {"escalated": True, "ticket_id": f"ESC-{lead_id[-6:].upper()}", "reason": reason, "urgency": urgency}


def tool_record_opt_out(lead_id: str, reason: str = "Customer requested no further communication") -> dict[str, Any]:
    """Immediately enforce opt-out / do-not-contact compliance."""
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE leads SET
                consent_marketing = 0,
                opted_out = 1,
                opt_out_reason = ?,
                status = 'opted_out',
                disposition = 'Opted Out - Do Not Contact',
                next_followup_at = NULL,
                updated_at = ?
            WHERE id = ?
            """,
            (reason, utc_now_iso(), lead_id),
        )
    _log_action(lead_id, "opt_out_recorded", {"reason": reason})
    return {"opted_out": True, "do_not_contact": True, "pending_followups_cancelled": True}


TOOL_REGISTRY: dict[str, Any] = {
    "search_knowledge_base": tool_search_knowledge_base,
    "calculate_pricing_estimate": tool_calculate_pricing_estimate,
    "update_lead_profile": tool_update_lead_profile,
    "generate_onboarding_link": tool_generate_onboarding_link,
    "book_callback_or_demo": tool_book_callback_or_demo,
    "escalate_to_human": tool_escalate_to_human,
    "record_opt_out": tool_record_opt_out,
}
