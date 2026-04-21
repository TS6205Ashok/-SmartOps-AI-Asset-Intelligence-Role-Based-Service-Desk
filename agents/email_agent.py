"""
agents/email_agent.py
Sends email alerts and reports via SMTP.
"""

from pathlib import Path
from utils.mail import send_critical_alert, send_weekly_report
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


class EmailAgent:
    """
    Handles all outbound email communications:
    - Critical asset alerts
    - Weekly summary reports
    - On-demand reports with attachments
    """

    def send_critical_alert(self, assets: list) -> dict:
        """
        Send HTML critical alert email for a list of asset dicts.
        Each dict should have: asset_id, asset_type, location, health_score, risk_label
        """
        if not assets:
            return {"success": False, "reason": "No critical assets to alert."}

        logger.info(f"EmailAgent: Sending critical alert for {len(assets)} assets")
        success = send_critical_alert(assets)

        return {
            "success": success,
            "assets_alerted": len(assets),
            "recipients": config.ALERT_RECIPIENTS,
        }

    def send_weekly_report(self, summary: dict, attachment_path: Path = None) -> dict:
        """Send weekly summary report email."""
        logger.info("EmailAgent: Sending weekly report")
        success = send_weekly_report(summary, attachment_path=attachment_path)
        return {
            "success": success,
            "recipients": config.ALERT_RECIPIENTS,
        }

    def send_service_reminder(self, assets: list) -> dict:
        """Send service-due reminder email."""
        if not assets:
            return {"success": False, "reason": "No services due."}

        # Reuse the alert template with customized header
        for a in assets:
            a["risk_label"] = "Service Due"

        logger.info(f"EmailAgent: Sending service reminder for {len(assets)} assets")
        success = send_critical_alert(assets)
        return {
            "success": success,
            "assets_count": len(assets),
        }

    def is_configured(self) -> bool:
        """Check if SMTP credentials are set in .env."""
        return bool(config.SMTP_USER and config.SMTP_PASSWORD)
