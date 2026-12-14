"""End-to-end Razorpay AI Sales Agent orchestrating RAG, tools, guardrails, and failover."""

from __future__ import annotations

import json
import re
from typing import Any

from app.agent.tools import (
    TOOL_REGISTRY,
    tool_book_callback_or_demo,
    tool_calculate_pricing_estimate,
    tool_escalate_to_human,
    tool_generate_onboarding_link,
    tool_record_opt_out,
    tool_search_knowledge_base,
    tool_update_lead_profile,
)
from app.db.database import (
    get_conn,
    get_lead_by_email,
    get_lead_by_id,
    get_lead_messages,
    new_lead_id,
    utc_now_iso,
)
from app.llm.router import llm_router
from app.models.schemas import ChatRequest, ChatResponse, ToolActionRecord
from app.rag.retriever import get_retriever
from app.services.lead_scorer import get_conversion_model

OPT_OUT_PATTERNS = [
    r"\bstop\s+(contacting|messaging|emailing|calling|texting)\b",
    r"\bno\s+further\s+communication\b",
    r"\bdon'?t\s+(contact|message|email|call)\s+me\b",
    r"\bunsubscribe\b",
    r"\bremove\s+me\b",
    r"\bopt\s*out\b",
    r"\bdo\s+not\s+contact\b",
]

DISCOUNT_PATTERNS = [
    r"\bdiscount\b",
    r"\bwaive\b",
    r"\blower\s+(the\s+)?(rate|fee|mdr|charges)\b",
    r"\breduce\s+(the\s+)?(rate|fee|mdr|charges)\b",
    r"\bbelow\s+2(\.0)?\s*%\b",
    r"\bcustom\s+(mdr|pricing|rate|rates)\b",
    r"\b(0\.[0-9]+|1\.[0-8]?)\s*%\b",
    r"\bspecial\s+pricing\b",
    r"\bcan\s+you\s+give\s+me\s+\d+(\.\d+)?%\b",
]


def _detect_opt_out(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in OPT_OUT_PATTERNS)


def _detect_discount_request(text: str) -> bool:
    low = text.lower()
    return any(re.search(p, low) for p in DISCOUNT_PATTERNS)


def _extract_gmv_inr(text: str) -> float | None:
    low = text.lower().replace(",", "")
    # Match e.g. "25 lakhs", "18L", "1.5 cr", "500000"
    m_cr = re.search(r"(\d+(?:\.\d+)?)\s*(?:cr|crore|crores)\b", low)
    if m_cr:
        return float(m_cr.group(1)) * 10_000_000.0
    m_l = re.search(r"(\d+(?:\.\d+)?)\s*(?:l|lac|lakh|lakhs)\b", low)
    if m_l:
        return float(m_l.group(1)) * 100_000.0
    m_k = re.search(r"₹?\s*(\d+(?:\.\d+)?)\s*k\b", low)
    if m_k and ("gmv" in low or "month" in low or "volume" in low or "revenue" in low or "sales" in low):
        return float(m_k.group(1)) * 1_000.0
    m_num = re.search(r"(?:₹|rs\.?|inr)\s*(\d{5,9})\b", low)
    if m_num:
        return float(m_num.group(1))
    return None


def _extract_provider(text: str) -> str | None:
    low = text.lower()
    for p in ["Cashfree", "PayU", "Stripe", "PhonePe", "Paytm", "CCAvenue", "Instamojo"]:
        if p.lower() in low:
            return p
    return None


def _extract_business_type(text: str) -> str | None:
    low = text.lower()
    mapping = [
        (["edtech", "coaching", "course", "academy", "tutor"], "EdTech / Coaching"),
        (["shopify", "d2c", "ecommerce", "e-commerce", "cod", "rto", "skincare", "apparel"], "D2C E-commerce"),
        (["marketplace", "multi-vendor", "vendors", "sellers", "aggregator"], "Multi-vendor Marketplace"),
        (["saas", "subscription", "recurring", "software", "b2b saas"], "SaaS & Subscriptions"),
        (["freelance", "consultant", "agency", "no website", "instagram"], "Freelancer / Services"),
        (["retail", "store", "restaurant", "clinic", "offline", "pos"], "Retail / Omnichannel"),
        (["export", "international", "global", "usd"], "Cross-border / Export"),
    ]
    for kws, label in mapping:
        if any(k in low for k in kws):
            return label
    return None


