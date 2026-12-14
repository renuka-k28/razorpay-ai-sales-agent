# 01. Business Understanding — Razorpay

## 1. Company & Product Offerings
**Razorpay** is India's full-stack financial infrastructure platform for businesses—spanning online payment acceptance, checkout conversion optimization, recurring billing, marketplace splits, business banking, and offline POS.

| Product | Core Value Proposition | Pricing / Commercial Policy | Ideal Segment |
| :--- | :--- | :--- | :--- |
| **Payment Gateway** | 100+ payment modes, smart dynamic routing, 99.9%+ uptime | ₹0 setup/maintenance; **2%** domestic MDR, **3%** Intl/Amex/Corporate | All online merchants |
| **Magic Checkout** | 1-click checkout for 70M+ shoppers + ML RTO Intelligence | Add-on SaaS / bundled fee | D2C E-commerce (Shopify/Woo) |
| **Subscriptions** | UPI AutoPay, eMandate, token standing instructions, smart dunning | Standard MDR + mandate rails | SaaS, EdTech, Memberships |
| **Payment Links & Pages** | No-code links/storefronts via WhatsApp/SMS/Email | Standard 2% MDR | Freelancers, Coaching, Clinics |
| **Razorpay Route** | Automated multi-vendor split settlements & commission deduction | API add-on | Marketplaces, Aggregators |
| **International Payments** | 100+ currencies, Apple Pay/PayPal, automated FIRA compliance | ~3% FX/international fee | Exporters, Global SaaS |
| **RazorpayX & POS** | 24x7 vendor payouts, payroll, Smart POS terminals | Usage / terminal plan | Mid-market, Retail |

## 2. Target Customer Segments
1. **Self-Serve Startups & Freelancers (<₹5L/mo GMV):** Need fast digital KYC, no-code Payment Links, zero fixed fees.
2. **Growth D2C Brands (₹5L–₹25L/mo GMV):** Sensitive to checkout drop-offs and COD Return-to-Origin (RTO) losses; high fit for **Magic Checkout**.
3. **SaaS & EdTech (₹3L–₹50L/mo GMV):** Need **Subscriptions (UPI AutoPay)** and **International Payments** (FIRA).
4. **Marketplaces & Enterprises (>₹25L/mo GMV):** Require **Route** split settlements, custom MDR underwriting, and Solutions Engineer consultation.

## 3. Existing Sales Journey & Funnel
`Lead Ingestion (Web/WhatsApp/Email)` -> `Discovery (Business Type, GMV, Stack)` -> `Qualification (Fit & Volume Tier)` -> `Product & ROI Pitch` -> `Objection Handling` -> `Conversion Action`

## 4. Common Customer Pain Points & Objections
- **"Cashfree/PayU offered 1.9% — why pay 2%?"** -> Counter with net ROI: smart dynamic routing lifts success rate by 1–2%, and Magic Checkout cuts COD RTO losses by 20–30%, outweighing a 0.05–0.1% MDR gap.
- **"Give me a 1.1% discount right now."** -> Strict policy guardrail: AI cannot approve <2% MDR; volumes ≥₹25L/month escalate to Enterprise Sales.
- **"Stripe has cleaner global UX."** -> Stripe India is invite-only and lacks native UPI AutoPay/domestic depth; Razorpay gives immediate Indian onboarding + 100+ currencies.
- **"How long does KYC take / I don't have a website."** -> Instant sandbox keys immediately; Payment Pages work without a website; digital KYC takes 24–72h.

## 5. Conversion Definition & Measurable AI Value
- **SMB / Self-Serve Conversion:** Tracked **Onboarding & Sandbox Activation Link** issued (`generate_onboarding_link`).
- **Mid-Market / Enterprise Conversion:** **Qualified Callback / Solutions Demo Booked** or **Escalated to Enterprise Sales** with full structured CRM context (`monthly_gmv_inr`, `pain_points`, `recommended_products`).
- **AI Business Value:** 24x7 instant lead qualification (<1.5s), zero unapproved discounting, automated multi-day follow-ups respecting opt-outs, and automated executive BI eliminating manual CRM tagging.
