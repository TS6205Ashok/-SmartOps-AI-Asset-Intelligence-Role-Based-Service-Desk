"""
utils/mail.py
SMTP Email helper with HTML templates for alerts and reports.
"""

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.mime.base import MIMEBase
from email import encoders
from typing import List, Optional
from pathlib import Path

from utils.config import config
from utils.logger import get_logger

logger = get_logger(__name__)


def _build_alert_html(assets: list) -> str:
    rows = ""
    for a in assets:
        risk_color = "#ef4444" if a.get("failure_risk", 0) > 0.7 else "#f59e0b"
        rows += f"""
        <tr>
          <td style="padding:8px;border:1px solid #e2e8f0">{a.get('asset_id','')}</td>
          <td style="padding:8px;border:1px solid #e2e8f0">{a.get('asset_type','')}</td>
          <td style="padding:8px;border:1px solid #e2e8f0">{a.get('location','')}</td>
          <td style="padding:8px;border:1px solid #e2e8f0;font-weight:bold;color:{risk_color}">
            {round(a.get('health_score', 0), 1)}
          </td>
          <td style="padding:8px;border:1px solid #e2e8f0;color:{risk_color};font-weight:bold">
            {a.get('risk_label', 'Unknown')}
          </td>
        </tr>"""

    return f"""
    <html><body style="font-family:Arial,sans-serif;background:#f8fafc;padding:20px">
      <div style="max-width:700px;margin:auto;background:white;border-radius:12px;
                  box-shadow:0 4px 20px rgba(0,0,0,0.1);overflow:hidden">
        <div style="background:linear-gradient(135deg,#1e3a5f,#2563eb);padding:24px;color:white">
          <h2 style="margin:0">⚠️ IT Asset Health Alert</h2>
          <p style="margin:4px 0 0;opacity:0.85">Predictive Maintenance System — Critical Assets Report</p>
        </div>
        <div style="padding:24px">
          <p style="color:#334155">The following assets require immediate attention:</p>
          <table style="width:100%;border-collapse:collapse;font-size:14px">
            <thead>
              <tr style="background:#f1f5f9">
                <th style="padding:10px;border:1px solid #e2e8f0;text-align:left">Asset ID</th>
                <th style="padding:10px;border:1px solid #e2e8f0;text-align:left">Type</th>
                <th style="padding:10px;border:1px solid #e2e8f0;text-align:left">Location</th>
                <th style="padding:10px;border:1px solid #e2e8f0;text-align:left">Health Score</th>
                <th style="padding:10px;border:1px solid #e2e8f0;text-align:left">Risk Level</th>
              </tr>
            </thead>
            <tbody>{rows}</tbody>
          </table>
          <p style="margin-top:20px;color:#64748b;font-size:13px">
            Please take immediate action to prevent equipment failure and data loss.
          </p>
        </div>
        <div style="background:#f8fafc;padding:16px;text-align:center;color:#94a3b8;font-size:12px">
          AI Predictive Maintenance System &bull; Auto-generated alert
        </div>
      </div>
    </body></html>"""


def _build_report_html(summary: dict) -> str:
    return f"""
    <html><body style="font-family:Arial,sans-serif;background:#f8fafc;padding:20px">
      <div style="max-width:600px;margin:auto;background:white;border-radius:12px;
                  box-shadow:0 4px 20px rgba(0,0,0,0.1);overflow:hidden">
        <div style="background:linear-gradient(135deg,#064e3b,#059669);padding:24px;color:white">
          <h2 style="margin:0">📊 Weekly Asset Health Report</h2>
          <p style="margin:4px 0 0;opacity:0.85">AI Predictive Maintenance System</p>
        </div>
        <div style="padding:24px">
          <table style="width:100%;border-collapse:collapse;font-size:15px">
            <tr><td style="padding:10px;color:#64748b">Total Assets</td>
                <td style="padding:10px;font-weight:bold;color:#1e293b">{summary.get('total_assets',0)}</td></tr>
            <tr style="background:#f8fafc">
                <td style="padding:10px;color:#64748b">Healthy (Score ≥ 60)</td>
                <td style="padding:10px;font-weight:bold;color:#059669">{summary.get('healthy',0)}</td></tr>
            <tr><td style="padding:10px;color:#64748b">Warning (30–60)</td>
                <td style="padding:10px;font-weight:bold;color:#d97706">{summary.get('warning',0)}</td></tr>
            <tr style="background:#f8fafc">
                <td style="padding:10px;color:#64748b">Critical (Score &lt; 30)</td>
                <td style="padding:10px;font-weight:bold;color:#dc2626">{summary.get('critical',0)}</td></tr>
            <tr><td style="padding:10px;color:#64748b">Avg Health Score</td>
                <td style="padding:10px;font-weight:bold;color:#1e293b">{summary.get('avg_health',0):.1f}</td></tr>
            <tr style="background:#f8fafc">
                <td style="padding:10px;color:#64748b">Services Due This Week</td>
                <td style="padding:10px;font-weight:bold;color:#7c3aed">{summary.get('services_due',0)}</td></tr>
          </table>
        </div>
        <div style="background:#f8fafc;padding:16px;text-align:center;color:#94a3b8;font-size:12px">
          AI Predictive Maintenance System &bull; Auto-generated weekly report
        </div>
      </div>
    </body></html>"""


def send_email(
    to_addresses: List[str],
    subject: str,
    html_body: str,
    attachment_path: Optional[Path] = None,
) -> bool:
    """Send an HTML email via SMTP. Returns True on success."""
    if not config.SMTP_USER or not config.SMTP_PASSWORD:
        logger.warning("SMTP credentials not configured — skipping email send.")
        return False

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = config.SMTP_USER
        msg["To"] = ", ".join(to_addresses)

        msg.attach(MIMEText(html_body, "html"))

        if attachment_path and Path(attachment_path).exists():
            with open(attachment_path, "rb") as f:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(f.read())
            encoders.encode_base64(part)
            part.add_header(
                "Content-Disposition",
                f"attachment; filename={Path(attachment_path).name}",
            )
            msg.attach(part)

        with smtplib.SMTP(config.SMTP_HOST, config.SMTP_PORT) as server:
            server.ehlo()
            server.starttls()
            server.login(config.SMTP_USER, config.SMTP_PASSWORD)
            server.sendmail(config.SMTP_USER, to_addresses, msg.as_string())

        logger.info(f"Email sent to {to_addresses}: {subject}")
        return True

    except Exception as e:
        logger.error(f"Failed to send email: {e}")
        return False


def send_critical_alert(assets: list) -> bool:
    """Send HTML alert email for critical/high-risk assets."""
    html = _build_alert_html(assets)
    return send_email(
        to_addresses=config.ALERT_RECIPIENTS,
        subject=f"🚨 CRITICAL: {len(assets)} IT Asset(s) Require Immediate Attention",
        html_body=html,
    )


def send_weekly_report(summary: dict, attachment_path: Optional[Path] = None) -> bool:
    """Send a formatted weekly summary report email."""
    html = _build_report_html(summary)
    return send_email(
        to_addresses=config.ALERT_RECIPIENTS,
        subject="📊 Weekly IT Asset Health Report — Predictive Maintenance System",
        html_body=html,
        attachment_path=attachment_path,
    )