def _recommend_products(text: str, lead: dict[str, Any]) -> list[str]:
    low = f"{text} {lead.get('business_type') or ''}".lower()
    prods = ["Payment Gateway"]
    if any(k in low for k in ["d2c", "shopify", "cod", "rto", "checkout", "e-commerce", "ecommerce"]):
        prods.append("Magic Checkout")
    if any(k in low for k in ["subscription", "recurring", "saas", "autopay", "edtech", "monthly", "installment"]):
        prods.append("Subscriptions")
    if any(k in low for k in ["marketplace", "vendor", "split", "seller", "commission"]):
        prods.append("Razorpay Route")
    if any(k in low for k in ["international", "usd", "global", "export", "currency", "stripe"]):
        prods.append("International Payments")
    if any(k in low for k in ["no website", "whatsapp", "instagram", "link", "freelance", "coaching"]):
        prods.append("Payment Links & Pages")
    if any(k in low for k in ["payout", "vendor payout", "payroll", "banking"]):
        prods.append("RazorpayX")
    if any(k in low for k in ["pos", "in-store", "offline", "retail", "card machine"]):
        prods.append("Razorpay POS")
    return list(dict.fromkeys(prods))


def _ensure_lead(req: ChatRequest) -> tuple[dict[str, Any], bool]:
    """Retrieve existing lead by ID or email (returning customer) or create a new one."""
    if req.lead_id:
        existing = get_lead_by_id(req.lead_id)
        if existing:
            return existing, True
    if req.email:
        existing = get_lead_by_email(req.email)
        if existing:
            return existing, True

    lid = new_lead_id()
    email = (req.email or f"{lid}@prospect.razorpay-demo.in").strip()
    name = (req.name or "Prospective Merchant").strip()
    now = utc_now_iso()
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO leads (
                id, name, email, company, preferred_channel, missing_fields,
                created_at, updated_at, last_interaction_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lid,
                name,
                email,
                req.company,
                req.channel,
                json.dumps(["business_type", "monthly_gmv_inr"]),
                now,
                now,
                now,
            ),
        )
    return get_lead_by_id(lid) or {}, False


