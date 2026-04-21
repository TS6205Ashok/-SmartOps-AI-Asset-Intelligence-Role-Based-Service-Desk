"""
Helper utilities for the application
"""

import os
import random
import string
from datetime import datetime
from service_desk.database import SessionLocal, Ticket, AuditLog

UPLOAD_FOLDER = os.getenv("UPLOAD_FOLDER", "./uploads")
ALLOWED_EXTENSIONS = set(os.getenv("ALLOWED_EXTENSIONS", "jpg,jpeg,png,pdf,doc,docx").split(","))


def allowed_file(filename: str) -> bool:
    """Check if file extension is allowed"""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def save_upload_file(uploaded_file) -> str:
    """
    Save uploaded file and return path
    Returns relative file path or None if failed
    """
    try:
        if not uploaded_file:
            return None

        # Generate unique filename
        ext = uploaded_file.name.split(".")[-1]
        unique_name = f"{datetime.now().strftime('%Y%m%d_%H%M%S')}_{random.randint(1000, 9999)}.{ext}"
        file_path = os.path.join(UPLOAD_FOLDER, unique_name)

        # Create folder if not exists
        os.makedirs(UPLOAD_FOLDER, exist_ok=True)

        # Save file
        with open(file_path, "wb") as f:
            f.write(uploaded_file.getbuffer())

        return file_path
    except Exception as e:
        print(f"File upload error: {str(e)}")
        return None


def generate_ticket_number() -> str:
    """Generate unique ticket number"""
    db = SessionLocal()
    try:
        # Get count of tickets
        count = db.query(Ticket).count()
        return f"TKT-{count + 1:06d}"
    finally:
        db.close()


def log_audit_event(user_id: int | None, action: str, details: str = "") -> None:
    """Persist an audit trail entry for a user action."""
    db = SessionLocal()
    try:
        db.add(AuditLog(user_id=user_id, action=action, details=details))
        db.commit()
    except Exception:
        db.rollback()
    finally:
        db.close()


def format_date(dt: datetime) -> str:
    """Format datetime to readable string"""
    if not dt:
        return "N/A"
    return dt.strftime("%d %b %Y, %H:%M")


def format_currency(amount: float) -> str:
    """Format currency"""
    return f"${amount:,.2f}"


def get_issue_type_icon(issue_type: str) -> str:
    """Get emoji icon for issue type"""
    icons = {
        "system_issue": "💻",
        "printer_issue": "🖨️",
        "ac_issue": "❄️",
        "network_issue": "🌐",
        "machine_breakdown": "⚙️",
        "software_issue": "📱",
        "asset_request": "📦",
        "other": "📌"
    }
    return icons.get(issue_type, "📝")


def get_status_badge_color(status: str) -> str:
    """Get color for status badge"""
    colors = {
        "open": "#FFA500",  # Orange
        "verified": "#4169E1",  # Blue
        "in_progress": "#FFD700",  # Gold
        "waiting_parts": "#FF6347",  # Tomato
        "need_approval": "#9370DB",  # Purple
        "resolved": "#32CD32",  # Lime green
        "closed": "#808080",  # Gray
        "rejected": "#DC143C"  # Crimson
    }
    return colors.get(status, "#808080")


def get_priority_color(priority: str) -> str:
    """Get color for priority badge"""
    colors = {
        "low": "#90EE90",  # Light green
        "medium": "#FFD700",  # Gold
        "high": "#FF8C00",  # Dark orange
        "critical": "#DC143C"  # Crimson
    }
    return colors.get(priority, "#808080")


def calculate_sla_breach(created_at: datetime, status: str) -> bool:
    """
    Check if ticket has breached SLA
    SLA: 24 hours for open, 72 hours for others
    """
    if status == "resolved" or status == "closed":
        return False

    sla_hours = 24 if status == "open" else 72
    elapsed = (datetime.utcnow() - created_at).total_seconds() / 3600
    return elapsed > sla_hours


def get_role_display_name(role: str) -> str:
    """Get readable role name"""
    roles = {
        "employee": "Employee",
        "it_support": "IT Support",
        "manager": "Manager"
    }
    return roles.get(role, role)


def truncate_text(text: str, max_length: int = 100) -> str:
    """Truncate text with ellipsis"""
    if not text:
        return ""
    if len(text) > max_length:
        return text[:max_length] + "..."
    return text
