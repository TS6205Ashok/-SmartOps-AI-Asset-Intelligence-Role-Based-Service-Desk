"""
Ticket operations module
CRUD operations for support tickets
"""

from typing import List, Optional
from sqlalchemy import func
from service_desk.database import SessionLocal, Ticket, TicketUpdate, TicketStatus, IssueType, TicketPriority
from service_desk.utils.helpers import generate_ticket_number
from service_desk.utils.email_service import send_ticket_created_email
from service_desk.utils.helpers import log_audit_event


def create_ticket(
    employee_id: int,
    issue_type: str,
    title: str,
    description: str,
    priority: str = "medium",
    image_path: Optional[str] = None,
    employee_email: Optional[str] = None
) -> Optional[Ticket]:
    """Create a new support ticket"""
    db = SessionLocal()
    try:
        ticket_number = generate_ticket_number()

        ticket = Ticket(
            ticket_number=ticket_number,
            employee_id=employee_id,
            issue_type=IssueType(issue_type),
            title=title,
            description=description,
            priority=TicketPriority(priority),
            image_path=image_path,
            status=TicketStatus.OPEN
        )
        db.add(ticket)
        db.commit()
        db.refresh(ticket)

        # Send notification email
        if employee_email:
            send_ticket_created_email(employee_email, ticket_number, issue_type)

        log_audit_event(employee_id, "ticket_created", f"{ticket_number} | {title}")

        return ticket
    except Exception as e:
        db.rollback()
        print(f"Error creating ticket: {str(e)}")
        return None
    finally:
        db.close()


def get_ticket(ticket_id: int) -> Optional[Ticket]:
    """Get ticket by ID"""
    db = SessionLocal()
    try:
        return db.query(Ticket).filter(Ticket.id == ticket_id).first()
    finally:
        db.close()


def get_ticket_by_number(ticket_number: str) -> Optional[Ticket]:
    """Get ticket by ticket number"""
    db = SessionLocal()
    try:
        return db.query(Ticket).filter(Ticket.ticket_number == ticket_number).first()
    finally:
        db.close()


def get_employee_tickets(employee_id: int) -> List[Ticket]:
    """Get all tickets raised by an employee"""
    db = SessionLocal()
    try:
        return db.query(Ticket).filter(Ticket.employee_id == employee_id).order_by(Ticket.created_at.desc()).all()
    finally:
        db.close()


def get_assigned_tickets(assigned_to: int) -> List[Ticket]:
    """Get all tickets assigned to an IT Support person"""
    db = SessionLocal()
    try:
        return db.query(Ticket).filter(Ticket.assigned_to == assigned_to).order_by(Ticket.created_at.desc()).all()
    finally:
        db.close()


def get_all_tickets() -> List[Ticket]:
    """Get all tickets (for managers)"""
    db = SessionLocal()
    try:
        return db.query(Ticket).order_by(Ticket.created_at.desc()).all()
    finally:
        db.close()


def get_tickets_by_status(status: str) -> List[Ticket]:
    """Get tickets filtered by status"""
    db = SessionLocal()
    try:
        return db.query(Ticket).filter(Ticket.status == TicketStatus(status)).order_by(Ticket.created_at.desc()).all()
    finally:
        db.close()


def update_ticket_status(
    ticket_id: int,
    new_status: str,
    updated_by: int,
    notes: Optional[str] = None,
    parts_used: Optional[str] = None,
    work_hours: Optional[float] = None
) -> bool:
    """Update ticket status and create update record"""
    db = SessionLocal()
    try:
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            return False

        # Update ticket status
        ticket.status = TicketStatus(new_status)
        ticket.updated_at = func.now()

        # Create update record (maintenance log)
        update_record = TicketUpdate(
            ticket_id=ticket_id,
            updated_by=updated_by,
            status=TicketStatus(new_status),
            notes=notes,
            parts_used=parts_used,
            work_hours=work_hours
        )
        db.add(update_record)
        db.commit()
        log_audit_event(updated_by, "ticket_status_updated", f"{ticket.ticket_number} -> {new_status}")
        return True
    except Exception as e:
        db.rollback()
        print(f"Error updating ticket status: {str(e)}")
        return False
    finally:
        db.close()


def assign_ticket(ticket_id: int, assigned_to: int) -> bool:
    """Assign ticket to IT Support staff"""
    db = SessionLocal()
    try:
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            return False

        ticket.assigned_to = assigned_to
        db.commit()
        log_audit_event(assigned_to, "ticket_assigned", f"{ticket.ticket_number}")
        return True
    except Exception as e:
        db.rollback()
        print(f"Error assigning ticket: {str(e)}")
        return False
    finally:
        db.close()


def resolve_ticket(
    ticket_id: int,
    resolution_notes: str,
    resolved_by: int
) -> bool:
    """Mark ticket as resolved"""
    db = SessionLocal()
    try:
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            return False

        ticket.status = TicketStatus.RESOLVED
        ticket.resolution_notes = resolution_notes
        ticket.resolution_date = db.func.now()

        # Create update record
        update_record = TicketUpdate(
            ticket_id=ticket_id,
            updated_by=resolved_by,
            status=TicketStatus.RESOLVED,
            notes=resolution_notes
        )
        db.add(update_record)
        db.commit()
        log_audit_event(resolved_by, "ticket_resolved", f"{ticket.ticket_number}")
        return True
    except Exception as e:
        db.rollback()
        print(f"Error resolving ticket: {str(e)}")
        return False
    finally:
        db.close()


def close_ticket(ticket_id: int) -> bool:
    """Close resolved ticket"""
    db = SessionLocal()
    try:
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            return False

        ticket.status = TicketStatus.CLOSED
        db.commit()
        log_audit_event(ticket.employee_id, "ticket_closed", f"{ticket.ticket_number}")
        return True
    except Exception as e:
        db.rollback()
        print(f"Error closing ticket: {str(e)}")
        return False
    finally:
        db.close()


def get_ticket_updates(ticket_id: int) -> List[TicketUpdate]:
    """Get all updates/maintenance records for a ticket"""
    db = SessionLocal()
    try:
        return db.query(TicketUpdate).filter(TicketUpdate.ticket_id == ticket_id).order_by(TicketUpdate.created_at.asc()).all()
    finally:
        db.close()