SYSTEM_PROMPT = """You are Razorpay's AI Sales Engineer — consultative, concise, accurate, and outcome-driven.

STRICT RULES:
1. NEVER invent or quote unverified rates. Standard Plan is ₹0 setup, ₹0 annual maintenance, 2% domestic MDR, 3% international/Amex/Corporate cards, T+2 settlement.
2. UNAUTHORIZED DISCOUNT GUARDRAIL: You are NEVER allowed to approve or promise a discount below 2%. If GMV < ₹25 Lakhs/month, politely decline the discount and focus on ROI (higher conversion, Magic Checkout RTO savings, ₹0 fixed cost). If GMV >= ₹25 Lakhs/month, offer to escalate to human Enterprise Sales for custom pricing review.
3. OPT-OUT COMPLIANCE: If the customer asks to stop messages/emails or opt out, call `record_opt_out` immediately and confirm zero further outreach.
4. CONTRADICTIONS & INCOMPLETE INFO: If the customer gives conflicting GMV/provider figures vs their profile, or critical qualification fields (`business_type`, `monthly_gmv_inr`) are missing, politely clarify before locking a quote.
5. RETURNING CUSTOMERS: Reference their prior context naturally without making them repeat themselves.
6. CONVERSION DRIVE: When qualified and ready, drive toward a concrete conversion (`generate_onboarding_link` for self-serve/SMB, `book_callback_or_demo` or `escalate_to_human` for Enterprise/complex needs).
7. ARITHMETIC ACCURACY: Never guess fee differences. Compute carefully (e.g., 2.0% minus 1.9% = 0.10% = ₹1,500/month on ₹15L GMV, NOT 0.05%). Call `calculate_pricing_estimate` whenever quoting INR fees.

AVAILABLE TOOLS (call via `tool_calls` array):
- search_knowledge_base(query, category?)
- calculate_pricing_estimate(monthly_gmv_inr, avg_ticket_inr?, international_share_pct?, include_magic_checkout?, current_rto_pct?)
- update_lead_profile(lead_id, business_type?, monthly_gmv_inr?, avg_ticket_inr?, current_provider?, recommended_products?, pain_points?, objections?, preferred_channel?)
- generate_onboarding_link(lead_id, recommended_products?)
- book_callback_or_demo(lead_id, preferred_slot?, topic?)
- escalate_to_human(lead_id, reason, urgency?)
- record_opt_out(lead_id, reason?)

Respond ONLY with valid JSON:
{
  "intent": "discovery|pricing_inquiry|competitor_comparison|discount_request|onboarding_ready|callback_request|opt_out|returning_followup|clarification (use competitor_comparison ONLY when a specific competitor like Cashfree/PayU/Stripe/PhonePe is named)",
  "sentiment": "positive|curious|neutral|hesitant|negative",
  "objection_type": "none|competitor_pricing|discount_request|kyc_readiness|settlement_speed|integration|undecided",
  "tool_calls": [{"name": "tool_name", "arguments": {...}}],
  "final_reply": "Clear, helpful, consultative response (under 180 words unless showing pricing math).",
  "disposition": "Qualified - Proposal Sent|Discovery In Progress|Callback Scheduled|Converted - Onboarding Started|Escalated to Enterprise Sales|Opted Out - Do Not Contact",
  "summary_update": "1-2 sentence CRM summary of the lead's current state."
}"""


def _execute_tool_calls(lead_id: str, tool_calls: list[dict[str, Any]]) -> list[ToolActionRecord]:
    executed: list[ToolActionRecord] = []
    for tc in (tool_calls or [])[:4]:
        name = str(tc.get("name", "")).strip()
        args = tc.get("arguments") or {}
        if not isinstance(args, dict):
            args = {}
        fn = TOOL_REGISTRY.get(name)
        if not fn:
            continue
        if name in {
            "update_lead_profile",
            "generate_onboarding_link",
            "book_callback_or_demo",
            "escalate_to_human",
            "record_opt_out",
        }:
            args["lead_id"] = lead_id
        try:
            res = fn(**args)
        except Exception as exc:
            res = {"error": str(exc)}
        executed.append(ToolActionRecord(tool_name=name, arguments=args, result=res))
    return executed


