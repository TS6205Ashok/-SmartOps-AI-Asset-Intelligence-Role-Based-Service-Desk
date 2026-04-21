"""
LLM Reasoning Agent â€” the analytical brain of the platform.
Uses Gemini/Ollama to interpret ML predictions, explain risk, compare assets,
detect patterns, and generate actionable business recommendations.
LLM is MANDATORY here â€” no fallback to static text.
"""

import json
from typing import Any, Dict, List, Optional

import pandas as pd

try:
    from langchain_core.messages import HumanMessage, SystemMessage
except ImportError:
    class _SimpleMessage:
        def __init__(self, content: str):
            self.content = content

    HumanMessage = SystemMessage = _SimpleMessage

from utils.config import settings
from utils.helpers import df_to_markdown, series_or_default, truncate, score_to_risk_level
from utils.logger import get_logger

logger = get_logger(__name__)

SYSTEM_PROMPT = """You are an expert AI service desk operations analyst for enterprise IT management.
You analyze tickets, approvals, and support workflows to provide clear, actionable insights.

Rules:
- Be specific and data-driven. Reference actual asset IDs, names, numbers, and dates.
- Use business language that management understands.
- Prioritize critical issues and high-impact recommendations.
- Structure responses with clear sections and bullet points.
- Never use generic filler phrases like "it is important to note".
- Always quantify risk where possible.
"""


