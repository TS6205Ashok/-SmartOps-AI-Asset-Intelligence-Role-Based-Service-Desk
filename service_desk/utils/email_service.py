"""
Email Service
Sends emails for notifications, approvals, reminders, and ticket updates.
"""

import os
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from dotenv import load_dotenv
import threading

load_dotenv()

SMTP_SERVER = os.getenv("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
EMAIL_FROM = os.getenv("EMAIL_FROM", SMTP_USER)


def send_email_async(to_email: str, subject: str, html_body: str):
    """Send email asynchronously to avoid blocking"""
    thread = threading.Thread(
        target=send_email,
        args=(to_email, subject, html_body),
        daemon=True
    )
    thread.start()


def send_email(to_email: str, subject: str, html_body: str) -> bool:
    """Send HTML email"""
    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = EMAIL_FROM
        msg["To"] = to_email

        # Attach HTML
        msg.attach(MIMEText(html_body, "html"))

        # Send
        with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.send_message(msg)

        return True
    except Exception as e:
        print(f"Email send failed: {str(e)}")
        return False


def send_ticket_created_email(employee_email: str, ticket_number: str, issue_type: str):
    """Notify employee that ticket was created"""
    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
            <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 5px rgba(0,0,0,0.1);">
                <h2 style="color: #333; border-bottom: 3px solid #28a745; padding-bottom: 10px;">Ticket Created Successfully</h2>
                <p style="color: #666; font-size: 16px; line-height: 1.6;">
                    Your support ticket has been created and assigned a ticket number.
                </p>
                <div style="background-color: #f8f9fa; padding: 15px; border-left: 4px solid #28a745; margin: 20px 0;">
                    <p style="margin: 5px 0;"><strong>Ticket Number:</strong> {ticket_number}</p>
                    <p style="margin: 5px 0;"><strong>Issue Type:</strong> {issue_type.replace('_', ' ').title()}</p>
                    <p style="margin: 5px 0;"><strong>Status:</strong> Open</p>
                </div>
                <p style="color: #666; font-size: 14px;">
                    Our IT Support team will review your ticket shortly. You can track the status in your dashboard.
                </p>
            </div>
        </body>
    </html>
    """
    send_email_async(employee_email, f"Ticket Created - {ticket_number}", html_body)


def send_approval_request_email(manager_email: str, ticket_number: str, amount: float, reason: str):
    """Notify manager of approval request"""
    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
            <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 5px rgba(0,0,0,0.1);">
                <h2 style="color: #333; border-bottom: 3px solid #ffc107; padding-bottom: 10px;">Approval Request</h2>
                <p style="color: #666; font-size: 16px; line-height: 1.6;">
                    A repair/service request requires your approval.
                </p>
                <div style="background-color: #fff3cd; padding: 15px; border-left: 4px solid #ffc107; margin: 20px 0;">
                    <p style="margin: 5px 0;"><strong>Ticket Number:</strong> {ticket_number}</p>
                    <p style="margin: 5px 0;"><strong>Amount:</strong> ${amount:.2f}</p>
                    <p style="margin: 5px 0;"><strong>Reason:</strong> {reason}</p>
                </div>
                <p style="color: #666; font-size: 14px;">
                    Please review and approve/reject this request in your dashboard.
                </p>
            </div>
        </body>
    </html>
    """
    send_email_async(manager_email, f"Approval Required - {ticket_number}", html_body)


def send_approval_notification_email(it_support_email: str, ticket_number: str, approved: bool):
    """Notify IT Support of approval decision"""
    status = "Approved" if approved else "Rejected"
    color = "#28a745" if approved else "#dc3545"

    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
            <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 5px rgba(0,0,0,0.1);">
                <h2 style="color: #333; border-bottom: 3px solid {color}; padding-bottom: 10px;">Approval {status}</h2>
                <div style="background-color: {color}; color: white; padding: 15px; border-radius: 5px; text-align: center; margin: 20px 0;">
                    <p style="font-size: 18px; font-weight: bold;">Ticket {ticket_number}</p>
                    <p style="font-size: 24px; font-weight: bold;">{status.upper()}</p>
                </div>
                <p style="color: #666; font-size: 14px;">
                    You can now proceed with the repair/service if approved, or close the ticket if rejected.
                </p>
            </div>
        </body>
    </html>
    """
    subject = f"Approval {status} - {ticket_number}"
    send_email_async(it_support_email, subject, html_body)


def send_ticket_resolved_email(employee_email: str, ticket_number: str):
    """Notify employee that their ticket is resolved"""
    html_body = f"""
    <html>
        <body style="font-family: Arial, sans-serif; background-color: #f5f5f5; padding: 20px;">
            <div style="max-width: 600px; margin: 0 auto; background-color: white; padding: 30px; border-radius: 10px; box-shadow: 0 2px 5px rgba(0,0,0,0.1);">
                <h2 style="color: #333; border-bottom: 3px solid #28a745; padding-bottom: 10px;">Ticket Resolved</h2>
                <p style="color: #666; font-size: 16px; line-height: 1.6;">
                    Your support ticket has been resolved by our IT Support team.
                </p>
                <div style="background-color: #d4edda; padding: 15px; border-left: 4px solid #28a745; margin: 20px 0;">
                    <p style="margin: 5px 0;"><strong>Ticket Number:</strong> {ticket_number}</p>
                    <p style="margin: 5px 0;"><strong>Status:</strong> Resolved</p>
                </div>
                <p style="color: #666; font-size: 14px;">
                    Thank you for using our service desk. If you have any feedback, please let us know!
                </p>
            </div>
        </body>
    </html>
    """
    send_email_async(employee_email, f"Ticket Resolved - {ticket_number}", html_body)
