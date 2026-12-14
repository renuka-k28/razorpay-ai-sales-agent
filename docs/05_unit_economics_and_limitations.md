# 05. Estimated Unit Economics & Known Limitations

## Estimated Unit Economics (Per 1,000 Leads)

Assumptions: Average **4 conversational turns** per lead + **1.5 autonomous follow-up messages** + **BI summarization share**, using `gemini-2.5-flash` (`$0.15 / 1M input`, `$0.60 / 1M output`) with Groq `llama-3.1-8b-instant` classification:

| Cost Component | Avg Usage / Lead | Estimated Cost / Lead | Cost / 1,000 Leads |
| :--- | :--- | :--- | :--- |
| Primary LLM Reasoning (`gemini-2.5-flash`) | ~2,800 input + ~750 output tokens | ~$0.00087 | **$0.87** |
| Fast Follow-up / Classifier (`llama-3.1-8b`) | ~600 input + ~150 output tokens | ~$0.00004 | **$0.04** |
| Local Hybrid RAG + `scikit-learn` Scoring | Local CPU | $0.00000 | **$0.00** |
| **Total AI Inference Cost** | **~4.15k tokens / lead** | **~$0.00091** | **~$0.91** |

- **Cost per Conversion** (assuming conservative **18% lead-to-onboarding conversion**): `$0.00091 / 0.18` ≈ **$0.005 (₹0.42)** per converted merchant.
- **Payback vs Human SDR:** Even a small SMB merchant processing ₹3L/month at 2% MDR generates ₹6,000/month gross MDR (~₹72,000/year), yielding >100,000x ROI on AI inference cost.
- **Free Tier Reality:** Google AI Studio & Groq free tiers handle demo/prototype traffic at **$0/month**, while production scale requires paid API tiers to avoid RPM rate-limit throttling.

## Known Limitations & Improvement Opportunities
1. **Simulated External Channels:** Email/WhatsApp/Calendar actions are persisted in SQLite (`actions` & `followups` tables) rather than wired to live Twilio/SMTP/Google Calendar webhooks to prevent unsolicited real-world outreach.
2. **Synthetic Conversion Model Priors:** The `scikit-learn` logistic regression scorer is trained on synthetic funnel priors; in production it should be re-trained weekly on actual Razorpay KYC-activation outcomes.
3. **Dense Vector Embeddings:** Current TF-IDF + keyword retriever is fast and zero-cost, but adding cached `gemini-embedding-004` / `pgvector` improves handling of non-exact synonyms and regional Hinglish queries.
4. **Voice Channel (STT/TTS):** Currently text-first across Web/Email/WhatsApp; adding Deepgram/Whisper STT + Cartesia/ElevenLabs TTS is straightforward via an `/api/voice` WebSocket endpoint.
5. **SQLite Concurrency:** Ideal for single-instance deployment; migrating `app/db/database.py` to Postgres is recommended for multi-worker horizontal scaling.