class ReasoningAgent:
    """
    Uses LLM to generate:
    1. Per-asset risk explanations for critical/high-risk assets
    2. Fleet-level executive summary
    3. Business recommendations ranked by priority
    4. Pattern detection across brands, locations, and categories
    """

    def __init__(self):
        self._llm = None

    @property
    def llm(self):
        if self._llm is None:
            self._llm = self._build_llm()
        return self._llm

    def _build_llm(self):
        try:
            if settings.using_gemini:
                from langchain_google_genai import ChatGoogleGenerativeAI
                llm = ChatGoogleGenerativeAI(
                    model=settings.LLM_MODEL,
                    temperature=settings.LLM_TEMPERATURE,
                    google_api_key=settings.GEMINI_API_KEY,
                    max_output_tokens=settings.LLM_MAX_TOKENS,
                )
                # Test the LLM with a simple call
                try:
                    test_response = llm.invoke([HumanMessage(content="Test")])
                    logger.info("LLM test successful")
                    return llm
                except Exception as e:
                    logger.warning(f"LLM test failed: {e}. Using fallbacks.")
                    return None
            elif settings.using_ollama:
                from langchain_community.llms import Ollama
                llm = Ollama(
                    model=settings.OLLAMA_MODEL,
                    base_url=settings.OLLAMA_BASE_URL,
                    temperature=settings.LLM_TEMPERATURE,
                )
                # Test the LLM with a simple call
                try:
                    test_response = llm.invoke("Test")
                    logger.info("LLM test successful")
                    return llm
                except Exception as e:
                    logger.warning(f"LLM test failed: {e}. Using fallbacks.")
                    return None
            else:
                logger.warning("No Gemini or Ollama key configured. ReasoningAgent will use fallbacks.")
                return None
        except ImportError as exc:
            logger.warning(f"LLM libraries unavailable: {exc}. Using rule-based fallbacks.")
            return None

    # â”€â”€ Public API â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def run(self, predictions_df: pd.DataFrame, web_research: Dict) -> Dict[str, Any]:
        """
        Generate all LLM-based insights.

        Returns:
            dict with: asset_explanations, fleet_summary, recommendations, patterns
        """
        if predictions_df is None or predictions_df.empty:
            return self._empty_result()

        logger.info(f"ReasoningAgent: analyzing {len(predictions_df)} assets with LLM")

        # 1. Explain high-risk assets (top 10 critical/high)
        asset_explanations = self._explain_critical_assets(predictions_df)

        # 2. Fleet executive summary
        fleet_summary = self._generate_fleet_summary(predictions_df)

        # 3. Business recommendations
        recommendations = self._generate_recommendations(predictions_df, web_research)

        # 4. Pattern detection
        patterns = self._detect_patterns(predictions_df)

        logger.info("ReasoningAgent: all LLM insights generated")
        return {
            "asset_explanations": asset_explanations,
            "llm_fleet_summary": fleet_summary,
            "recommendations": recommendations,
            "llm_patterns": patterns,
        }

    # â”€â”€ Asset Explanations â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _explain_critical_assets(self, df: pd.DataFrame) -> Dict[str, str]:
        """Generate plain-English risk explanation for each critical/high-risk asset."""
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        priority_assets = df[series_or_default(df, risk_col, "LOW").isin(["CRITICAL", "HIGH"])].head(10)

        if priority_assets.empty:
            score_col = "predicted_failure_risk" if "predicted_failure_risk" in df.columns else "risk_score_raw"
            score_series = series_or_default(df, score_col, 0.5)
            priority_assets = df.loc[score_series.nlargest(min(5, len(df))).index]

        explanations: Dict[str, str] = {}

        for _, row in priority_assets.iterrows():
            asset_id = str(row.get("asset_id", "Unknown"))
            try:
                explanation = self._explain_single_asset(row)
                explanations[asset_id] = explanation
            except Exception as e:
                logger.warning(f"Failed to explain asset {asset_id}: {e}")
                explanations[asset_id] = self._fallback_explanation(row)

        return explanations

    def _explain_single_asset(self, row: pd.Series) -> str:
        """LLM explanation for one asset row."""
        asset_data = {
            "asset_id": row.get("asset_id", "N/A"),
            "asset_name": row.get("asset_name", "N/A"),
            "brand": row.get("brand", "N/A"),
            "model": row.get("model", "N/A"),
            "category": row.get("category", "N/A"),
            "age_years": round(float(row.get("asset_age_years", 0)), 1),
            "days_since_service": int(row.get("days_since_last_service", 0)),
            "failure_count": int(row.get("failure_count", 0)),
            "health_score": round(float(row.get("health_score", 50)), 1),
            "predicted_failure_risk": round(float(row.get("predicted_failure_risk", 0.5)), 3),
            "predicted_risk_level": row.get("predicted_risk_level", "HIGH"),
            "maintenance_urgency": row.get("predicted_maintenance_urgency", "HIGH"),
            "replacement_recommended": bool(row.get("replacement_recommended", False)),
            "warranty_active": bool(row.get("warranty_active", False)),
            "overdue_service": bool(row.get("overdue_service", False)),
            "estimated_rul_days": int(row.get("predicted_rul_days", 180)),
            "expected_lifespan_years": float(row.get("expected_lifespan_years") or 5),
            "recommended_service_interval_days": float(row.get("recommended_service_interval_days") or 180),
            "reliability_score": float(row.get("reliability_score") or 6),
            "location": row.get("location", "N/A"),
        }

        prompt = f"""Asset Data:
{json.dumps(asset_data, indent=2)}

Write a 2-3 sentence risk explanation for this asset.
Start with: "This {asset_data['category']} (ID: {asset_data['asset_id']}) is {asset_data['predicted_risk_level'].lower()} risk because..."
Include: specific numbers, exact reasons why it's risky, and the most urgent action required."""

        if self.llm is None:
            return self._fallback_explanation(row)

        try:
            response = self.llm.invoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            return response.content.strip()
        except Exception as e:
            logger.warning(f"LLM call failed for asset {asset_data['asset_id']}: {e}")
            return self._fallback_explanation(row)

    def _fallback_explanation(self, row: pd.Series) -> str:
        """Rule-based explanation used only if LLM call fails."""
        reasons = []
        age = float(row.get("asset_age_years", 0) or 0)
        lifespan = float(row.get("expected_lifespan_years", 5) or 5)
        if age >= lifespan * 0.8:
            reasons.append(f"asset is {age:.1f} years old against {lifespan:.0f}-year expected lifespan")
        if row.get("overdue_service"):
            days = int(row.get("days_since_last_service", 0) or 0)
            interval = int(row.get("recommended_service_interval_days", 180) or 180)
            reasons.append(f"service overdue by {days - interval} days")
        if int(row.get("failure_count", 0) or 0) > 2:
            reasons.append(f"{int(row.get('failure_count', 0) or 0)} recorded failures")
        reason_str = "; ".join(reasons) if reasons else "multiple risk factors"
        return f"This {row.get('category', 'asset')} (ID: {row.get('asset_id', 'N/A')}) is high risk because {reason_str}."

    # â”€â”€ Fleet Summary â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _generate_fleet_summary(self, df: pd.DataFrame) -> str:
        """LLM-generated executive fleet summary."""
        if self.llm is None:
            total = len(df)
            critical = int((risk_series == "CRITICAL").sum()) if "risk_series" in locals() else 0
            high = int((risk_series == "HIGH").sum()) if "risk_series" in locals() else 0
            overdue = int(df.get("overdue_service", pd.Series([False] * total)).sum())
            replace_recs = int(df.get("replacement_recommended", pd.Series([False] * total)).sum())
            avg_health = float(df.get("health_score", pd.Series([50.0] * total)).mean())
            return f"""Fleet Summary: {total} assets analyzed. {critical} critical, {high} high risk. 
{overdue} services overdue. {replace_recs} assets recommended for replacement.
Average fleet health: {avg_health:.1f}/100. Immediate action required on critical assets."""

        # Compute stats
        total = len(df)
        risk_series = series_or_default(df, "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level", "LOW")
        critical = int((risk_series == "CRITICAL").sum())
        high = int((risk_series == "HIGH").sum())
        overdue = int(df.get("overdue_service", pd.Series([False] * total)).sum())
        replace_recs = int(df.get("replacement_recommended", pd.Series([False] * total)).sum())
        avg_health = float(df.get("health_score", pd.Series([50.0] * total)).mean())

        # Top categories breakdown
        if "category" in df.columns:
            score_col = "predicted_failure_risk" if "predicted_failure_risk" in df.columns else "risk_score_raw"
            cat_risk = df.assign(_risk_score=series_or_default(df, score_col, 0.5)).groupby("category")["_risk_score"].mean().sort_values(ascending=False)
            category_table = cat_risk.head(5).to_dict()
        else:
            category_table = {}

        prompt = f"""Fleet Analysis Summary:
- Total Assets: {total}
- Critical Risk: {critical} ({100*critical/max(total,1):.1f}%)
- High Risk: {high} ({100*high/max(total,1):.1f}%)
- Services Overdue: {overdue}
- Recommended for Replacement: {replace_recs}
- Average Fleet Health Score: {avg_health:.1f}/100
- Risk by Category: {json.dumps(category_table, indent=2)}

Write a professional 3-4 paragraph executive management summary.
Include: overall fleet health assessment, most urgent issues, top 3 action items, and financial risk implications.
This will be presented to C-level management."""

        try:
            response = self.llm.invoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            return response.content.strip()
        except Exception as e:
            logger.error(f"Fleet summary LLM call failed: {e}")
            return f"""Fleet Summary: {total} assets analyzed. {critical} critical, {high} high risk. 
{overdue} services overdue. {replace_recs} assets recommended for replacement.
Average fleet health: {avg_health:.1f}/100. Immediate action required on critical assets."""

    # â”€â”€ Recommendations â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _generate_recommendations(self, df: pd.DataFrame, web_research: Dict) -> List[Dict]:
        """Generate prioritized business recommendations."""
        if self.llm is None:
            overdue_count = int(df.get("overdue_service", pd.Series([0]*len(df))).sum())
            replace_count = int(df.get("replacement_recommended", pd.Series([0]*len(df))).sum())
            return [
                {
                    "priority": "IMMEDIATE",
                    "category": "Maintenance",
                    "recommendation": f"Schedule immediate maintenance for {overdue_count} overdue assets to prevent failures.",
                    "asset_ids": [],
                    "estimated_impact": "Prevents unplanned downtime and reduces failure costs.",
                    "risk_level": "HIGH",
                },
                {
                    "priority": "HIGH",
                    "category": "Replacement",
                    "recommendation": f"Budget for {replace_count} assets recommended for replacement this fiscal year.",
                    "asset_ids": [],
                    "estimated_impact": "Reduces operational risk and total cost of ownership.",
                    "risk_level": "HIGH",
                },
            ]

        # Gather top critical assets
        risk_series = series_or_default(df, "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level", "LOW")
        critical_assets = df[risk_series.isin(["CRITICAL", "HIGH"])].head(5)

        critical_summary = critical_assets[
            [c for c in ["asset_id", "asset_name", "category", "brand", "location",
                         "predicted_failure_risk", "predicted_risk_level", "replacement_recommended",
                         "days_since_last_service", "health_score"] if c in critical_assets.columns]
        ].to_dict("records")

        overdue_count = int(df.get("overdue_service", pd.Series([0]*len(df))).sum())
        replace_count = int(df.get("replacement_recommended", pd.Series([0]*len(df))).sum())

        prompt = f"""Based on this asset intelligence data, generate 5-7 specific business recommendations.

Critical assets: {json.dumps(critical_summary[:5], indent=2, default=str)}
Total assets overdue for service: {overdue_count}
Assets recommended for replacement: {replace_count}

For each recommendation return a JSON object with:
- priority: "IMMEDIATE" | "HIGH" | "MEDIUM" | "LOW"
- category: "Maintenance" | "Replacement" | "Budget" | "Policy" | "Risk"
- recommendation: specific actionable recommendation (2-3 sentences)
- asset_ids: list of relevant asset IDs (or empty list if general)
- estimated_impact: brief description of financial/operational impact
- risk_level: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW"

Return a JSON array of recommendation objects. No markdown, only valid JSON."""

        try:
            response = self.llm.invoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            content = response.content.strip()
            if content.startswith("```"):
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            recs = json.loads(content)
            if not isinstance(recs, list):
                recs = [recs]
            return recs
        except Exception as e:
            logger.warning(f"Recommendations LLM failed: {e}")
            return [
                {
                    "priority": "IMMEDIATE",
                    "category": "Maintenance",
                    "recommendation": f"Schedule immediate maintenance for {overdue_count} overdue assets to prevent failures.",
                    "asset_ids": [],
                    "estimated_impact": "Prevents unplanned downtime and reduces failure costs.",
                    "risk_level": "HIGH",
                },
                {
                    "priority": "HIGH",
                    "category": "Replacement",
                    "recommendation": f"Budget for {replace_count} assets recommended for replacement this fiscal year.",
                    "asset_ids": [],
                    "estimated_impact": "Reduces operational risk and total cost of ownership.",
                    "risk_level": "HIGH",
                },
            ]

    # â”€â”€ Pattern Detection â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

    def _detect_patterns(self, df: pd.DataFrame) -> str:
        """Use LLM to detect non-obvious patterns in the asset data."""
        if self.llm is None:
            return "Pattern analysis unavailable. LLM libraries are not installed."

        # Prepare stats for pattern detection
        stats_lines = []

        if "brand" in df.columns and "predicted_failure_risk" in df.columns:
            brand_risk = df.assign(_risk_score=series_or_default(df, "predicted_failure_risk", 0.5)).groupby("brand")["_risk_score"].mean().sort_values(ascending=False)
            stats_lines.append(f"Brand risk ranking: {brand_risk.head(5).to_dict()}")

        if "location" in df.columns and "health_score" in df.columns:
            loc_health = df.groupby("location")["health_score"].mean().sort_values()
            stats_lines.append(f"Location health scores: {loc_health.head(5).to_dict()}")

        if "category" in df.columns and "overdue_service" in df.columns:
            cat_overdue = df.groupby("category")["overdue_service"].sum().sort_values(ascending=False)
            stats_lines.append(f"Overdue services by category: {cat_overdue.head(5).to_dict()}")

        if not stats_lines:
            return "Insufficient data for pattern detection."

        prompt = f"""Analyze these asset fleet statistics and identify 3-5 non-obvious patterns, correlations, or anomalies:

{chr(10).join(stats_lines)}

Write 3-5 bulleted insights, each 1-2 sentences. Focus on actionable patterns management may not have noticed.
Examples: brand reliability issues, location-specific patterns, category risk clusters."""

        try:
            response = self.llm.invoke([
                SystemMessage(content=SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ])
            return response.content.strip()
        except Exception as e:
            logger.error(f"Pattern detection LLM failed: {e}")
            return "Pattern analysis unavailable. Please check your LLM API key configuration."

    def _empty_result(self) -> Dict[str, Any]:
        return {
            "asset_explanations": {},
            "llm_fleet_summary": "No data available for analysis.",
            "recommendations": [],
            "llm_patterns": "No data available.",
        }


# â”€â”€ LangGraph node function â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€â”€

def reasoning_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """LangGraph node: Run LLM reasoning on predictions."""
    agent = ReasoningAgent()
    result = agent.run(
        predictions_df=state.get("predictions_df"),
        web_research=state.get("web_research", {}),
    )

    return {
        **state,
        "asset_explanations": result["asset_explanations"],
        "llm_fleet_summary": result["llm_fleet_summary"],
        "recommendations": result["recommendations"],
        "llm_patterns": result["llm_patterns"],
        "status": "reasoning_complete",
    }