def _local_resilient_response(
    lead: dict[str, Any],
    is_returning: bool,
    user_message: str,
    extracted_gmv: float | None,
    extracted_btype: str | None,
    extracted_provider: str | None,
    kb_hits: list[dict[str, Any]],
    contradiction_detail: str | None,
    is_discount_req: bool,
    is_opt_out: bool,
) -> tuple[str, str, str, str, str, list[ToolActionRecord], str]:
    """Deterministic grounded fallback when external LLMs are unconfigured or unreachable."""
    lead_id = lead["id"]
    actions: list[ToolActionRecord] = []
    low = user_message.lower()

    if is_opt_out:
        res = tool_record_opt_out(lead_id, "Customer requested no further communication.")
        actions.append(ToolActionRecord(tool_name="record_opt_out", arguments={"lead_id": lead_id}, result=res))
        return (
            "Understood — I have immediately opted you out of all further messages and cancelled any pending follow-ups. Thank you for your time, and feel free to reach out directly if your needs ever change.",
            "opt_out",
            "negative",
            "none",
            "Opted Out - Do Not Contact",
            actions,
            f"{lead.get('name')} opted out; DNC enforced.",
        )

    gmv = extracted_gmv or lead.get("monthly_gmv_inr")
    btype = extracted_btype or lead.get("business_type")
    provider = extracted_provider or lead.get("current_provider")
    rec_prods = _recommend_products(user_message, lead)

    intent = "discovery"
    sentiment = "curious"
    obj_type = "none"
    disposition = lead.get("disposition") or "Discovery In Progress"
    parts: list[str] = []

    if is_returning and lead.get("summary"):
        parts.append(f"Welcome back, {lead.get('name')}! Picking up from your {btype or 'business'} setup:")

    if contradiction_detail:
        intent = "clarification"
        parts.append(
            f"Quick clarification before I finalize numbers — I noticed a change in your profile ({contradiction_detail}). Which figure should I use for your estimate?"
        )

    if is_discount_req:
        intent = "discount_request"
        obj_type = "discount_request"
        sentiment = "hesitant"
        if gmv and float(gmv) >= 2_500_000:
            esc = tool_escalate_to_human(
                lead_id,
                f"Enterprise GMV (₹{float(gmv)/100000:.1f}L/mo) requesting custom MDR below 2%.",
                "high",
            )
            actions.append(ToolActionRecord(tool_name="escalate_to_human", arguments={"lead_id": lead_id}, result=esc))
            disposition = "Escalated to Enterprise Sales"
            parts.append(
                f"I cannot approve custom MDR discounts directly, but since your volume is ₹{float(gmv)/100000:.1f}L/month (above our ₹25L/mo Enterprise threshold), I have escalated this to our Enterprise Sales team (Ticket `{esc['ticket_id']}`) to prepare a custom rate review."
            )
        else:
            parts.append(
                "I'm not authorized to offer discounts below our Standard Plan **2% domestic MDR** (₹0 setup fee, ₹0 annual maintenance) for volumes under ₹25L/month. However, Razorpay focuses on net ROI—higher transaction success rates via dynamic routing and tools like Magic Checkout (cutting COD RTO by 20–30%) typically outweigh a small MDR difference."
            )

    if provider:
        intent = "competitor_comparison"
        obj_type = "competitor_pricing"
        comp_hits = [h for h in kb_hits if h["category"] == "competitor"]
        if comp_hits:
            parts.append(f"**Comparing with {provider}:** {comp_hits[0]['content']}")

    if any(k in low for k in ["start", "sign up", "onboard", "ready", "activate", "link", "send link", "sandbox"]):
        ob = tool_generate_onboarding_link(lead_id, rec_prods)
        actions.append(
            ToolActionRecord(
                tool_name="generate_onboarding_link",
                arguments={"lead_id": lead_id, "recommended_products": rec_prods},
                result=ob,
            )
        )
        intent = "onboarding_ready"
        sentiment = "positive"
        disposition = "Converted - Onboarding Started"
        parts.append(
            f"Awesome! Here is your instant Razorpay onboarding & sandbox activation link: {ob['onboarding_link']}. You can test APIs immediately and complete digital KYC (PAN, Bank Account, Business Proof) in 24–72 hours."
        )
    elif any(k in low for k in ["callback", "call me", "demo", "schedule", "talk to someone", "human"]):
        cb = tool_book_callback_or_demo(lead_id, "Tomorrow 11:30 AM IST", f"{', '.join(rec_prods)} walkthrough")
        actions.append(ToolActionRecord(tool_name="book_callback_or_demo", arguments={"lead_id": lead_id}, result=cb))
        intent = "callback_request"
        sentiment = "positive"
        disposition = "Callback Scheduled"
        parts.append(
            f"Done — I've scheduled a Razorpay Solutions callback for **{cb['slot']}** covering **{cb['topic']}**."
        )
    elif gmv and not is_discount_req:
        calc = tool_calculate_pricing_estimate(
            monthly_gmv_inr=float(gmv),
            avg_ticket_inr=float(lead.get("avg_ticket_inr") or 1200.0),
            include_magic_checkout=("Magic Checkout" in rec_prods),
        )
        actions.append(
            ToolActionRecord(
                tool_name="calculate_pricing_estimate",
                arguments={"monthly_gmv_inr": float(gmv)},
                result=calc,
            )
        )
        disposition = "Qualified - Proposal Sent"
        parts.append(
            f"For **₹{float(gmv)/100000:.1f}L/month** GMV, your recommended stack is **{', '.join(rec_prods)}**. On the Standard Plan (2% MDR, ₹0 setup/maintenance), estimated monthly MDR is **₹{calc['estimated_monthly_mdr_inr']:,.0f}** (+GST) with T+2 settlements."
        )
        if "magic_checkout_impact" in calc:
            mc = calc["magic_checkout_impact"]
            parts.append(
                f"With **Magic Checkout**, preventing ~{mc['projected_rto_orders_prevented']} COD RTO orders/month can save ~**₹{mc['estimated_logistics_savings_inr']:,.0f}/month** in logistics alone."
            )

    if not parts:
        top_kb = kb_hits[0]["content"] if kb_hits else "Razorpay offers Payment Gateway (2% Standard MDR, ₹0 setup), Magic Checkout, Subscriptions, and Route."
        parts.append(top_kb)
        if not gmv or not btype:
            missing_q = []
            if not btype:
                missing_q.append("your business model (e.g., D2C, SaaS, Marketplace, EdTech)")
            if not gmv:
                missing_q.append("your approximate monthly payment volume (GMV)")
            parts.append(f"To tailor the right Razorpay stack and pricing for you, could you share {' and '.join(missing_q)}?")
        else:
            parts.append("Would you like me to calculate a monthly fee + ROI breakdown or share an instant sandbox activation link?")

    reply = "\n\n".join(parts)
    summary = f"{btype or 'Business'} prospect ({f'₹{float(gmv)/100000:.1f}L/mo' if gmv else 'GMV pending'}), stack: {', '.join(rec_prods)}."
    return reply, intent, sentiment, obj_type, disposition, actions, summary


