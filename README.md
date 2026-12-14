# Razorpay End-to-End AI Sales Agent (FDE Assignment)

An autonomous, multi-model AI Sales Engineer for **Razorpay** built end-to-end across lead ingestion, consultative discovery, grounded RAG + tool execution, conversion driving, autonomous follow-ups, automated BI & daily management reporting, and AI evaluation.

## Key Capabilities

- **End-to-End Consultative Sales Agent:** Multi-turn, multi-session memory for returning merchants, dynamic tool execution (`search_knowledge_base`, `calculate_pricing_estimate`, `update_lead_profile`, `generate_onboarding_link`, `book_callback_or_demo`, `escalate_to_human`, `record_opt_out`), and strict guardrails (no unauthorized discounts below 2% MDR; immediate opt-out compliance).
- **Multi-Model Architecture with Failover:** Primary `gemini-2.5-flash` -> Secondary `llama-3.3-70b-versatile` (Groq) -> OpenRouter `:free` -> Local Grounded Resilient Engine, plus `scikit-learn` Logistic Regression lead conversion prediction and hybrid TF-IDF RAG.
- **Autonomous Follow-up Engine:** Evaluates lead temperature, cadence, consent/opt-outs, max attempts (3), and high-GMV (≥₹25L/mo) escalation triggers.
- **Automated BI & Daily Management Reports:** Live executive KPIs, funnel metrics, product demand, top objections, lost-sale analysis, AI latency/cost unit economics, and auto-generated daily management reports (`reports/latest_daily_report.md`).
- **Automated Evals & Benchmarking:** 7-scenario automated regression suite measuring accuracy, hallucination rate (0%), guardrail adherence, and failure recovery.

## Quick Start (Local)

```bash
pip install -r requirements.txt
cp .env.example .env   # Add free GEMINI_API_KEY and/or GROQ_API_KEY (optional; resilient local fallback works out-of-the-box)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser.

## Free Deployment (No Credit Card Required)

### Option A: Render (Free Web Service)
1. Push this repo to GitHub.
2. On [render.com](https://render.com), click **New + -> Blueprint** (or **Web Service**), connect the repo (`render.yaml` is included).
3. Add free environment variables `GEMINI_API_KEY` (from Google AI Studio) and `GROQ_API_KEY` (from Groq Console) if desired, and deploy.

### Option B: Hugging Face Spaces (Free Docker Space)
1. Create a new **Docker Space** (Blank) on [huggingface.co/spaces](https://huggingface.co/spaces).
2. Push this repo (the `Dockerfile` exposes port `7860` automatically).
3. Add `GEMINI_API_KEY` / `GROQ_API_KEY` under **Settings -> Variables and secrets**.

## Documentation Index
- [01 — Business Understanding](docs/01_business_understanding.md)
- [02 — System Architecture](docs/02_system_architecture.md)
- [03 — Model Selection & Benchmarks](docs/03_model_selection_and_benchmarks.md)
- [04 — Evaluation & Reliability](docs/04_evaluation_and_reliability.md)
- [05 — Unit Economics & Known Limitations](docs/05_unit_economics_and_limitations.md)
- [06 — Live Demo & Evaluator Modification Guide](docs/06_live_demo_guide.md)
