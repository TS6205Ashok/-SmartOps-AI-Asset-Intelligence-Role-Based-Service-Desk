"""
agents/scheduler_agent.py
APScheduler-based scheduler for automated jobs:
  - Daily: Critical asset alert at 8:00 AM
  - Weekly: Health summary report every Monday at 9:00 AM
  - Hourly: Refresh predictions (optional)

Usage: Start in a background thread from app.py
"""

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from datetime import datetime

from agents.data_agent import DataAgent
from agents.prediction_agent import PredictionAgent
from agents.email_agent import EmailAgent
from dashboard.reports import generate_excel_report
from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


def _run_daily_alert():
    """Job: predict and alert on critical assets."""
    logger.info(f"[Scheduler] Daily alert job started at {datetime.now()}")
    try:
        data_agent = DataAgent()
        pred_agent = PredictionAgent()
        email_agent = EmailAgent()

        df = data_agent.load_from_csv()
        df_pred = pred_agent.run_predictions(df)
        alert_records = pred_agent.to_alert_records(df_pred)

        if alert_records:
            result = email_agent.send_critical_alert(alert_records)
            logger.info(f"[Scheduler] Daily alert: {result}")
        else:
            logger.info("[Scheduler] No critical assets today — no alert sent.")
    except Exception as e:
        logger.error(f"[Scheduler] Daily alert job failed: {e}")


def _run_weekly_report():
    """Job: generate and email weekly summary."""
    logger.info(f"[Scheduler] Weekly report job started at {datetime.now()}")
    try:
        data_agent = DataAgent()
        pred_agent = PredictionAgent()
        email_agent = EmailAgent()

        df = data_agent.load_from_csv()
        df_pred = pred_agent.run_predictions(df)
        summary = pred_agent.summarize(df_pred)

        # Generate Excel attachment
        report_path = config.BASE_DIR / "data" / "processed" / "weekly_report.xlsx"
        generate_excel_report(df_pred, str(report_path))

        result = email_agent.send_weekly_report(summary, attachment_path=report_path)
        logger.info(f"[Scheduler] Weekly report: {result}")
    except Exception as e:
        logger.error(f"[Scheduler] Weekly report job failed: {e}")


class SchedulerAgent:
    """Manages all scheduled background jobs."""

    def __init__(self):
        self._scheduler = BackgroundScheduler(timezone="Asia/Kolkata")
        self._running = False

    def start(self):
        if self._running:
            return

        # Daily alert: 8:00 AM every day
        self._scheduler.add_job(
            _run_daily_alert,
            CronTrigger(hour=8, minute=0),
            id="daily_alert",
            replace_existing=True,
        )

        # Weekly report: Monday 9:00 AM
        self._scheduler.add_job(
            _run_weekly_report,
            CronTrigger(day_of_week="mon", hour=9, minute=0),
            id="weekly_report",
            replace_existing=True,
        )

        self._scheduler.start()
        self._running = True
        logger.info("SchedulerAgent started: daily alert @ 08:00, weekly report @ Mon 09:00")

    def stop(self):
        if self._running:
            self._scheduler.shutdown(wait=False)
            self._running = False
            logger.info("SchedulerAgent stopped.")

    def run_now(self, job_id: str):
        """Manually trigger a scheduled job for testing."""
        job_map = {
            "daily_alert": _run_daily_alert,
            "weekly_report": _run_weekly_report,
        }
        fn = job_map.get(job_id)
        if fn:
            logger.info(f"Manual trigger: {job_id}")
            fn()
        else:
            logger.warning(f"Unknown job_id: {job_id}")

    def list_jobs(self) -> list:
        return [
            {"id": j.id, "next_run": str(j.next_run_time)}
            for j in self._scheduler.get_jobs()
        ]