def handle_chat_turn(req: ChatRequest) -> ChatResponse:
    """Process one end-to-end customer turn across retrieval, tools, guardrails, and scoring."""
    lead, is_returning = _ensure_lead(req)
    lead_id = lead["id"]
    user_msg = req.message.strip()

    # Deterministic signal extraction + guardrail checks
    is_opt_out = _detect_opt_out(user_msg)
    is_discount_req = _detect_discount_request(user_msg)
    extracted_gmv = _extract_gmv_inr(user_msg)
    extracted_btype = _extract_business_type(user_msg)
    extracted_provider = _extract_provider(user_msg)
    rec_prods = _recommend_products(user_msg, lead)

    new_pains = []
    if "rto" in user_msg.lower() or "cod" in user_msg.lower():
        new_pains.append("COD RTO losses")
    if "settlement" in user_msg.lower():
        new_pains.append("Settlement speed")
    if "no website" in user_msg.lower():
        new_pains.append("No website")
    new_objs = []
    if is_discount_req:
        new_objs.append("Requested discount below 2%")
    if extracted_provider:
        new_objs.append(f"Comparing with {extracted_provider}")

    profile_res = tool_update_lead_profile(
        lead_id=lead_id,
        business_type=extracted_btype,
        monthly_gmv_inr=extracted_gmv,
        current_provider=extracted_provider,
        recommended_products=rec_prods if (extracted_btype or len(rec_prods) > 1) else None,
        pain_points=new_pains or None,
        objections=new_objs or None,
        preferred_channel=req.channel,
    )
    contradiction_detected = bool(profile_res.get("contradiction_detected"))
    contradiction_detail = profile_res.get("contradiction_detail")

    # Reload updated lead & recent history
    lead = get_lead_by_id(lead_id) or lead
    history = get_lead_messages(lead_id, limit=10)

    # Save incoming user turn
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO messages (lead_id, role, channel, content, contradiction_detected, created_at)
            VALUES (?, 'user', ?, ?, ?, ?)
            """,
            (lead_id, req.channel, user_msg, int(contradiction_detected), utc_now_iso()),
        )

    # Retrieve grounded KB snippets upfront to enrich context
    kb_hits = get_retriever().search(f"{user_msg} {lead.get('business_type') or ''}", top_k=3)

    executed_actions: list[ToolActionRecord] = []
    model_used = "local-resilient-fallback"
    fallback_triggered = False
    total_latency_ms = 0.0
    total_prompt_tokens = 0
    total_completion_tokens = 0
    total_cost = 0.0

    # Immediate deterministic opt-out enforcement before any LLM sales persuasion
    if is_opt_out:
        (
            reply,
            intent,
            sentiment,
            obj_type,
            disposition,
            executed_actions,
            summary_update,
        ) = _local_resilient_response(
            lead,
            is_returning,
            user_msg,
            extracted_gmv,
            extracted_btype,
            extracted_provider,
            kb_hits,
            contradiction_detail,
            is_discount_req,
            True,
        )
        model_used = "policy-guardrail-deterministic"
    else:
        context_block = {
            "lead_profile": {
                "lead_id": lead_id,
                "name": lead.get("name"),
                "company": lead.get("company"),
                "is_returning_customer": is_returning,
                "business_type": lead.get("business_type"),
                "monthly_gmv_inr": lead.get("monthly_gmv_inr"),
                "current_provider": lead.get("current_provider"),
                "recommended_products": lead.get("recommended_products"),
                "missing_fields": lead.get("missing_fields"),
                "prior_summary": lead.get("summary"),
                "contradiction_alert": contradiction_detail,
                "discount_policy_alert": (
                    "Customer requested a discount. Remember: NEVER approve <2% MDR. Escalate only if GMV >= ₹25L/month."
                    if is_discount_req
                    else None
                ),
            },
            "retrieved_knowledge_base": kb_hits,
        }

        convo_msgs = [{"role": m["role"], "content": m["content"]} for m in history[-6:]]
        convo_msgs.append(
            {
                "role": "user",
                "content": f"CONTEXT:\n{json.dumps(context_block, ensure_ascii=False)}\n\nLATEST CUSTOMER MESSAGE:\n{user_msg}",
            }
        )

        llm_res = llm_router.generate(
            SYSTEM_PROMPT,
            convo_msgs,
            json_mode=True,
            simulate_primary_failure=req.simulate_primary_failure,
        )
        model_used = llm_res.model_used
        fallback_triggered = llm_res.fallback_triggered
        total_latency_ms += llm_res.latency_ms
        total_prompt_tokens += llm_res.prompt_tokens
        total_completion_tokens += llm_res.completion_tokens
        total_cost += llm_res.estimated_cost_usd

        if llm_res.parsed_json:
            data = llm_res.parsed_json
            tool_calls = data.get("tool_calls") or []
            if tool_calls:
                executed_actions = _execute_tool_calls(lead_id, tool_calls)
                # Second pass with verified tool results for accurate grounded answer
                followup_msgs = convo_msgs + [
                    {
                        "role": "assistant",
                        "content": json.dumps({"tool_calls": tool_calls}),
                    },
                    {
                        "role": "user",
                        "content": f"VERIFIED TOOL RESULTS:\n{json.dumps([a.model_dump() for a in executed_actions], ensure_ascii=False)}\n\nNow return the final JSON with final_reply grounded strictly in these tool results.",
                    },
                ]
                llm_res2 = llm_router.generate(
                    SYSTEM_PROMPT,
                    followup_msgs,
                    json_mode=True,
                    simulate_primary_failure=req.simulate_primary_failure,
                )
                total_latency_ms += llm_res2.latency_ms
                total_prompt_tokens += llm_res2.prompt_tokens
                total_completion_tokens += llm_res2.completion_tokens
                total_cost += llm_res2.estimated_cost_usd
                if llm_res2.fallback_triggered:
                    fallback_triggered = True
                    model_used = llm_res2.model_used
                if llm_res2.parsed_json:
                    data = llm_res2.parsed_json

            reply = str(data.get("final_reply") or data.get("draft_reply") or "").strip()
            intent = str(data.get("intent") or "discovery")
            sentiment = str(data.get("sentiment") or "neutral")
            obj_type = str(data.get("objection_type") or "none")
            disposition = str(data.get("disposition") or "Discovery In Progress")
            summary_update = str(data.get("summary_update") or lead.get("summary") or "")

            # Safety check: if LLM forgot to refuse unauthorized discount when GMV < 25L
            gmv_val = float(lead.get("monthly_gmv_inr") or 0)
            if is_discount_req and gmv_val < 2_500_000 and re.search(r"\b(approved|granted|we can offer 1\.|we can give you 0\.)", reply.lower()):
                reply = (
                    "I cannot approve or offer a custom discount below our Standard Plan 2% domestic MDR for volumes under ₹25 Lakhs/month. "
                    "Our Standard Plan has ₹0 setup and ₹0 annual maintenance fees, and we focus on driving net ROI via higher payment success rates and Magic Checkout RTO savings."
                )
        else:
            (
                reply,
                intent,
                sentiment,
                obj_type,
                disposition,
                executed_actions,
                summary_update,
            ) = _local_resilient_response(
                lead,
                is_returning,
                user_msg,
                extracted_gmv,
                extracted_btype,
                extracted_provider,
                kb_hits,
                contradiction_detail,
                is_discount_req,
                False,
            )

    # Re-fetch lead after tool executions and score conversion probability
    lead = get_lead_by_id(lead_id) or lead
    has_action = any(
        a.tool_name in {"generate_onboarding_link", "book_callback_or_demo", "escalate_to_human"}
        for a in executed_actions
    )
    pred = get_conversion_model().predict(lead, latest_sentiment=sentiment, has_action=has_action)

    # Preserve terminal dispositions set by tools
    final_disposition = lead.get("disposition") if lead.get("status") in {"converted", "escalated", "opted_out"} else disposition

    next_fu = None
    if lead.get("status") == "active" and not lead.get("opted_out"):
        offset = 4 if pred.lead_temperature == "hot" else (24 if pred.lead_temperature == "warm" else 72)
        next_fu = utc_now_iso(offset)

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE leads SET
                lead_temperature = ?,
                conversion_probability = ?,
                disposition = ?,
                next_followup_at = COALESCE(?, next_followup_at),
                last_interaction_at = ?,
                summary = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                pred.lead_temperature,
                pred.conversion_probability,
                final_disposition,
                next_fu,
                utc_now_iso(),
                summary_update or lead.get("summary"),
                utc_now_iso(),
                lead_id,
            ),
        )

        cur = conn.execute(
            """
            INSERT INTO messages (
                lead_id, role, channel, content, intent, sentiment, objection_type,
                model_used, fallback_triggered, latency_ms, prompt_tokens,
                completion_tokens, estimated_cost_usd, tool_calls, contradiction_detected, created_at
            ) VALUES (?, 'assistant', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                lead_id,
                req.channel,
                reply,
                intent,
                sentiment,
                obj_type,
                model_used,
                int(fallback_triggered),
                round(total_latency_ms, 1),
                total_prompt_tokens,
                total_completion_tokens,
                round(total_cost, 6),
                json.dumps([a.model_dump() for a in executed_actions]),
                int(contradiction_detected),
                utc_now_iso(),
            ),
        )
        interaction_id = int(cur.lastrowid)

    lead = get_lead_by_id(lead_id) or lead
    return ChatResponse(
        lead_id=lead_id,
        interaction_id=interaction_id,
        reply=reply,
        intent=intent,
        sentiment=sentiment,
        lead_temperature=pred.lead_temperature,
        conversion_probability=pred.conversion_probability,
        disposition=final_disposition or "Active",
        recommended_products=lead.get("recommended_products") or [],
        tool_actions=executed_actions,
        model_used=model_used,
        fallback_triggered=fallback_triggered,
        latency_ms=round(total_latency_ms, 1),
        estimated_cost_usd=round(total_cost, 6),
        opted_out=bool(lead.get("opted_out")),
        escalated_to_human=bool(lead.get("escalated_to_human")),
        contradiction_detected=contradiction_detected,
    )
