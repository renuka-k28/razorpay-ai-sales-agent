# Razorpay AI Sales Agent — Automated Daily Management Report (2026-12-14)

## 1. Executive Funnel Snapshot
- **Total Leads Ingested:** 12 | **Qualified:** 9 | **Converted:** 1 (**8.3%**)
- **Escalated to Enterprise Sales:** 2 | **Active Nurture:** 7 | **Opted Out:** 2 | **Lost:** 0

## 2. Product Demand & Top Objections
- **Product Demand:** {"Payment Gateway": 9, "Subscriptions": 4, "Magic Checkout": 3, "Razorpay Route": 2, "RazorpayX": 2, "International Payments": 2, "Payment Links & Pages": 1, "Razorpay POS": 1}
- **Top Objections:** {"Requested discount below 2%": 2, "Comparing with Cashfree": 1, "Comparing with Stripe": 1, "Comparing with PayU": 1, "2% MDR higher than Cashfree 1.9%": 1, "International card fee 3%": 1}
- **Lost / Non-Conversion Reasons:** {"Customer requested no further communication.": 1, "Only wants 0.5% card MDR": 1, "Opted out of follow-ups": 1}

## 3. AI Performance & Unit Economics
- **Assistant Turns:** 10 | **Autonomous Follow-ups Sent:** 1
- **Latency:** Avg `1050.0 ms` | P95 `1113.0 ms` | **Fallback Rate:** `70.0%`
- **Cost:** Total `$0.00045` | Per Interaction `$4.5e-05` | Per Conversion `$0.00045`

## 4. Actionable Management Insights
- Top recurring objection (2 leads): 'Requested discount below 2%'. Lead pitches with net-ROI (conversion lift + Magic Checkout RTO reduction) before discussing base MDR.
- Highest product demand: Payment Gateway (9 leads). Prioritize pre-built ROI templates for this product.
- 2 Enterprise/high-value lead(s) escalated — ensure Enterprise AE SLA is <4 hours to protect pipeline velocity.
- Primary AI fallback rate is 70.0% — review primary LLM quota/latency and verify Groq failover health.