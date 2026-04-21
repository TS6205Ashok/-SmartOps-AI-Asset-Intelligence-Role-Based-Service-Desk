"""
agents/query_agent.py
Parses natural language / command-style user queries
and routes them to the appropriate agent actions.

Supported commands:
  status <type>        → Show all assets of a type with predictions
  critical             → Show critical assets
  risky / high risk    → Show high-risk assets
  service due          → Show services overdue
  replace              → Show replacement candidates
  summary              → Dashboard summary
  help                 → Show available commands
"""

import re
from utils.logger import get_logger

logger = get_logger(__name__)

COMMAND_PATTERNS = [
    (r"status\s+(\w[\w\s]*)", "status"),
    (r"show\s+(\w[\w\s]*)\s+assets?", "filter_type"),
    (r"(critical|danger)", "critical"),
    (r"(risky|high.?risk|at.?risk)", "high_risk"),
    (r"service.?(due|needed|required|overdue)", "service_due"),
    (r"(replace|replacement|retire)", "replacement"),
    (r"(summary|overview|total)", "summary"),
    (r"(all|list|show all)", "all"),
    (r"(help|\?|commands)", "help"),
    (r"how many\s+(\w[\w\s]*)", "count_type"),
    (r"(email|send alert|alert)", "send_alert"),
    (r"report", "report"),
    (r"(\w[\w\s]*)\s+in\s+(.+)", "filter_location"),
]

HELP_TEXT = """
**Available Commands:**

| Command | Description |
|---------|-------------|
| `status computer` | Show all computers with health status |
| `status laptop` | Show all laptops |
| `critical` | List critical health assets |
| `high risk` | List high failure risk assets |
| `service due` | Show assets with overdue maintenance |
| `replace` | Show replacement candidates |
| `summary` | Overall health scorecard |
| `how many servers` | Count of server assets |
| `send alert` | Trigger email to IT team |
| `report` | Generate downloadable report |
| `all` | Show all assets |
| `help` | Show this menu |
"""


class QueryAgent:
    """
    Parses user commands and returns structured intent for the chatbot.
    """

    def parse(self, user_input: str) -> dict:
        """
        Returns:
          {
            "intent": str,
            "target": str | None,
            "raw": str
          }
        """
        text = user_input.strip().lower()
        logger.info(f"QueryAgent parsing: '{text}'")

        for pattern, intent in COMMAND_PATTERNS:
            match = re.search(pattern, text)
            if match:
                target = match.group(1).strip() if match.lastindex else None
                logger.info(f"  Matched intent='{intent}' target='{target}'")
                return {"intent": intent, "target": target, "raw": user_input}

        logger.info("  No pattern matched — returning 'unknown'")
        return {"intent": "unknown", "target": None, "raw": user_input}

    def get_help(self) -> str:
        return HELP_TEXT

    def intent_description(self, intent: dict) -> str:
        """Human-readable description of the parsed intent."""
        i = intent["intent"]
        t = intent["target"]
        descriptions = {
            "status": f"📋 Showing status for: **{t}**",
            "filter_type": f"🔍 Filtering assets of type: **{t}**",
            "critical": "🚨 Showing critical health assets",
            "high_risk": "⚠️ Showing high failure risk assets",
            "service_due": "🔧 Showing assets with service overdue",
            "replacement": "🔄 Showing replacement candidates",
            "summary": "📊 Generating overall summary",
            "all": "📋 Showing all assets",
            "count_type": f"🔢 Counting assets of type: **{t}**",
            "send_alert": "📧 Sending critical alert email",
            "report": "📄 Generating downloadable report",
            "help": "ℹ️ Showing available commands",
            "unknown": f"🤔 I didn't understand: *{intent['raw']}*. Type `help` for commands.",
        }
        return descriptions.get(i, f"Processing: {i}")
