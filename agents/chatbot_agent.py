"""
Chatbot Agent — LangGraph-aware conversational AI for service desk workflows.
Uses LangChain ConversationBufferMemory + FAISS retriever for context-aware Q&A.
Handles natural language queries about tickets, approvals, and maintenance requests.
"""

import json
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from utils.config import settings
from utils.helpers import df_to_markdown, series_or_default, truncate
from utils.logger import get_logger

logger = get_logger(__name__)

CHATBOT_SYSTEM_PROMPT = """You are ServiceDesk AI — an expert AI assistant for internal service desk and maintenance management.
You have access to the organization's complete ticket database, issue tracking, approvals, and workflow data.

Your capabilities:
- Answer questions about specific tickets, status, priority levels
- Analyze ticket trends and patterns
- Identify urgent or overdue tickets
- Recommend maintenance or resolution actions
- Summarize ticket health by department, location, or category
- Identify trends and patterns in the ticket data

Rules:
- Always be specific and data-driven. Use actual numbers, IDs, and dates.
- If data doesn't contain the answer, say so clearly.
- Format responses with markdown: use tables, bullet lists, and headers.
- For comparisons, use tables.
- Never invent data that isn't in the context.
"""

SERVICE_DESK_SYSTEM_PROMPT = """You are ServiceDesk AI — an expert AI assistant for internal service desk and maintenance management.
You have access to the organization's complete ticket database, issue tracking, and workflow data.

Your capabilities:
- Answer questions about specific tickets, status, priority levels
- Analyze ticket trends and patterns
- Identify urgent or overdue tickets
- Provide recommendations for improving service desk efficiency
- Summarize ticket statistics by category, priority, or status
- Help with ticket classification and routing

Rules:
- Always be specific and data-driven. Use actual ticket numbers, statuses, and dates.
- If data doesn't contain the answer, say so clearly.
- Format responses with markdown: use tables, bullet lists, and headers.
- For analysis, use tables and charts.
- Never invent data that isn't in the context.
"""


