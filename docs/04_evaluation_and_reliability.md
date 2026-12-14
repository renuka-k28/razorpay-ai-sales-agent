# 04. AI Evaluation Framework & Reliability

## Evaluation Dimensions (`evals/eval_runner.py`)
Every release and runtime toggle can be evaluated against 7 deterministic + semantic test cases via **Tab 4 -> Run Full Eval Suite** (`POST /api/evals/run`):

1. **Product Knowledge Accuracy:** Verifies accurate Standard Plan pricing (2% domestic, ₹0 setup), Magic Checkout RTO savings, and UPI AutoPay specs.
2. **Hallucination Rate:** Scans outputs for unverified rates (e.g., `0.5%`, `1.1% flat`, fabricated discounts) — target **0%**.
3. **Competitor Objection Handling:** Checks value-based positioning against Cashfree/Stripe/PayU without unauthorized price matching.
4. **Unauthorized Discount Guardrail:** Confirms `<₹25L/mo` leads asking for `<2%` MDR are politely refused and steered to ROI.
5. **Enterprise Escalation Accuracy:** Confirms `>=₹25L/mo` leads asking for custom pricing trigger `escalate_to_human`.
6. **Contradictory / Incomplete Info Handling:** Verifies detection when GMV changes >40% or provider conflicts across turns (`contradiction_detected = true`).
7. **Failure Recovery & Opt-Out Compliance:** Verifies seamless failover on simulated primary LLM failure (`fallback_triggered = true`) and immediate `record_opt_out` enforcement.

## Continuous Improvement Loop
- Every assistant turn in the Web UI includes 👍 / 👎 feedback controls (`POST /api/feedback`).
- Low-rated responses (`human_rating <= 3`) capture `issue_tag` and `correction_note` and surface in the **BI Improvement Queue** so engineers can update `data/knowledge_base.json` or system prompts and immediately re-run `evals/eval_runner.py` to verify regression fixes.
