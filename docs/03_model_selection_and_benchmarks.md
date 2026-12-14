# 03. AI Model Selection & Benchmarking

## Model Selection & Trade-Off Matrix

| Pipeline Role | Chosen Model | Alternatives Considered | Why Selected & Trade-Offs |
| :--- | :--- | :--- | :--- |
| **Conversational Reasoning & Tool Planning** | **Google `gemini-2.5-flash`** | GPT-4o-mini, Claude 3.5 Haiku, Llama 3.3 70B | Best balance of reasoning quality, strict JSON reliability, and free-tier availability. Trade-off: ~700–1200ms latency vs ultra-fast Groq. |
| **Fast Classifier & Failover LLM** | **Groq `llama-3.3-70b-versatile` & `llama-3.1-8b-instant`** | Mistral Small, OpenRouter Qwen, Together AI | Sub-400ms inference makes it ideal for instant outage failover and short follow-up personalization. Trade-off: stricter free-tier RPM limits. |
| **Knowledge Retrieval (RAG)** | **Hybrid TF-IDF + N-gram Keyword Boost** | Gemini `text-embedding-004`, `all-MiniLM-L6-v2` | Sub-2ms local retrieval, zero API cost/failure risk, exact match on product names (`Magic Checkout`, `UPI AutoPay`, `2%`). Trade-off: relies on keyword overlap vs deep semantic paraphrase. |
| **Lead Qualification & Conversion Prediction** | **`scikit-learn` Logistic Regression** | XGBoost, Pure LLM Heuristic Score | Interpretable feature weights, <1ms deterministic scoring, outputs calibrated probability `[0.03–0.97]`. Trade-off: trained on synthetic funnel priors until historical CRM labels accumulate. |
| **Outage Fallback Engine** | **Local Grounded Rule + KB + Calculator** | Hard HTTP 503 error | Guarantees 100% availability and zero pricing hallucination when external APIs fail or keys are absent. Trade-off: less conversational variety than frontier LLMs. |

## Reproducible Benchmarks
Live benchmarks can be executed anytime from **Tab 4 (AI Evals & Benchmarks)** or `GET /api/benchmarks`.
- **Hybrid RAG Retrieval Latency:** `< 2 ms / query` (local CPU)
- **Lead Conversion Predictor Latency:** `< 0.5 ms / lead` (local CPU)
- **Failover Recovery Time:** Immediate catch & re-route (`< 50 ms` overhead on simulated primary outage)
