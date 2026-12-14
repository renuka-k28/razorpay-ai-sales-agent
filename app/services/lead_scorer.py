"""Lead qualification and conversion probability predictor using scikit-learn."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
from sklearn.linear_model import LogisticRegression


@dataclass
class QualificationPrediction:
    conversion_probability: float
    lead_temperature: str
    qualification_tier: str
    top_drivers: list[str]


class LeadConversionModel:
    """Calibrated logistic regression model trained on synthetic Razorpay funnel outcomes.

    Features:
      0: log1p(monthly_gmv_inr / 100_000)   (volume scale)
      1: product_fit_clarity (0..1)         (business type & product mapped)
      2: engagement_depth (0..1)            (turns / info completeness)
      3: sentiment_score (-1..1)
      4: unresolved_price_objection (0 or 1)
      5: action_taken (0 or 1)              (callback / onboarding link)
      6: opted_out (0 or 1)
    """

    def __init__(self) -> None:
        rng = np.random.default_rng(42)
        n = 400
        gmv = rng.uniform(0.2, 4.5, n)
        fit = rng.uniform(0.0, 1.0, n)
        depth = rng.uniform(0.1, 1.0, n)
        sent = rng.uniform(-0.8, 1.0, n)
        price_obj = rng.integers(0, 2, n)
        action = rng.integers(0, 2, n)
        opted_out = rng.binomial(1, 0.08, n)

        X = np.column_stack([gmv, fit, depth, sent, price_obj, action, opted_out])
        logits = (
            -1.4
            + 0.45 * gmv
            + 1.35 * fit
            + 0.90 * depth
            + 0.85 * sent
            - 0.75 * price_obj
            + 1.65 * action
            - 5.0 * opted_out
        )
        probs = 1.0 / (1.0 + np.exp(-logits))
        y = (probs > rng.uniform(0.15, 0.85, n)).astype(int)

        self.model = LogisticRegression(random_state=42)
        self.model.fit(X, y)

    def predict(
        self,
        lead: dict[str, Any],
        latest_sentiment: str = "neutral",
        has_action: bool = False,
    ) -> QualificationPrediction:
        if lead.get("opted_out"):
            return QualificationPrediction(
                conversion_probability=0.02,
                lead_temperature="cold",
                qualification_tier="Opted Out",
                top_drivers=["Lead opted out of communication"],
            )

        gmv_inr = float(lead.get("monthly_gmv_inr") or 100000.0)
        gmv_feat = float(np.log1p(max(gmv_inr, 0.0) / 100_000.0))

        has_btype = bool(lead.get("business_type"))
        has_prods = len(lead.get("recommended_products") or []) > 0
        fit_feat = 0.5 * float(has_btype) + 0.5 * float(has_prods)

        missing_count = len(lead.get("missing_fields") or [])
        depth_feat = max(0.2, 1.0 - 0.2 * missing_count)

        sent_map = {"positive": 0.9, "curious": 0.4, "neutral": 0.0, "hesitant": -0.3, "negative": -0.8}
        sent_feat = sent_map.get(latest_sentiment, 0.0)

        objs = " ".join(lead.get("objections") or []).lower()
        price_obj = 1.0 if ("discount" in objs or "mdr" in objs or "expensive" in objs or "2%" in objs) else 0.0

        action_feat = 1.0 if (has_action or lead.get("onboarding_link") or lead.get("callback_slot")) else 0.0

        X_pred = np.array([[gmv_feat, fit_feat, depth_feat, sent_feat, price_obj, action_feat, 0.0]])
        prob = float(self.model.predict_proba(X_pred)[0][1])
        prob = round(min(max(prob, 0.03), 0.97), 3)

        if prob >= 0.68:
            temp = "hot"
        elif prob >= 0.38:
            temp = "warm"
        else:
            temp = "cold"

        if gmv_inr >= 2_500_000:
            tier = "Enterprise"
        elif gmv_inr >= 500_000:
            tier = "Growth SMB"
        else:
            tier = "Startup / Self-Serve"

        drivers: list[str] = []
        if gmv_inr >= 2_500_000:
            drivers.append(f"High GMV (₹{gmv_inr/100000:.1f}L/mo) - Enterprise eligible")
        elif gmv_inr >= 500_000:
            drivers.append(f"Strong SMB GMV (₹{gmv_inr/100000:.1f}L/mo)")
        if has_prods:
            drivers.append("Clear product-market fit identified")
        if price_obj:
            drivers.append("Active pricing/competitor objection")
        if action_feat:
            drivers.append("High-intent conversion step taken")
        if not drivers:
            drivers.append("Early discovery stage")

        return QualificationPrediction(
            conversion_probability=prob,
            lead_temperature=temp,
            qualification_tier=tier,
            top_drivers=drivers[:3],
        )


@lru_cache(maxsize=1)
def get_conversion_model() -> LeadConversionModel:
    return LeadConversionModel()
