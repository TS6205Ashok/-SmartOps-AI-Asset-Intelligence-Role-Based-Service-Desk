"""
Database Models for Service Desk Application
SQLAlchemy ORM models for all entities
"""

from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, Float, ForeignKey, Enum
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime
import enum

Base = declarative_base()


class UserRole(str, enum.Enum):
    """User roles in the system"""
    EMPLOYEE = "employee"
    IT_SUPPORT = "it_support"
    MANAGER = "manager"


class TicketStatus(str, enum.Enum):
    """Ticket status workflow"""
    OPEN = "open"
    VERIFIED = "verified"
    IN_PROGRESS = "in_progress"
    WAITING_PARTS = "waiting_parts"
    NEED_APPROVAL = "need_approval"
    RESOLVED = "resolved"
    CLOSED = "closed"
    REJECTED = "rejected"


class TicketPriority(str, enum.Enum):
    """Ticket priority levels"""
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IssueType(str, enum.Enum):
    """Types of issues that can be raised"""
    SYSTEM_ISSUE = "system_issue"
    PRINTER_ISSUE = "printer_issue"
    AC_ISSUE = "ac_issue"
    NETWORK_ISSUE = "network_issue"
    MACHINE_BREAKDOWN = "machine_breakdown"
    SOFTWARE_ISSUE = "software_issue"
    ASSET_REQUEST = "asset_request"
    OTHER = "other"


class ApprovalStatus(str, enum.Enum):
    """Approval request status"""
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


# ════════════════════════════════════════════════════════════════════════════
# USERS TABLE
# ════════════════════════════════════════════════════════════════════════════

class User(Base):
    """User model for authentication and role management"""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(150), nullable=False)
    email = Column(String(150), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.EMPLOYEE)
    is_verified = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    department = Column(String(100), nullable=True)
    phone = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    tickets = relationship("Ticket", back_populates="employee", foreign_keys="Ticket.employee_id")
    assigned_tickets = relationship("Ticket", back_populates="assigned_to_user", foreign_keys="Ticket.assigned_to")
    approvals_requested = relationship("Approval", back_populates="requested_by_user", foreign_keys="Approval.requested_by")
    approvals_approved = relationship("Approval", back_populates="approved_by_user", foreign_keys="Approval.approved_by")

    def __repr__(self):
        return f"<User {self.email} ({self.role})>"


# ════════════════════════════════════════════════════════════════════════════
# TICKETS TABLE
# ════════════════════════════════════════════════════════════════════════════

class Ticket(Base):
    """Support ticket model"""
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True)
    ticket_number = Column(String(20), unique=True, nullable=False, index=True)  # e.g., TKT-001
    employee_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    issue_type = Column(Enum(IssueType), nullable=False)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=False)
    image_path = Column(String(255), nullable=True)
    status = Column(Enum(TicketStatus), default=TicketStatus.OPEN, index=True)
    priority = Column(Enum(TicketPriority), default=TicketPriority.MEDIUM)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)  # IT Support staff
    resolution_notes = Column(Text, nullable=True)
    resolution_date = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    employee = relationship("User", back_populates="tickets", foreign_keys=[employee_id])
    assigned_to_user = relationship("User", back_populates="assigned_tickets", foreign_keys=[assigned_to])
    approvals = relationship("Approval", back_populates="ticket", cascade="all, delete-orphan")
    updates = relationship("TicketUpdate", back_populates="ticket", cascade="all, delete-orphan")

    def __repr__(self):
        return f"<Ticket {self.ticket_number} ({self.status})>"


# ════════════════════════════════════════════════════════════════════════════
# TICKET UPDATES TABLE (Maintenance/Status Updates)
# ════════════════════════════════════════════════════════════════════════════

class TicketUpdate(Base):
    """Track updates/maintenance records for tickets"""
    __tablename__ = "ticket_updates"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False, index=True)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    status = Column(Enum(TicketStatus), nullable=False)
    notes = Column(Text, nullable=True)
    parts_used = Column(String(255), nullable=True)
    work_hours = Column(Float, nullable=True)  # Hours spent on repair
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    ticket = relationship("Ticket", back_populates="updates")
    updated_by_user = relationship("User", foreign_keys=[updated_by])

    def __repr__(self):
        return f"<TicketUpdate TKT-{self.ticket_id} ({self.status})>"


# ════════════════════════════════════════════════════════════════════════════
# APPROVALS TABLE
# ════════════════════════════════════════════════════════════════════════════

class Approval(Base):
    """Approval requests for repairs/services requiring manager approval"""
    __tablename__ = "approvals"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=False, index=True)
    requested_by = Column(Integer, ForeignKey("users.id"), nullable=False)  # IT Support person
    amount = Column(Float, nullable=False)  # Cost of repair/service
    reason = Column(Text, nullable=False)  # Why approval is needed
    status = Column(Enum(ApprovalStatus), default=ApprovalStatus.PENDING, index=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)  # Manager
    rejection_reason = Column(Text, nullable=True)
    requested_at = Column(DateTime, default=datetime.utcnow)
    approved_at = Column(DateTime, nullable=True)

    # Relationships
    ticket = relationship("Ticket", back_populates="approvals")
    requested_by_user = relationship("User", back_populates="approvals_requested", foreign_keys=[requested_by])
    approved_by_user = relationship("User", back_populates="approvals_approved", foreign_keys=[approved_by])

    def __repr__(self):
        return f"<Approval APR-{self.id} ({self.status})>"


# ════════════════════════════════════════════════════════════════════════════
# EMAIL LOG TABLE (Optional: for audit trail)
# ════════════════════════════════════════════════════════════════════════════

class EmailLog(Base):
    """Log of all sent emails for audit purposes"""
    __tablename__ = "email_logs"

    id = Column(Integer, primary_key=True, index=True)
    to_email = Column(String(150), nullable=False)
    subject = Column(String(255), nullable=False)
    body = Column(Text, nullable=False)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    sent_at = Column(DateTime, default=datetime.utcnow)
    status = Column(String(50), default="sent")  # sent, failed, pending

    def __repr__(self):
        return f"<EmailLog {self.to_email} ({self.status})>"


class AuditLog(Base):
    """Audit trail for important application actions"""
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, index=True)
    action = Column(String(100), nullable=False)
    details = Column(Text, nullable=True)
    timestamp = Column(DateTime, default=datetime.utcnow, index=True)

    user = relationship("User", backref="audit_logs")

    def __repr__(self):
        return f"<AuditLog {self.action} ({self.timestamp})>"
