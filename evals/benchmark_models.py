"""Model benchmarking across RAG retrieval, lead scoring, and configured LLM providers."""

from __future__ import annotations

import time
from typing import Any

from app.config import settings
from app.llm.router import llm_router
from app.rag.retriever import get_retriever
from app.services.lead_scorer import get_conversion_model


def run_benchmarks() -> dict[str, Any]:
    """Benchmark local RAG/ML components and any configured live LLM endpoints."""
    retriever = get_retriever()
    scorer = get_conversion_model()

    # Benchmark Hybrid TF-IDF Retriever
    t0 = time.perf_counter()
    queries = [
        "Razorpay vs Cashfree 2% fee",
        "D2C COD RTO Magic Checkout",
        "UPI AutoPay recurring SaaS",
        "Marketplace split payouts",
    ]
    for q in queries:
        retriever.search(q, top_k=3)
    rag_ms = round(((time.perf_counter() - t0) / len(queries)) * 1000.0, 2)

    # Benchmark Lead Conversion Model
    t1 = time.perf_counter()
    sample_lead = {
        "monthly_gmv_inr": 1500000,
        "business_type": "D2C E-commerce",
        "recommended_products": ["Payment Gateway", "Magic Checkout"],
        "missing_fields": [],
        "objections": ["2% MDR"],
    }
    for _ in range(50):
        scorer.predict(sample_lead, latest_sentiment="positive", has_action=True)
    scorer_ms = round(((time.perf_counter() - t1) / 50.0) * 1000.0, 3)

    # Live probe if keys are present
    live_probe = llm_router.generate(
        "Respond with JSON {\"ok\": true, \"rate\": \"2%\"}.",
        [{"role": "user", "content": "What is Razorpay Standard domestic MDR?"}],
        json_mode=True,
    )

    models_matrix = [
        {
            "role": "Primary Conversational & Tool Reasoning",
            "selected": f"Google {settings.gemini_model}",
            "alternatives": "GPT-4o-mini, Claude 3.5 Haiku, Llama 3.3 70B",
            "status": "Live Key Configured" if settings.gemini_api_key else "Ready (Add Free Key)",
            "trade_offs": "Best free-tier reasoning + native JSON/tool reliability; ~700-1200ms latency.",
            "cost_per_1m_tokens": "$0.15 in / $0.60 out (Free tier available)",
        },
        {
            "role": "Fast Classifier & Failover Reasoning",
            "selected": f"Groq {settings.groq_model} / {settings.groq_fast_model}",
            "alternatives": "OpenRouter Llama 3.3 Free, Local Ollama",
            "status": "Live Key Configured" if settings.groq_api_key else "Ready (Add Free Key)",
            "trade_offs": "Ultra-low latency (~200-450ms) for instant failover & intent classification; free tier rate-limited.",
            "cost_per_1m_tokens": "$0.05-$0.59 (Free tier available)",
        },
        {
            "role": "Embedding & Knowledge Retrieval (RAG)",
            "selected": "Hybrid TF-IDF + N-gram Keyword Scorer",
            "alternatives": "Gemini text-embedding-004, sentence-transformers all-MiniLM-L6-v2",
            "status": f"Active ({rag_ms} ms/query)",
            "trade_offs": "Zero external API latency/failure risk & deterministic exact pricing match; less semantic paraphrase coverage than dense vectors.",
            "cost_per_1m_tokens": "$0.00 (Local)",
        },
        {
            "role": "Lead Qualification & Conversion Prediction",
            "selected": "scikit-learn Logistic Regression (Calibrated)",
            "alternatives": "XGBoost, LLM-only heuristic score",
            "status": f"Active ({scorer_ms} ms/lead)",
            "trade_offs": "Interpretable, deterministic, <1ms scoring vs opaque LLM numbers; trained on synthetic funnel priors until historical CRM data accrues.",
            "cost_per_1m_tokens": "$0.00 (Local)",
        },
        {
            "role": "Resilient Outage Fallback Engine",
            "selected": "Local Grounded Rule + KB + Calculator Engine",
            "alternatives": "Hard HTTP 503 failure",
            "status": "Active (Always On)",
            "trade_offs": "Guarantees 100% uptime & zero pricing hallucination during total external API outage; less fluid phrasing than frontier LLMs.",
            "cost_per_1m_tokens": "$0.00 (Local)",
        },
    ]

    return {
        "rag_avg_latency_ms": rag_ms,
        "lead_scorer_avg_latency_ms": scorer_ms,
        "live_llm_probe": {
            "model_used": live_probe.model_used,
            "latency_ms": live_probe.latency_ms,
            "fallback_triggered": live_probe.fallback_triggered,
            "estimated_cost_usd": live_probe.estimated_cost_usd,
        },
        "models_matrix": models_matrix,
    }
