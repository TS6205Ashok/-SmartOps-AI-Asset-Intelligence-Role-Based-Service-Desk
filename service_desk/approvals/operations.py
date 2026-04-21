"""
Approval workflow operations
Handle approval requests for repairs and services
"""

from typing import List, Optional
from datetime import datetime
from service_desk.database import SessionLocal, Approval, ApprovalStatus, Ticket, TicketStatus
from service_desk.utils.email_service import send_approval_request_email, send_approval_notification_email
from service_desk.utils.helpers import log_audit_event


def create_approval_request(
    ticket_id: int,
    requested_by: int,
    amount: float,
    reason: str,
    manager_email: Optional[str] = None
) -> Optional[Approval]:
    """Create approval request for repair/service"""
    db = SessionLocal()
    try:
        approval = Approval(
            ticket_id=ticket_id,
            requested_by=requested_by,
            amount=amount,
            reason=reason,
            status=ApprovalStatus.PENDING
        )
        db.add(approval)
        db.commit()
        db.refresh(approval)

        # Send notification to manager
        if manager_email:
            ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
            if ticket:
                send_approval_request_email(manager_email, ticket.ticket_number, amount, reason)

        log_audit_event(requested_by, "approval_requested", f"Ticket={ticket_id} Amount={amount}")

        return approval
    except Exception as e:
        db.rollback()
        print(f"Error creating approval request: {str(e)}")
        return None
    finally:
        db.close()


def get_approval(approval_id: int) -> Optional[Approval]:
    """Get approval by ID"""
    db = SessionLocal()
    try:
        return db.query(Approval).filter(Approval.id == approval_id).first()
    finally:
        db.close()


def get_ticket_approvals(ticket_id: int) -> List[Approval]:
    """Get all approvals for a ticket"""
    db = SessionLocal()
    try:
        return db.query(Approval).filter(Approval.ticket_id == ticket_id).order_by(Approval.requested_at.desc()).all()
    finally:
        db.close()


def get_pending_approvals() -> List[Approval]:
    """Get all pending approvals (for managers)"""
    db = SessionLocal()
    try:
        return db.query(Approval).filter(Approval.status == ApprovalStatus.PENDING).order_by(Approval.requested_at.asc()).all()
    finally:
        db.close()


def approve_request(
    approval_id: int,
    approved_by: int,
    it_support_email: Optional[str] = None
) -> bool:
    """Approve an approval request"""
    db = SessionLocal()
    try:
        approval = db.query(Approval).filter(Approval.id == approval_id).first()
        if not approval:
            return False

        approval.status = ApprovalStatus.APPROVED
        approval.approved_by = approved_by
        approval.approved_at = datetime.utcnow()

        # Update ticket status to IN_PROGRESS if needed
        ticket = db.query(Ticket).filter(Ticket.id == approval.ticket_id).first()
        if ticket and ticket.status == TicketStatus.NEED_APPROVAL:
            ticket.status = TicketStatus.IN_PROGRESS

        db.commit()
        log_audit_event(approved_by, "approval_approved", f"Approval={approval_id} Ticket={approval.ticket_id}")

        # Send notification
        if it_support_email:
            ticket = db.query(Ticket).filter(Ticket.id == approval.ticket_id).first()
            if ticket:
                send_approval_notification_email(it_support_email, ticket.ticket_number, True)

        return True
    except Exception as e:
        db.rollback()
        print(f"Error approving request: {str(e)}")
        return False
    finally:
        db.close()


def reject_request(
    approval_id: int,
    rejection_reason: str,
    it_support_email: Optional[str] = None
) -> bool:
    """Reject an approval request"""
    db = SessionLocal()
    try:
        approval = db.query(Approval).filter(Approval.id == approval_id).first()
        if not approval:
            return False

        approval.status = ApprovalStatus.REJECTED
        approval.rejection_reason = rejection_reason
        approval.approved_at = datetime.utcnow()

        # Optionally revert ticket status
        ticket = db.query(Ticket).filter(Ticket.id == approval.ticket_id).first()
        if ticket:
            ticket.status = TicketStatus.VERIFIED

        db.commit()
        log_audit_event(None, "approval_rejected", f"Approval={approval_id} Ticket={approval.ticket_id}")

        # Send notification
        if it_support_email:
            ticket = db.query(Ticket).filter(Ticket.id == approval.ticket_id).first()
            if ticket:
                send_approval_notification_email(it_support_email, ticket.ticket_number, False)

        return True
    except Exception as e:
        db.rollback()
        print(f"Error rejecting request: {str(e)}")
        return False
    finally:
        db.close()


def get_approval_statistics() -> dict:
    """Get approval statistics for reports"""
    db = SessionLocal()
    try:
        total = db.query(Approval).count()
        pending = db.query(Approval).filter(Approval.status == ApprovalStatus.PENDING).count()
        approved = db.query(Approval).filter(Approval.status == ApprovalStatus.APPROVED).count()
        rejected = db.query(Approval).filter(Approval.status == ApprovalStatus.REJECTED).count()

        total_amount = db.query(Approval).filter(Approval.status == ApprovalStatus.APPROVED).with_entities(db.func.sum(Approval.amount)).scalar() or 0
        avg_amount = db.query(Approval).with_entities(db.func.avg(Approval.amount)).scalar() or 0

        return {
            "total": total,
            "pending": pending,
            "approved": approved,
            "rejected": rejected,
            "total_approved_amount": total_amount,
            "avg_amount": avg_amount
        }
    finally:
        db.close()
