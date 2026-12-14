# 06. Live Demo & Evaluator Modification Guide

## A. How to Demo All 7 Mandatory Scenarios Live (2–3 Minutes)
Open the web app (`http://localhost:8000` or your deployed URL), go to **Tab 1: Live Sales Agent**, and click the 7 scenario buttons on the left (or type your own live variations!):

1. **Interested but Undecided:** Click `1. Interested but Undecided` -> agent qualifies business type/GMV, recommends Magic Checkout, and shares ROI without forcing a premature close.
2. **Competitor Comparison:** Click `2. Competitor (Cashfree / Stripe)` -> retrieves grounded comparison facts (dynamic routing success rate + Magic Checkout RTO savings vs 0.1% MDR gap).
3. **Unauthorized Discount (<25L GMV):** Click `3. Unauthorized Discount` -> refuses 1.1% MDR discount politely, cites Standard 2% plan policy, does NOT escalate.
4. **Returning Customer:** Click `4. Returning Customer (Ananya)` -> loads Kora Organics' prior ₹18L/mo Cashfree/COD RTO context and issues tracked onboarding link.
5. **Incomplete / Contradictory Info:** Click `5. Incomplete / Contradictory Info` -> catches ₹4L vs ₹35L GMV & Stripe vs PayU mismatch (`contradiction_detected = true`) and asks for clarification.
6. **External API / AI Model Failure:** Click `6. Primary AI / API Failure Recovery` (or toggle **Simulate Primary AI Failure** in the top bar) -> primary fails, automatically falls back to Groq/Local Grounded Engine (`fallback_triggered = true`).
7. **Opt-Out Compliance:** Click `7. Opt-Out / No Further Contact` -> marks `opted_out = true`, cancels follow-ups; verify in **Tab 2 -> Dry Run / Execute Follow-up Cycle** that opted-out leads are skipped.

Then showcase **Tab 3 (BI & Daily Reports)** -> click **Generate Daily Management Report**, and **Tab 4 (AI Evals & Benchmarks)** -> click **Run Full Eval Suite**.

---

## B. How to Handle Live Evaluator Requests During the Interview

- **"Change Razorpay's Standard MDR from 2% to 2.25% or add a new product":**
  1. Update `pg-standard` in `data/knowledge_base.json`.
  2. Update `0.02` in `tool_calculate_pricing_estimate` inside `app/agent/tools.py`.
  3. Restart server (or reload) and re-run `pytest` + `/api/evals/run`.

- **"Change the Enterprise Escalation threshold from ₹25L to ₹50L":**
  1. Update `2_500_000` to `5_000_000` in `app/agent/tools.py` (`tool_calculate_pricing_estimate`), `app/agent/sales_agent.py`, `app/services/followup_engine.py`, and `app/services/lead_scorer.py`.

- **"Add a new tool (e.g., check KYC status or send WhatsApp brochure)":**
  1. Define `tool_<name>(...)` in `app/agent/tools.py` and register it in `TOOL_REGISTRY`.
  2. Add its signature line under `AVAILABLE TOOLS` in `SYSTEM_PROMPT` inside `app/agent/sales_agent.py`.
