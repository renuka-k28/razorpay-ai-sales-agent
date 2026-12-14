# 02. System Architecture

## High-Level Architecture

```mermaid
flowchart TD
    User["Customer (Web / Email / WhatsApp)"] --> API["FastAPI Backend (app/main.py)"]
    API --> Agent["Sales Agent Orchestrator (app/agent/sales_agent.py)"]

    Agent --> Guard["Deterministic Guardrails (Opt-Out, Discount Policy, Contradiction Check)"]
    Agent --> RAG["Hybrid Knowledge Retriever (TF-IDF + Keyword Boost)"]
    RAG --> KB["Razorpay Knowledge Base (data/knowledge_base.json)"]

    Agent --> Router["Multi-Model LLM Router (app/llm/router.py)"]
    Router -->|"Primary"| Gemini["Google Gemini 2.5 Flash"]
    Router -->|"Failover / Fast"| Groq["Groq Llama 3.3 70B / 8B"]
    Router -->|"Tertiary"| OpenRouter["OpenRouter Free Tier"]
    Router -->|"Outage Fallback"| Local["Local Grounded Sales Engine"]

    Agent --> Tools["Executable Tool Registry (app/agent/tools.py)"]
    Tools --> Scorer["scikit-learn Conversion Predictor (app/services/lead_scorer.py)"]
    Tools --> DB[("SQLite CRM & Telemetry DB")]

    DB --> Followup["Autonomous Follow-Up Engine"]
    DB --> BI["Automated BI & Daily Report Generator"]
    DB --> Evals["Automated Eval Suite & Feedback Queue"]
```

## Turn Execution Sequence

```mermaid
sequenceDiagram
    participant C as Customer
    participant A as Sales Agent
    participant G as Guardrails & Profile
    participant R as Hybrid RAG
    participant L as LLM Router (Gemini -> Groq -> Local)
    participant T as Tool Registry & SQLite

    C->>A: Message (new or returning lead)
    A->>G: Check Opt-Out, Discount Policy, GMV/Provider Contradictions
    alt Opt-Out Detected
        G->>T: record_opt_out() + cancel pending follow-ups
        T-->>C: Immediate DNC confirmation
    else Active Conversation
        A->>R: Retrieve top-3 grounded Razorpay KB docs
        A->>L: Pass profile + history + KB docs (Pass 1)
        L-->>A: Structured JSON (intent, sentiment, tool_calls)
        A->>T: Execute tools (calculate_pricing, onboarding_link, escalate)
        A->>L: Pass verified tool outputs (Pass 2)
        L-->>A: Grounded final reply + CRM summary
        A->>T: Run scikit-learn conversion prediction + save telemetry
        T-->>C: Final response + live CRM state
    end
```

## Key Architectural Decisions
1. **Hybrid Deterministic + LLM Guardrails:** Opt-out detection, contradiction alerts, and unauthorized discount blocks run both deterministically and in prompt instructions so compliance never depends solely on probabilistic LLM obedience.
2. **2-Pass Grounded Tool Loop:** Separating tool invocation from final answer synthesis guarantees quoted MDR figures, RTO savings estimates, and onboarding URLs come directly from verified Python functions (`app/agent/tools.py`).
3. **Zero-Dependency Deployment Footprint:** FastAPI + SQLite + `httpx` + `scikit-learn` runs identically locally and inside a single free Docker container without external DB or vector-DB hosting costs.