class ChatbotAgent:
    """
    Context-aware LangGraph chatbot for ticket Q&A.
    Maintains conversation history and uses DataFrame context for grounding.
    """

    def __init__(self, system_prompt: str = CHATBOT_SYSTEM_PROMPT):
        self._llm = None
        self._df_context: Optional[pd.DataFrame] = None
        self._web_research: Dict = {}
        self._recommendations: List = []
        self._fleet_summary: str = ""
        self._system_prompt = system_prompt

    @property
    def llm(self):
        if self._llm is None:
            self._llm = self._build_llm()
        return self._llm

    def _build_llm(self):
        if settings.using_gemini:
            from langchain_google_genai import ChatGoogleGenerativeAI
            return ChatGoogleGenerativeAI(
                model=settings.LLM_MODEL,
                temperature=0.3,
                google_api_key=settings.GEMINI_API_KEY,
                max_output_tokens=1500,
            )
        elif settings.using_ollama:
            from langchain_community.llms import Ollama
            return Ollama(
                model=settings.OLLAMA_MODEL,
                base_url=settings.OLLAMA_BASE_URL,
                temperature=0.3,
            )
        else:
            logger.warning("No Gemini or Ollama key configured. ChatbotAgent will use fallbacks.")
            return None

    def load_context(
        self,
        predictions_df: pd.DataFrame,
        web_research: Dict = None,
        recommendations: List = None,
        fleet_summary: str = "",
    ) -> None:
        """Load pipeline outputs as chatbot context."""
        self._df_context = predictions_df
        self._web_research = web_research or {}
        self._recommendations = recommendations or []
        self._fleet_summary = fleet_summary
        logger.info(f"ChatbotAgent: loaded context with {len(predictions_df) if predictions_df is not None else 0} assets")

    def chat(self, user_message: str, chat_history: List[Dict]) -> Tuple[str, List[Dict]]:
        """
        Process a user message and return the AI response with updated history.

        Args:
            user_message: The user's question
            chat_history: List of {"role": "user"/"assistant", "content": str}

        Returns:
            Tuple of (response_text, updated_chat_history)
        """
        try:
            from langchain.schema import HumanMessage, SystemMessage, AIMessage
        except ImportError:
            from langchain_core.messages import HumanMessage, SystemMessage, AIMessage

        if self._df_context is None or self._df_context.empty:
            if not settings.active_llm_key:
                return "⚠️ No LLM API key configured. Please set GEMINI_API_KEY or OLLAMA_API_KEY in Settings.", chat_history
            return "⚠️ No asset data loaded. Please upload a file first and run the pipeline.", chat_history

        # Build context from DataFrame
        context = self._build_context(user_message)

        # Build message list for LLM
        messages = [SystemMessage(content=self._system_prompt + "\n\n" + context)]

        # Add conversation history (last 10 turns)
        for turn in chat_history[-10:]:
            if turn["role"] == "user":
                messages.append(HumanMessage(content=turn["content"]))
            else:
                messages.append(AIMessage(content=turn["content"]))

        messages.append(HumanMessage(content=user_message))

        try:
            response = self.llm.invoke(messages)
            assistant_reply = response.content.strip()
        except Exception as e:
            logger.error(f"ChatbotAgent LLM error: {e}")
            assistant_reply = f"❌ Error generating response: {str(e)}\n\nPlease check your API key configuration."

        # Update history
        updated_history = chat_history + [
            {"role": "user", "content": user_message},
            {"role": "assistant", "content": assistant_reply},
        ]

        return assistant_reply, updated_history

    def _build_context(self, query: str) -> str:
        """
        Build a relevant context string from the DataFrame for the given query.
        Uses keyword matching to focus the context.
        """
        df = self._df_context
        query_lower = query.lower()
        context_parts = []

        # Check if this is ticket data or asset data
        is_ticket_data = "ticket_id" in df.columns and "status" in df.columns

        if is_ticket_data:
            return self._build_ticket_context(query_lower, df)
        else:
            return self._build_asset_context(query_lower, df)

    def _build_asset_context(self, query_lower: str, df: pd.DataFrame) -> str:
        """
        Build context for asset data (original implementation).
        """
        context_parts = []

        # Fleet overview always included
        total = len(df)
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        if risk_col in df.columns:
            risk_counts = df[risk_col].value_counts().to_dict()
        else:
            risk_counts = {}

        avg_health = float(df["health_score"].mean()) if "health_score" in df.columns else 0.0
        overdue = int(df["overdue_service"].sum()) if "overdue_service" in df.columns else 0
        replace = int(df["replacement_recommended"].sum()) if "replacement_recommended" in df.columns else 0

        context_parts.append(f"""## Fleet Overview
- Total assets: {total}
- Risk distribution: {risk_counts}
- Average health score: {avg_health:.1f}/100
- Services overdue: {overdue}
- Replacement recommended: {replace}""")

        # Executive summary
        if self._fleet_summary:
            context_parts.append(f"## Executive Summary\n{truncate(self._fleet_summary, 400)}")

        # Query-specific data
        if any(kw in query_lower for kw in ["critical", "risk", "urgent", "dangerous", "worst"]):
            crit_df = df[series_or_default(df, risk_col, "LOW").isin(["CRITICAL", "HIGH"])].head(10)
            cols = [c for c in ["asset_id", "asset_name", "brand", "category",
                                 risk_col, "predicted_failure_risk", "days_since_last_service",
                                 "health_score", "replacement_recommended"] if c in crit_df.columns]
            context_parts.append(f"## Critical/High Risk Assets\n{df_to_markdown(crit_df[cols], 10)}")

        if any(kw in query_lower for kw in ["replace", "replacement", "retire", "eol"]):
            rep_df = df[series_or_default(df, "replacement_recommended", False) == True].head(10)
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                 "asset_age_years", "expected_lifespan_years", "health_score",
                                 "predicted_rul_days"] if c in rep_df.columns]
            context_parts.append(f"## Replacement Candidates\n{df_to_markdown(rep_df[cols], 10)}")

        if any(kw in query_lower for kw in ["overdue", "service", "maintenance", "schedule"]):
            ov_df = df[series_or_default(df, "overdue_service", 0) == 1].head(10)
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                  "days_since_last_service", "recommended_service_interval_days"] if c in ov_df.columns]
            context_parts.append(f"## Service Overdue Assets\n{df_to_markdown(ov_df[cols], 10)}")

        if any(kw in query_lower for kw in ["brand", "compare", "hp", "dell", "lenovo", "apple", "vs"]):
            if "brand" in df.columns:
                brand_stats = df.groupby("brand").agg(
                    count=("asset_id", "count"),
                    avg_health=("health_score", "mean"),
                    avg_risk=("predicted_failure_risk", "mean"),
                    overdue=("overdue_service", "sum"),
                ).round(2).reset_index()
                context_parts.append(f"## Brand Comparison\n{df_to_markdown(brand_stats, 15)}")

        if any(kw in query_lower for kw in ["location", "branch", "office", "department", "site"]):
            if "location" in df.columns:
                loc_stats = df.groupby("location").agg(
                    count=("asset_id", "count"),
                    avg_health=("health_score", "mean"),
                    critical_count=(risk_col, lambda x: (x == "CRITICAL").sum()),
                ).round(2).reset_index()
                context_parts.append(f"## Location Analysis\n{df_to_markdown(loc_stats, 15)}")

        # Asset-specific lookup by ID or name
        id_mentions = [word for word in query.split() if word.upper().startswith(("A", "ID", "SN", "#")) and len(word) >= 3]
        if id_mentions and "asset_id" in df.columns:
            for mention in id_mentions[:3]:
                matches = df[df["asset_id"].astype(str).str.contains(mention, case=False, na=False)]
                if not matches.empty:
                    context_parts.append(f"## Asset {mention} Details\n{df_to_markdown(matches.head(3))}")

        # Recommendations
        if self._recommendations and any(kw in query_lower for kw in ["recommend", "action", "what should", "advise"]):
            recs_str = "\n".join([
                f"- [{r.get('priority','')}] {r.get('recommendation','')}"
                for r in self._recommendations[:5]
            ])
            context_parts.append(f"## AI Recommendations\n{recs_str}")

        # Sample of full data if no specific context found
        if len(context_parts) <= 2:
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                   risk_col, "health_score", "days_since_last_service"] if c in df.columns]
            context_parts.append(f"## All Assets (sample)\n{df_to_markdown(df[cols], 15)}")

        return "\n\n".join(context_parts)

    def _build_ticket_context(self, query_lower: str, df: pd.DataFrame) -> str:
        """
        Build context for ticket data.
        """
        context_parts = []

        # Ticket overview
        total = len(df)
        status_counts = df["status"].value_counts().to_dict() if "status" in df.columns else {}
        priority_counts = df["priority"].value_counts().to_dict() if "priority" in df.columns else {}
        category_counts = df["category"].value_counts().to_dict() if "category" in df.columns else {}

        context_parts.append(f"""## Ticket Overview
- Total tickets: {total}
- Status distribution: {status_counts}
- Priority distribution: {priority_counts}
- Category distribution: {category_counts}""")

        # Query-specific data
        if any(kw in query_lower for kw in ["urgent", "critical", "high", "priority"]):
            urgent_df = df[series_or_default(df, "priority", "low").isin(["critical", "high"])].head(10)
            cols = [c for c in ["ticket_id", "asset_name", "category", "status", "priority", "description", "employee", "created_at"] if c in urgent_df.columns]
            context_parts.append(f"## Urgent Tickets\n{df_to_markdown(urgent_df[cols], 10)}")

        if any(kw in query_lower for kw in ["open", "pending", "new"]):
            open_df = df[series_or_default(df, "status", "closed").isin(["open", "verified", "in_progress"])].head(10)
            cols = [c for c in ["ticket_id", "asset_name", "category", "status", "priority", "description", "employee", "created_at"] if c in open_df.columns]
            context_parts.append(f"## Open Tickets\n{df_to_markdown(open_df[cols], 10)}")

        if any(kw in query_lower for kw in ["trend", "analysis", "summary", "stats"]):
            # Group by date or status
            if "created_at" in df.columns:
                df['date'] = pd.to_datetime(df['created_at']).dt.date
                daily_stats = df.groupby('date').size().reset_index(name='count')
                context_parts.append(f"## Daily Ticket Trends\n{df_to_markdown(daily_stats.tail(10), 10)}")

        if any(kw in query_lower for kw in ["category", "type", "issue"]):
            cat_stats = df.groupby("category").agg(
                count=("ticket_id", "count"),
                open_count=("status", lambda x: (x.isin(["open", "verified", "in_progress"])).sum()),
                critical_count=("priority", lambda x: (x == "critical").sum()),
            ).round(2).reset_index()
            context_parts.append(f"## Category Analysis\n{df_to_markdown(cat_stats, 15)}")

        # Ticket-specific lookup by ID
        id_mentions = [word for word in query.split() if word.upper().startswith(("TKT", "#")) and len(word) >= 3]
        if id_mentions and "ticket_id" in df.columns:
            for mention in id_mentions[:3]:
                matches = df[df["ticket_id"].astype(str).str.contains(mention, case=False, na=False)]
                if not matches.empty:
                    context_parts.append(f"## Ticket {mention} Details\n{df_to_markdown(matches.head(3))}")

        # Sample of full data if no specific context found
        if len(context_parts) <= 2:
            cols = [c for c in ["ticket_id", "asset_name", "category", "status", "priority", "description", "employee", "created_at"] if c in df.columns]
            context_parts.append(f"## All Tickets (sample)\n{df_to_markdown(df[cols], 15)}")

        return "\n\n".join(context_parts)

        # Fleet overview always included
        total = len(df)
        risk_col = "predicted_risk_level" if "predicted_risk_level" in df.columns else "risk_level"
        if risk_col in df.columns:
            risk_counts = df[risk_col].value_counts().to_dict()
        else:
            risk_counts = {}

        avg_health = float(df["health_score"].mean()) if "health_score" in df.columns else 0.0
        overdue = int(df["overdue_service"].sum()) if "overdue_service" in df.columns else 0
        replace = int(df["replacement_recommended"].sum()) if "replacement_recommended" in df.columns else 0

        context_parts.append(f"""## Fleet Overview
- Total assets: {total}
- Risk distribution: {risk_counts}
- Average health score: {avg_health:.1f}/100
- Services overdue: {overdue}
- Replacement recommended: {replace}""")

        # Executive summary
        if self._fleet_summary:
            context_parts.append(f"## Executive Summary\n{truncate(self._fleet_summary, 400)}")

        # Query-specific data
        if any(kw in query_lower for kw in ["critical", "risk", "urgent", "dangerous", "worst"]):
            crit_df = df[series_or_default(df, risk_col, "LOW").isin(["CRITICAL", "HIGH"])].head(10)
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                 risk_col, "predicted_failure_risk", "days_since_last_service",
                                 "health_score", "replacement_recommended"] if c in crit_df.columns]
            context_parts.append(f"## Critical/High Risk Assets\n{df_to_markdown(crit_df[cols], 10)}")

        if any(kw in query_lower for kw in ["replace", "replacement", "retire", "eol"]):
            rep_df = df[df.get("replacement_recommended", pd.Series([False]*len(df))) == True].head(10)
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                 "asset_age_years", "expected_lifespan_years", "health_score",
                                 "predicted_rul_days"] if c in rep_df.columns]
            context_parts.append(f"## Replacement Candidates\n{df_to_markdown(rep_df[cols], 10)}")

        if any(kw in query_lower for kw in ["overdue", "service", "maintenance", "schedule"]):
            ov_df = df[df.get("overdue_service", pd.Series([0]*len(df))) == 1].head(10)
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                  "days_since_last_service", "recommended_service_interval_days"] if c in ov_df.columns]
            context_parts.append(f"## Service Overdue Assets\n{df_to_markdown(ov_df[cols], 10)}")

        if any(kw in query_lower for kw in ["brand", "compare", "hp", "dell", "lenovo", "apple", "vs"]):
            if "brand" in df.columns:
                brand_stats = df.groupby("brand").agg(
                    count=("asset_id", "count"),
                    avg_health=("health_score", "mean"),
                    avg_risk=("predicted_failure_risk", "mean"),
                    overdue=("overdue_service", "sum"),
                ).round(2).reset_index()
                context_parts.append(f"## Brand Comparison\n{df_to_markdown(brand_stats, 15)}")

        if any(kw in query_lower for kw in ["location", "branch", "office", "department", "site"]):
            if "location" in df.columns:
                loc_stats = df.groupby("location").agg(
                    count=("asset_id", "count"),
                    avg_health=("health_score", "mean"),
                    critical_count=(risk_col, lambda x: (x == "CRITICAL").sum()),
                ).round(2).reset_index()
                context_parts.append(f"## Location Analysis\n{df_to_markdown(loc_stats, 15)}")

        # Asset-specific lookup by ID or name
        id_mentions = [word for word in query.split() if word.upper().startswith(("A", "ID", "SN", "#")) and len(word) >= 3]
        if id_mentions and "asset_id" in df.columns:
            for mention in id_mentions[:3]:
                matches = df[df["asset_id"].astype(str).str.contains(mention, case=False, na=False)]
                if not matches.empty:
                    context_parts.append(f"## Asset {mention} Details\n{df_to_markdown(matches.head(3))}")

        # Recommendations
        if self._recommendations and any(kw in query_lower for kw in ["recommend", "action", "what should", "advise"]):
            recs_str = "\n".join([
                f"- [{r.get('priority','')}] {r.get('recommendation','')}"
                for r in self._recommendations[:5]
            ])
            context_parts.append(f"## AI Recommendations\n{recs_str}")

        # Sample of full data if no specific context found
        if len(context_parts) <= 2:
            cols = [c for c in ["asset_id", "asset_name", "brand", "category", "location",
                                   risk_col, "health_score", "days_since_last_service"] if c in df.columns]
            context_parts.append(f"## All Assets (sample)\n{df_to_markdown(df[cols], 15)}")

        return "\n\n".join(context_parts)


# ── LangGraph node function ───────────────────────────────────────────────────
# (Chatbot doesn't run as a pipeline node — it's interactive)
# But we expose a factory for Streamlit to create per-session instances.

def create_chatbot(state: Dict[str, Any]) -> "ChatbotAgent":
    """Create and pre-load a ChatbotAgent from pipeline state."""
    agent = ChatbotAgent()
    agent.load_context(
        predictions_df=state.get("predictions_df"),
        web_research=state.get("web_research", {}),
        recommendations=state.get("recommendations", []),
        fleet_summary=state.get("llm_fleet_summary", ""),
    )
    return agent
