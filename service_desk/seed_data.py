"""
Sample Data Seeding Script
Creates sample users and tickets for testing
Run: python seed_data.py
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from service_desk.database import SessionLocal, init_db, User, UserRole, Ticket, TicketStatus, IssueType, TicketPriority
from service_desk.auth import hash_password
from datetime import datetime, timedelta


def seed_database():
    """Seed database with sample data"""
    
    print("Initializing database...")
    init_db()
    
    db = SessionLocal()
    
    try:
        # Check if users already exist
        if db.query(User).count() > 0:
            print("Database already contains users. Skipping seeding.")
            return
        
        print("Creating sample users...")
        
        # Sample Employee
        employee = User(
            full_name="John Doe",
            email="employee@example.com",
            password_hash=hash_password("password123"),
            role=UserRole.EMPLOYEE,
            is_verified=True,
            department="Finance",
            phone="+91-9876543210"
        )
        db.add(employee)
        
        # Sample IT Support
        it_support = User(
            full_name="Mike Johnson",
            email="it@example.com",
            password_hash=hash_password("password123"),
            role=UserRole.IT_SUPPORT,
            is_verified=True,
            department="IT",
            phone="+91-9876543211"
        )
        db.add(it_support)
        
        # Sample Manager
        manager = User(
            full_name="Sarah Wilson",
            email="manager@example.com",
            password_hash=hash_password("password123"),
            role=UserRole.MANAGER,
            is_verified=True,
            department="Management",
            phone="+91-9876543212"
        )
        db.add(manager)
        
        # Additional employees for demo
        employee2 = User(
            full_name="Alice Smith",
            email="alice@example.com",
            password_hash=hash_password("password123"),
            role=UserRole.EMPLOYEE,
            is_verified=True,
            department="HR",
            phone="+91-9876543213"
        )
        db.add(employee2)
        
        additional_it = User(
            full_name="Bob Chen",
            email="bob.it@example.com",
            password_hash=hash_password("password123"),
            role=UserRole.IT_SUPPORT,
            is_verified=True,
            department="IT",
            phone="+91-9876543214"
        )
        db.add(additional_it)
        
        db.commit()
        print("✅ Users created successfully!")
        
        # Refresh to get IDs
        db.refresh(employee)
        db.refresh(it_support)
        db.refresh(manager)
        db.refresh(employee2)
        db.refresh(additional_it)
        
        print("Creating sample tickets...")
        
        # Sample Tickets
        tickets_data = [
            {
                "ticket_number": "TKT-000001",
                "employee_id": employee.id,
                "issue_type": IssueType.SYSTEM_ISSUE,
                "title": "Laptop won't connect to WiFi",
                "description": "My laptop keeps disconnecting from the WiFi network. I've tried reconnecting multiple times but it doesn't work.",
                "status": TicketStatus.OPEN,
                "priority": TicketPriority.HIGH,
                "assigned_to": None,
            },
            {
                "ticket_number": "TKT-000002",
                "employee_id": employee.id,
                "issue_type": IssueType.PRINTER_ISSUE,
                "title": "Printer offline",
                "description": "The office printer shows as offline and not printing documents.",
                "status": TicketStatus.VERIFIED,
                "priority": TicketPriority.MEDIUM,
                "assigned_to": it_support.id,
            },
            {
                "ticket_number": "TKT-000003",
                "employee_id": employee2.id,
                "issue_type": IssueType.AC_ISSUE,
                "title": "AC is not cooling properly",
                "description": "The AC in the meeting room is not cooling. The temperature is too high.",
                "status": TicketStatus.IN_PROGRESS,
                "priority": TicketPriority.CRITICAL,
                "assigned_to": additional_it.id,
                "resolution_notes": "AC technician has been scheduled for tomorrow."
            },
            {
                "ticket_number": "TKT-000004",
                "employee_id": employee.id,
                "issue_type": IssueType.SOFTWARE_ISSUE,
                "title": "Microsoft Office not working",
                "description": "MS Office applications crash when opening. I need it urgently for my project.",
                "status": TicketStatus.RESOLVED,
                "priority": TicketPriority.HIGH,
                "assigned_to": it_support.id,
                "resolution_notes": "Reinstalled MS Office. Issue resolved.",
                "resolution_date": datetime.utcnow()
            },
            {
                "ticket_number": "TKT-000005",
                "employee_id": employee2.id,
                "issue_type": IssueType.ASSET_REQUEST,
                "title": "Request for new monitor",
                "description": "Need a second monitor for my workstation to improve productivity.",
                "status": TicketStatus.NEED_APPROVAL,
                "priority": TicketPriority.MEDIUM,
                "assigned_to": additional_it.id,
            },
            {
                "ticket_number": "TKT-000006",
                "employee_id": employee.id,
                "issue_type": IssueType.NETWORK_ISSUE,
                "title": "Slow internet connection",
                "description": "Internet is very slow on my desk. Speed tests show only 2 Mbps.",
                "status": TicketStatus.OPEN,
                "priority": TicketPriority.MEDIUM,
                "assigned_to": None,
            },
        ]
        
        for ticket_data in tickets_data:
            ticket = Ticket(**ticket_data)
            db.add(ticket)
        
        db.commit()
        print("✅ Sample tickets created successfully!")
        
        print("\n" + "="*60)
        print("SEEDING COMPLETE!")
        print("="*60)
        print("\nSample Logins:")
        print("─" * 60)
        print("👤 EMPLOYEE:")
        print("   Email: employee@example.com")
        print("   Password: password123")
        print("")
        print("🛠️ IT SUPPORT:")
        print("   Email: it@example.com")
        print("   Password: password123")
        print("")
        print("👨‍💼 MANAGER:")
        print("   Email: manager@example.com")
        print("   Password: password123")
        print("─" * 60)
        
    except Exception as e:
        db.rollback()
        print(f"❌ Error seeding database: {str(e)}")
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
