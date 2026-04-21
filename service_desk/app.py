"""
Internal Service Desk Application
Role-based ticket management and approval system
Run: streamlit run app.py
"""

import os

os.environ["PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION"] = "python"

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import os
import sys
from pathlib import Path
import os
import sys
from pathlib import Path

from service_desk.database import init_db, User, UserRole, TicketStatus, IssueType
from service_desk.auth import register_user, login_user
from service_desk.tickets import create_ticket, get_employee_tickets, get_assigned_tickets, get_all_tickets, assign_ticket
from service_desk.tickets import get_tickets_by_status, update_ticket_status, resolve_ticket, get_ticket_updates
from service_desk.approvals import create_approval_request, get_pending_approvals, approve_request, reject_request, get_approval_statistics
from service_desk.utils.helpers import (
    allowed_file, save_upload_file, format_date, format_currency,
    get_issue_type_icon, get_status_badge_color, calculate_sla_breach, truncate_text
)
from service_desk.utils.config import settings

project_root = Path(__file__).parent.parent

# Keep the repo root available so root-level shared utilities are imported by agents.
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from agents.chatbot_agent import ChatbotAgent, SERVICE_DESK_SYSTEM_PROMPT

# ════════════════════════════════════════════════════════════════════════════
# PAGE CONFIG
# ════════════════════════════════════════════════════════════════════════════

st.set_page_config(
    page_title="Service Desk - Internal Support",
    page_icon="🎫",
    layout="wide",
    initial_sidebar_state="expanded"
)

# ════════════════════════════════════════════════════════════════════════════
# CSS STYLING
# ════════════════════════════════════════════════════════════════════════════

st.markdown("""
<style>
    * { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; }
    
    .stApp { background: linear-gradient(135deg, #f5f7fa 0%, #c3cfe2 100%); }
    
    .header-card {
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 10px;
        padding: 25px;
        color: white;
        margin-bottom: 20px;
        box-shadow: 0 4px 6px rgba(0,0,0,0.1);
    }
    
    .header-card h1 { margin: 0; font-size: 2.2em; }
    .header-card p { margin: 5px 0 0 0; opacity: 0.9; }
    
    .status-badge {
        display: inline-block;
        padding: 5px 12px;
        border-radius: 20px;
        font-weight: 600;
        font-size: 0.85em;
        color: white;
    }
    
    .ticket-card {
        background: white;
        border-left: 4px solid #667eea;
        border-radius: 8px;
        padding: 15px;
        margin: 10px 0;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    
    .priority-critical { color: #dc3545; font-weight: bold; }
    .priority-high { color: #ff6b6b; font-weight: bold; }
    .priority-medium { color: #ffc107; font-weight: bold; }
    .priority-low { color: #28a745; font-weight: bold; }
    
    .metric-card {
        background: white;
        border-radius: 10px;
        padding: 20px;
        text-align: center;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
    }
    
    .metric-value { font-size: 2.5em; font-weight: bold; color: #667eea; }
    .metric-label { color: #666; font-size: 0.9em; margin-top: 5px; }
    
    .chat-user {
        background: #e3f2fd;
        border-radius: 10px;
        padding: 10px 15px;
        margin: 5px 0;
        text-align: left;
        border-left: 4px solid #2196f3;
    }
    
    .chat-ai {
        background: #f3e5f5;
        border-radius: 10px;
        padding: 10px 15px;
        margin: 5px 0;
        text-align: left;
        border-left: 4px solid #9c27b0;
    }
</style>
""", unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════════════════════
# UTILITY FUNCTIONS
# ════════════════════════════════════════════════════════════════════════════

def render_header(title: str, subtitle: str = ""):
    """Render a consistent header with title and optional subtitle"""
    st.markdown(f"""
    <div class="header-card">
        <h1>{title}</h1>
        {f'<p>{subtitle}</p>' if subtitle else ''}
    </div>
    """, unsafe_allow_html=True)

# ════════════════════════════════════════════════════════════════════════════
# SESSION STATE INITIALIZATION
# ════════════════════════════════════════════════════════════════════════════

if "authenticated" not in st.session_state:
    st.session_state.authenticated = False
    st.session_state.user = None
    st.session_state.current_page = "Login"

# AI Chatbot Session State
if "chatbot" not in st.session_state:
    st.session_state.chatbot = None
    st.session_state.chat_history = []
    st.session_state.ticket_context = None
    st.session_state.pending_query = ""


# ════════════════════════════════════════════════════════════════════════════
# LOGIN & REGISTRATION PAGES
# ════════════════════════════════════════════════════════════════════════════

def page_login():
    """Login and registration page without OTP verification."""
    col1, col2, col3 = st.columns([1, 2, 1])

    with col2:
        st.markdown("""
        <div class="header-card">
            <h1 style="text-align: center;">Service Desk</h1>
            <p style="text-align: center; margin-top: 10px;">Internal Support & Maintenance Management</p>
        </div>
        """, unsafe_allow_html=True)

        tab1, tab2 = st.tabs(["Login", "Register"])

        with tab1:
            st.subheader("Login to Your Account")
            with st.form("login_form"):
                email = st.text_input("Email", placeholder="your@email.com")
                password = st.text_input("Password", type="password", placeholder="********")
                submitted = st.form_submit_button("Sign In", use_container_width=True, type="primary")

                if submitted:
                    success, user, message = login_user(email, password)
                    if success:
                        st.session_state.authenticated = True
                        st.session_state.user = user
                        st.success(f"Welcome, {user.full_name}!")
                        st.rerun()
                    else:
                        st.error(message)

        with tab2:
            st.subheader("Create New Account")
            with st.form("register_form"):
                full_name = st.text_input("Full Name", placeholder="John Doe")
                email = st.text_input("Email", placeholder="john@email.com")
                password = st.text_input("Password", type="password", placeholder="********")
                confirm_pwd = st.text_input("Confirm Password", type="password", placeholder="********")
                role = st.selectbox("Role", ["Employee", "IT Support", "Manager"])
                submitted = st.form_submit_button("Register", use_container_width=True, type="primary")

                if submitted:
                    if password != confirm_pwd:
                        st.error("Passwords do not match!")
                    elif len(password) < 6:
                        st.error("Password must be at least 6 characters!")
                    else:
                        role_map = {"Employee": "employee", "IT Support": "it_support", "Manager": "manager"}
                        success, message = register_user(full_name, email, password, role_map[role])
                        if success:
                            st.success(message)
                            st.info("You can login now with your email and password.")
                        else:
                            st.error(message)

# ════════════════════════════════════════════════════════════════════════════
# EMPLOYEE DASHBOARD
# ════════════════════════════════════════════════════════════════════════════

def page_employee_dashboard():
    """Employee dashboard - raise tickets and track status"""
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.markdown(f"### 👤 Welcome, {st.session_state.user.full_name}!")
    with col3:
        if st.button("🚪 Logout", key="logout_emp"):
            st.session_state.authenticated = False
            st.session_state.user = None
            st.rerun()
    
    tab1, tab2 = st.tabs(["Create New Ticket", "My Tickets"])
    
    # ── CREATE TICKET TAB ──
    with tab1:
        st.markdown('<div class="header-card"><h3 style="margin:0;">📝 Raise a Support Ticket</h3></div>', unsafe_allow_html=True)
        
        with st.form("new_ticket_form"):
            col1, col2 = st.columns(2)
            
            with col1:
                issue_type = st.selectbox("Issue Type", [
                    "System Issue",
                    "Printer Issue",
                    "AC Issue",
                    "Network Issue",
                    "Machine Breakdown",
                    "Software Issue",
                    "Maintenance Request",
                    "Other"
                ])
                priority = st.selectbox("Priority", ["Low", "Medium", "High", "Critical"])
            
            with col2:
                title = st.text_input("Ticket Title", placeholder="Brief description of issue")
            
            description = st.text_area("Detailed Description", placeholder="Provide detailed information about the issue", height=150)
            
            col1, col2 = st.columns(2)
            with col1:
                uploaded_file = st.file_uploader("Attach Image/Document", type=["jpg", "jpeg", "png", "pdf"])
            
            submitted = st.form_submit_button("🎫 Create Ticket", use_container_width=True, type="primary")
            
            if submitted:
                if not title or not description:
                    st.error("Please fill in all required fields")
                else:
                    issue_type_map = {
                        "System Issue": "system_issue",
                        "Printer Issue": "printer_issue",
                        "AC Issue": "ac_issue",
                        "Network Issue": "network_issue",
                        "Machine Breakdown": "machine_breakdown",
                        "Software Issue": "software_issue",
                        "Maintenance Request": "asset_request",
                        "Other": "other"
                    }
                    priority_map = {"Low": "low", "Medium": "medium", "High": "high", "Critical": "critical"}
                    
                    image_path = None
                    if uploaded_file:
                        image_path = save_upload_file(uploaded_file)
                    
                    ticket = create_ticket(
                        employee_id=st.session_state.user.id,
                        issue_type=issue_type_map[issue_type],
                        title=title,
                        description=description,
                        priority=priority_map[priority],
                        image_path=image_path,
                        employee_email=st.session_state.user.email
                    )
                    
                    if ticket:
                        st.success(f"✅ Ticket {ticket.ticket_number} created successfully!")
                        st.balloons()
                    else:
                        st.error("Failed to create ticket. Please try again.")
    
    # ── MY TICKETS TAB ──
    with tab2:
        st.markdown('<div class="header-card"><h3 style="margin:0;">📋 Your Support Tickets</h3></div>', unsafe_allow_html=True)
        
        tickets = get_employee_tickets(st.session_state.user.id)
        
        if not tickets:
            st.info("You haven't raised any tickets yet.")
        else:
            # Metrics
            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value">{len(tickets)}</div>
                    <div class="metric-label">Total Tickets</div>
                </div>
                """, unsafe_allow_html=True)
            
            open_count = len([t for t in tickets if t.status == TicketStatus.OPEN])
            with col2:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value" style="color: #ff6b6b;">{open_count}</div>
                    <div class="metric-label">Open</div>
                </div>
                """, unsafe_allow_html=True)
            
            resolved_count = len([t for t in tickets if t.status == TicketStatus.RESOLVED])
            with col3:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value" style="color: #28a745;">{resolved_count}</div>
                    <div class="metric-label">Resolved</div>
                </div>
                """, unsafe_allow_html=True)
            
            closed_count = len([t for t in tickets if t.status == TicketStatus.CLOSED])
            with col4:
                st.markdown(f"""
                <div class="metric-card">
                    <div class="metric-value" style="color: #6c757d;">{closed_count}</div>
                    <div class="metric-label">Closed</div>
                </div>
                """, unsafe_allow_html=True)
            
            st.divider()
            
            # Filter
            status_filter = st.multiselect("Filter by Status", [s.value for s in TicketStatus], default=[s.value for s in TicketStatus])
            
            for ticket in tickets:
                if ticket.status.value not in status_filter:
                    continue
                
                with st.expander(f"{get_issue_type_icon(ticket.issue_type.value)} {ticket.ticket_number} - {ticket.title} ({ticket.status.value.replace('_', ' ').title()})", expanded=False):
                    col1, col2, col3 = st.columns([2, 1, 1])
                    
                    with col1:
                        st.markdown(f"**Description:** {ticket.description[:200]}")
                        if ticket.resolution_notes:
                            st.markdown(f"**Resolution:** {ticket.resolution_notes}")
                    
                    with col2:
                        st.markdown(f"**Priority:** <span class='priority-{ticket.priority.value}'>{ticket.priority.value.upper()}</span>", unsafe_allow_html=True)
                    
                    with col3:
                        status_color = get_status_badge_color(ticket.status.value)
                        st.markdown(f"<span class='status-badge' style='background-color: {status_color};'>{ticket.status.value.replace('_', ' ').upper()}</span>", unsafe_allow_html=True)
                    
                    st.caption(f"Created: {format_date(ticket.created_at)} | Updated: {format_date(ticket.updated_at)}")
                    
                    # Show updates
                    updates = get_ticket_updates(ticket.id)
                    if updates:
                        st.markdown("**Status Updates:**")
                        for update in updates:
                            st.caption(f"• {format_date(update.created_at)}: Status changed to **{update.status.value.replace('_', ' ').title()}**")
                            if update.notes:
                                st.caption(f"  Notes: {update.notes}")


# ════════════════════════════════════════════════════════════════════════════
# IT SUPPORT DASHBOARD
# ════════════════════════════════════════════════════════════════════════════

def page_it_dashboard():
    """IT Support dashboard - verify and work on tickets"""
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.markdown(f"### 🛠️ IT Support Dashboard - {st.session_state.user.full_name}")
    with col3:
        if st.button("🚪 Logout", key="logout_it"):
            st.session_state.authenticated = False
            st.session_state.user = None
            st.rerun()
    
    # Metrics
    all_tickets = get_all_tickets()
    open_tickets = [t for t in all_tickets if t.status == TicketStatus.OPEN]
    assigned = get_assigned_tickets(st.session_state.user.id)
    in_progress = [t for t in assigned if t.status == TicketStatus.IN_PROGRESS]
    
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value">{len(open_tickets)}</div>
            <div class="metric-label">Open Tickets</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col2:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value">{len(assigned)}</div>
            <div class="metric-label">Assigned to Me</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col3:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value">{len(in_progress)}</div>
            <div class="metric-label">In Progress</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col4:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value">{len([t for t in all_tickets if t.status == TicketStatus.RESOLVED])}</div>
            <div class="metric-label">Resolved Today</div>
        </div>
        """, unsafe_allow_html=True)
    
    st.divider()
    
    tab1, tab2, tab3 = st.tabs(["Verify Tickets", "My Assigned Work", "Create Approval"])
    
    # ── VERIFY TICKETS TAB ──
    with tab1:
        st.markdown('<div class="header-card"><h3 style="margin:0;">✅ Verify & Process Tickets</h3></div>', unsafe_allow_html=True)
        
        tickets_to_verify = [t for t in all_tickets if t.status == TicketStatus.OPEN]
        
        if not tickets_to_verify:
            st.info("No open tickets to verify")
        else:
            for ticket in tickets_to_verify:
                with st.expander(f"{get_issue_type_icon(ticket.issue_type.value)} {ticket.ticket_number} - {ticket.title}", expanded=False):
                    col1, col2 = st.columns([3, 1])
                    
                    with col1:
                        st.markdown(f"**Employee:** {ticket.employee.full_name} ({ticket.employee.email})")
                        st.markdown(f"**Issue Type:** {ticket.issue_type.value.replace('_', ' ').title()}")
                        st.markdown(f"**Description:** {ticket.description}")
                        st.caption(f"Reported: {format_date(ticket.created_at)}")
                    
                    with col2:
                        priority_color_map = {"low": "#28a745", "medium": "#ffc107", "high": "#ff6b6b", "critical": "#dc3545"}
                        st.markdown(f"<span class='status-badge' style='background-color: {priority_color_map[ticket.priority.value]};'>{ticket.priority.value.upper()}</span>", unsafe_allow_html=True)
                    
                    st.divider()
                    
                    # Actions
                    col1, col2 = st.columns(2)
                    with col1:
                        if st.button(f"✅ Verify & Assign to Me", key=f"assign_{ticket.id}"):
                            assign_ticket(ticket.id, st.session_state.user.id)
                            update_ticket_status(ticket.id, "verified", st.session_state.user.id, "Ticket verified and assigned to IT Support")
                            st.success("Ticket verified and assigned!")
                            st.rerun()
                    
                    with col2:
                        if st.button(f"❌ Reject", key=f"reject_{ticket.id}"):
                            update_ticket_status(ticket.id, "rejected", st.session_state.user.id, "Ticket rejected - invalid or duplicate")
                            st.info("Ticket rejected")
                            st.rerun()
    
    # ── MY ASSIGNED WORK TAB ──
    with tab2:
        st.markdown('<div class="header-card"><h3 style="margin:0;">🔧 My Assigned Tickets</h3></div>', unsafe_allow_html=True)
        
        if not assigned:
            st.info("No tickets assigned to you")
        else:
            for ticket in assigned:
                with st.expander(f"{get_issue_type_icon(ticket.issue_type.value)} {ticket.ticket_number} - {ticket.title} ({ticket.status.value.replace('_', ' ').title()})", expanded=False):
                    col1, col2 = st.columns([3, 1])
                    
                    with col1:
                        st.markdown(f"**Employee:** {ticket.employee.full_name}")
                        st.markdown(f"**Issue:** {ticket.description[:150]}")
                    
                    with col2:
                        status_color = get_status_badge_color(ticket.status.value)
                        st.markdown(f"<span class='status-badge' style='background-color: {status_color};'>{ticket.status.value.replace('_', ' ').upper()}</span>", unsafe_allow_html=True)
                    
                    st.divider()
                    
                    # Update form
                    with st.form(f"update_{ticket.id}"):
                        new_status = st.selectbox("Update Status", [s.value for s in TicketStatus], key=f"status_{ticket.id}")
                        notes = st.text_area("Work Notes", placeholder="What did you do?", key=f"notes_{ticket.id}")
                        work_hours = st.number_input("Work Hours", min_value=0.5, step=0.5, key=f"hours_{ticket.id}")
                        
                        if st.form_submit_button("Update Status", use_container_width=True):
                            update_ticket_status(
                                ticket.id,
                                new_status,
                                st.session_state.user.id,
                                notes=notes,
                                work_hours=work_hours
                            )
                            st.success("Status updated!")
                            st.rerun()
    
    # ── CREATE APPROVAL TAB ──
    with tab3:
        st.markdown('<div class="header-card"><h3 style="margin:0;">💰 Request Manager Approval</h3></div>', unsafe_allow_html=True)
        
        tickets_needing_approval = [t for t in assigned if t.status not in [TicketStatus.RESOLVED, TicketStatus.CLOSED]]
        
        if not tickets_needing_approval:
            st.info("No tickets available for approval request")
        else:
            with st.form("approval_form"):
                ticket_id = st.selectbox(
                    "Select Ticket",
                    options=[t.id for t in tickets_needing_approval],
                    format_func=lambda x: next(t.ticket_number for t in tickets_needing_approval if t.id == x)
                )
                amount = st.number_input("Repair/Service Cost ($)", min_value=0.01, step=0.01)
                reason = st.text_area("Reason for Approval", placeholder="e.g., Parts needed, external service required")
                
                if st.form_submit_button("Submit for Approval", use_container_width=True, type="primary"):
                    if not reason:
                        st.error("Please provide a reason")
                    else:
                        # Get manager email
                        from database import SessionLocal
                        db = SessionLocal()
                        manager = db.query(User).filter(User.role == UserRole.MANAGER).first()
                        db.close()
                        
                        approval = create_approval_request(
                            ticket_id=ticket_id,
                            requested_by=st.session_state.user.id,
                            amount=amount,
                            reason=reason,
                            manager_email=manager.email if manager else None
                        )
                        
                        if approval:
                            update_ticket_status(ticket_id, "need_approval", st.session_state.user.id, "Awaiting manager approval")
                            st.success("Approval request submitted!")
                            st.rerun()
                        else:
                            st.error("Failed to create approval request")


# ════════════════════════════════════════════════════════════════════════════
# MANAGER DASHBOARD
# ════════════════════════════════════════════════════════════════════════════

def page_manager_dashboard():
    """Manager dashboard - approve requests and view analytics"""
    col1, col2, col3 = st.columns([2, 1, 1])
    with col1:
        st.markdown(f"### 👨‍💼 Manager Dashboard - {st.session_state.user.full_name}")
    with col3:
        if st.button("🚪 Logout", key="logout_mgr"):
            st.session_state.authenticated = False
            st.session_state.user = None
            st.rerun()
    
    all_tickets = get_all_tickets()
    pending_approvals = get_pending_approvals()
    stats = get_approval_statistics()
    
    # Metrics
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value">{len(all_tickets)}</div>
            <div class="metric-label">Total Tickets</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col2:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value" style="color: #ff6b6b;">{stats['pending']}</div>
            <div class="metric-label">Pending Approvals</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col3:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value" style="color: #28a745;">{stats['approved']}</div>
            <div class="metric-label">Approved</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col4:
        st.markdown(f"""
        <div class="metric-card">
            <div class="metric-value">{format_currency(stats['total_approved_amount'])}</div>
            <div class="metric-label">Total Approved Amount</div>
        </div>
        """, unsafe_allow_html=True)
    
    st.divider()
    
    tab1, tab2, tab3 = st.tabs(["Pending Approvals", "All Tickets", "Analytics & Reports"])
    
    # ── PENDING APPROVALS TAB ──
    with tab1:
        st.markdown('<div class="header-card"><h3 style="margin:0;">⏳ Pending Approval Requests</h3></div>', unsafe_allow_html=True)
        
        if not pending_approvals:
            st.success("✅ No pending approvals!")
        else:
            for approval in pending_approvals:
                with st.expander(f"APR-{approval.id} - {approval.ticket.ticket_number} - {format_currency(approval.amount)}", expanded=True):
                    col1, col2 = st.columns([3, 1])
                    
                    with col1:
                        st.markdown(f"**Ticket:** {approval.ticket.ticket_number}")
                        st.markdown(f"**Issue:** {approval.ticket.title}")
                        st.markdown(f"**Requested By:** {approval.requested_by_user.full_name}")
                        st.markdown(f"**Amount:** {format_currency(approval.amount)}")
                        st.markdown(f"**Reason:** {approval.reason}")
                    
                    with col2:
                        st.markdown(f"<span class='status-badge' style='background-color: #ffc107;'>PENDING</span>", unsafe_allow_html=True)
                    
                    st.divider()
                    
                    # Approval actions
                    col1, col2, col3 = st.columns(3)
                    
                    with col1:
                        if st.button(f"✅ Approve", key=f"approve_{approval.id}"):
                            approve_request(
                                approval.id,
                                st.session_state.user.id,
                                approval.requested_by_user.email
                            )
                            st.success("Request approved!")
                            st.rerun()
                    
                    with col2:
                        rejection_reason = st.text_input(f"Rejection reason", key=f"reject_reason_{approval.id}")
                        if st.button(f"❌ Reject", key=f"reject_{approval.id}"):
                            if not rejection_reason:
                                st.error("Please provide a rejection reason")
                            else:
                                reject_request(
                                    approval.id,
                                    rejection_reason,
                                    approval.requested_by_user.email
                                )
                                st.info("Request rejected!")
                                st.rerun()
    
    # ── ALL TICKETS TAB ──
    with tab2:
        st.markdown('<div class="header-card"><h3 style="margin:0;">📋 All Support Tickets</h3></div>', unsafe_allow_html=True)
        
        # Filters
        col1, col2, col3 = st.columns(3)
        with col1:
            status_filter = st.multiselect("Filter by Status", [s.value for s in TicketStatus], key="status_filter_mgr")
        with col2:
            priority_filter = st.multiselect("Filter by Priority", ["low", "medium", "high", "critical"], key="priority_filter_mgr")
        
        # Display tickets
        filtered_tickets = [
            t for t in all_tickets
            if (not status_filter or t.status.value in status_filter)
            and (not priority_filter or t.priority.value in priority_filter)
        ]
        
        if not filtered_tickets:
            st.info("No tickets match the selected filters")
        else:
            # Table view
            ticket_data = []
            for t in filtered_tickets:
                ticket_data.append({
                    "Ticket #": t.ticket_number,
                    "Employee": t.employee.full_name,
                    "Issue": truncate_text(t.title, 40),
                    "Priority": t.priority.value.upper(),
                    "Status": t.status.value.replace("_", " ").title(),
                    "Created": format_date(t.created_at),
                    "SLA Breach": "⚠️" if calculate_sla_breach(t.created_at, t.status.value) else "✅"
                })
            
            st.dataframe(pd.DataFrame(ticket_data), use_container_width=True)
    
    # ── ANALYTICS TAB ──
    with tab3:
        st.markdown('<div class="header-card"><h3 style="margin:0;">📊 Analytics & Reports</h3></div>', unsafe_allow_html=True)
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Ticket Status Distribution")
            status_counts = {}
            for status in TicketStatus:
                count = len([t for t in all_tickets if t.status == status])
                if count > 0:
                    status_counts[status.value] = count
            
            if status_counts:
                st.bar_chart(pd.DataFrame({"Status": list(status_counts.keys()), "Count": list(status_counts.values())}).set_index("Status"))
        
        with col2:
            st.subheader("Priority Distribution")
            priority_counts = {}
            for ticket in all_tickets:
                priority = ticket.priority.value
                priority_counts[priority] = priority_counts.get(priority, 0) + 1
            
            if priority_counts:
                st.bar_chart(pd.DataFrame({"Priority": list(priority_counts.keys()), "Count": list(priority_counts.values())}).set_index("Priority"))
        
        st.divider()
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Approval Statistics")
            st.metric("Total Requests", stats["total"])
            st.metric("Pending", stats["pending"])
            st.metric("Approved", stats["approved"])
            st.metric("Rejected", stats["rejected"])
        
        with col2:
            st.subheader("Cost Analysis")
            st.metric("Total Approved Cost", format_currency(stats["total_approved_amount"]))
            st.metric("Average Request Amount", format_currency(stats["avg_amount"]))
        
        st.divider()
        
        st.subheader("Issue Type Breakdown")
        issue_counts = {}
        for ticket in all_tickets:
            issue = ticket.issue_type.value
            issue_counts[issue] = issue_counts.get(issue, 0) + 1
        
        if issue_counts:
            st.bar_chart(pd.DataFrame({"Issue Type": list(issue_counts.keys()), "Count": list(issue_counts.values())}).set_index("Issue Type"))


# ════════════════════════════════════════════════════════════════════════════
def page_analytics():
    """Manager analytics view for operational reporting."""
    render_header("📊 Analytics & Reports", "Operational KPIs, ticket trends, and cost visibility")

    all_tickets = get_all_tickets()
    stats = get_approval_statistics()

    total_tickets = len(all_tickets)
    open_count = len([t for t in all_tickets if t.status in [TicketStatus.OPEN, TicketStatus.VERIFIED, TicketStatus.IN_PROGRESS, TicketStatus.WAITING_PARTS, TicketStatus.NEED_APPROVAL]])
    closed_count = len([t for t in all_tickets if t.status in [TicketStatus.RESOLVED, TicketStatus.CLOSED, TicketStatus.REJECTED]])
    resolved_hours = [(t.resolution_date - t.created_at).total_seconds() / 3600 for t in all_tickets if t.resolution_date and t.created_at]
    avg_resolution_hours = sum(resolved_hours) / len(resolved_hours) if resolved_hours else 0.0

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric("Total Tickets", total_tickets)
    with col2:
        st.metric("Open Tickets", open_count)
    with col3:
        st.metric("Closed / Resolved", closed_count)
    with col4:
        st.metric("Avg Resolution", f"{avg_resolution_hours:.1f} hrs")

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Ticket Status Distribution")
        status_counts = {}
        for status in TicketStatus:
            count = len([t for t in all_tickets if t.status == status])
            if count > 0:
                status_counts[status.value] = count
        if status_counts:
            st.bar_chart(pd.DataFrame({"Status": list(status_counts.keys()), "Count": list(status_counts.values())}).set_index("Status"))

    with col2:
        st.subheader("Priority Distribution")
        priority_counts = {}
        for ticket in all_tickets:
            priority = ticket.priority.value
            priority_counts[priority] = priority_counts.get(priority, 0) + 1
        if priority_counts:
            st.bar_chart(pd.DataFrame({"Priority": list(priority_counts.keys()), "Count": list(priority_counts.values())}).set_index("Priority"))

    st.divider()

    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Approval KPIs")
        st.metric("Total Requests", stats["total"])
        st.metric("Pending", stats["pending"])
        st.metric("Approved", stats["approved"])
        st.metric("Rejected", stats["rejected"])

    with col2:
        st.subheader("Cost KPIs")
        st.metric("Total Approved Cost", format_currency(stats["total_approved_amount"]))
        st.metric("Average Request Amount", format_currency(stats["avg_amount"]))

    st.divider()

    st.subheader("Issue Type Breakdown")
    issue_counts = {}
    for ticket in all_tickets:
        issue = ticket.issue_type.value
        issue_counts[issue] = issue_counts.get(issue, 0) + 1
    if issue_counts:
        st.bar_chart(pd.DataFrame({"Issue Type": list(issue_counts.keys()), "Count": list(issue_counts.values())}).set_index("Issue Type"))

    st.subheader("Department Workload")
    department_counts = {}
    for ticket in all_tickets:
        department = ticket.employee.department if ticket.employee and ticket.employee.department else "Unknown"
        department_counts[department] = department_counts.get(department, 0) + 1
    if department_counts:
        st.bar_chart(pd.DataFrame({"Department": list(department_counts.keys()), "Count": list(department_counts.values())}).set_index("Department"))


# AI CHATBOT PAGE
# ════════════════════════════════════════════════════════════════════════════

def page_ai_chatbot():
    """AI-powered chatbot for ticket assistance and analysis"""
    render_header("🤖 AI Assistant", "Get intelligent help with tickets, analysis, and recommendations")

    if not settings.active_llm_key:
        st.error("❌ No LLM API key configured. Please set GEMINI_API_KEY or OLLAMA_API_KEY in Settings.")
        return

    # Initialize chatbot if not done
    if st.session_state.chatbot is None:
        st.session_state.chatbot = ChatbotAgent(system_prompt=SERVICE_DESK_SYSTEM_PROMPT)
        # Load ticket context for AI assistance
        try:
            from database.db import SessionLocal
            db = SessionLocal()
            tickets = db.query(Ticket).all()
            ticket_df = pd.DataFrame([{
                'ticket_id': t.ticket_number,
                'ticket_title': t.title,
                'asset_name': t.title,
                'category': t.issue_type.value,
                'status': t.status.value,
                'priority': t.priority.value,
                'description': t.description,
                'created_at': t.created_at,
                'employee': t.employee.full_name if t.employee else 'Unknown'
            } for t in tickets])
            # For service desk, use ticket_df as predictions_df (adapt the agent)
            st.session_state.chatbot.load_context(ticket_df)
            db.close()
        except Exception as e:
            st.warning(f"Could not load ticket context: {e}")
            # Load empty context
            st.session_state.chatbot.load_context(pd.DataFrame())

    # Chat interface
    st.markdown('<div class="section-header">💬 AI Chat</div>', unsafe_allow_html=True)

    # Example prompts
    st.markdown("**Quick Start:**")
    col1, col2, col3 = st.columns(3)
    with col1:
        if st.button("📊 Analyze ticket trends", use_container_width=True):
            st.session_state.pending_query = "Analyze the current ticket trends and provide insights"
    with col2:
        if st.button("🚨 Show urgent tickets", use_container_width=True):
            st.session_state.pending_query = "Which tickets need immediate attention?"
    with col3:
        if st.button("📈 Generate recommendations", use_container_width=True):
            st.session_state.pending_query = "What recommendations do you have for improving our service desk?"

    # Chat history
    chat_container = st.container(height=400)
    with chat_container:
        for msg in st.session_state.chat_history:
            if msg['role'] == 'user':
                st.markdown(f'<div class="chat-user">🧑 {msg["content"]}</div>', unsafe_allow_html=True)
            else:
                st.markdown(f'<div class="chat-ai">🤖 {msg["content"]}</div>', unsafe_allow_html=True)

    # Input
    with st.form("chat_form", clear_on_submit=True):
        user_input = st.text_input("Ask the AI assistant...", 
                                   value=st.session_state.pending_query,
                                   placeholder="How can I help with your tickets?")
        submitted = st.form_submit_button("Send", type="primary")

    if submitted and user_input.strip():
        # Add user message
        st.session_state.chat_history.append({"role": "user", "content": user_input.strip()})

        # Get AI response
        with st.spinner("🤖 Thinking..."):
            try:
                response, updated_history = st.session_state.chatbot.chat(user_input.strip(), st.session_state.chat_history)
                st.session_state.chat_history = updated_history
            except Exception as e:
                response = f"❌ Error: {str(e)}"
                st.session_state.chat_history.append({"role": "assistant", "content": response})

        st.session_state.pending_query = ""  # Clear pending query
        st.rerun()

    # Clear chat
    if st.session_state.chat_history and st.button("🗑️ Clear Chat"):
        st.session_state.chat_history = []
        st.rerun()


def page_asset_prediction():
    """Asset prediction and analysis page for IT staff"""
    render_header("🔮 Asset Prediction", "Upload asset data and run AI-powered failure risk analysis")

    if not settings.active_llm_key:
        st.error("❌ No LLM API key configured. Please set GEMINI_API_KEY in Settings.")
        return

    # Initialize session state for prediction
    if "prediction_results" not in st.session_state:
        st.session_state.prediction_results = None
    if "uploaded_df" not in st.session_state:
        st.session_state.uploaded_df = None

    st.markdown("### 📤 Upload Asset Data")
    st.markdown("Upload an Excel or CSV file containing asset information for prediction analysis.")

    # File upload
    uploaded_file = st.file_uploader(
        "Choose an Excel or CSV file",
        type=["xlsx", "xls", "csv"],
        help="Upload asset data in Excel (.xlsx, .xls) or CSV format"
    )

    if uploaded_file is not None:
        try:
            # Load the file
            if uploaded_file.name.endswith('.csv'):
                df = pd.read_csv(uploaded_file)
            else:
                df = pd.read_excel(uploaded_file)

            st.session_state.uploaded_df = df

            st.success(f"✅ File uploaded successfully! Loaded {len(df)} records.")

            # Show preview
            st.markdown("### 📊 Data Preview")
            st.dataframe(df.head(10), use_container_width=True)

            # Show basic stats
            col1, col2, col3 = st.columns(3)
            with col1:
                st.metric("Total Assets", len(df))
            with col2:
                st.metric("Columns", len(df.columns))
            with col3:
                st.metric("Data Types", len(df.dtypes.unique()))

        except Exception as e:
            st.error(f"❌ Error loading file: {str(e)}")
            return

    # Run prediction button
    if st.session_state.uploaded_df is not None and st.button("🚀 Run Prediction Analysis", type="primary", use_container_width=True):
        with st.spinner("🔄 Running AI-powered analysis... This may take a few minutes."):
            try:
                # Import prediction pipeline
                from graph.workflow import run_pipeline

                # Run the pipeline
                results = run_pipeline(
                    file_input=st.session_state.uploaded_df,
                    filename=uploaded_file.name if uploaded_file else "uploaded_data",
                    run_research=True,
                    run_reporting=True
                )

                st.session_state.prediction_results = results
                st.success("✅ Analysis complete!")

            except Exception as e:
                st.error(f"❌ Error during analysis: {str(e)}")
                st.exception(e)
                return

    # Display results
    if st.session_state.prediction_results:
        results = st.session_state.prediction_results

        # Summary metrics
        st.markdown("### 📈 Prediction Summary")
        if 'predictions_df' in results and results['predictions_df'] is not None:
            pred_df = results['predictions_df']
            total_assets = len(pred_df)
            # Assuming failure_risk column exists
            if 'failure_risk' in pred_df.columns:
                high_risk = len(pred_df[pred_df['failure_risk'] == 'High'])
                critical = len(pred_df[pred_df['failure_risk'] == 'Critical'])
            else:
                high_risk = 0
                critical = 0

            col1, col2, col3, col4 = st.columns(4)
            with col1:
                st.metric("Total Assets", total_assets)
            with col2:
                st.metric("High Risk", high_risk, delta=f"{high_risk/total_assets*100:.1f}%" if total_assets > 0 else "0%")
            with col3:
                st.metric("Critical", critical, delta=f"{critical/total_assets*100:.1f}%" if total_assets > 0 else "0%")
            with col4:
                st.metric("Healthy", total_assets - high_risk - critical)

        # Predictions table
        if 'predictions_df' in results and results['predictions_df'] is not None:
            st.markdown("### 🔍 Detailed Predictions")
            pred_df = results['predictions_df']

            # Filter options
            col1, col2 = st.columns(2)
            with col1:
                risk_filter = st.multiselect(
                    "Filter by Risk Level",
                    options=['Low', 'Medium', 'High', 'Critical'],
                    default=['High', 'Critical']
                )
            with col2:
                sort_by = st.selectbox("Sort by", ['failure_probability', 'health_score', 'asset_name'])

            # Apply filters
            if risk_filter:
                filtered_df = pred_df[pred_df['failure_risk'].isin(risk_filter)]
            else:
                filtered_df = pred_df

            # Sort
            if sort_by == 'failure_probability':
                filtered_df = filtered_df.sort_values('failure_probability', ascending=False)
            elif sort_by == 'health_score':
                filtered_df = filtered_df.sort_values('health_score', ascending=True)
            else:
                filtered_df = filtered_df.sort_values(sort_by)

            # Display
            st.dataframe(filtered_df, use_container_width=True)

        # AI Insights
        st.markdown("### 🤖 AI Insights & Recommendations")

        if 'llm_fleet_summary' in results and results['llm_fleet_summary']:
            st.markdown("#### 📊 Fleet Summary")
            st.write(results['llm_fleet_summary'])

        if 'recommendations' in results and results['recommendations']:
            st.markdown("#### 💡 Recommendations")
            for rec in results['recommendations']:
                if isinstance(rec, dict) and 'text' in rec:
                    st.markdown(f"- {rec['text']}")
                else:
                    st.markdown(f"- {rec}")

        if 'llm_patterns' in results and results['llm_patterns']:
            st.markdown("#### 🔍 Detected Patterns")
            st.write(results['llm_patterns'])

        if 'asset_explanations' in results and results['asset_explanations']:
            st.markdown("#### ⚠️ Critical Asset Explanations")
            for asset_id, explanation in results['asset_explanations'].items():
                st.markdown(f"**{asset_id}:** {explanation}")

        # Reports
        if 'report_paths' in results and results['report_paths']:
            st.markdown("### 📄 Generated Reports")
            report_paths = results['report_paths']

            if 'excel' in report_paths:
                st.markdown(f"📊 [Download Excel Report]({report_paths['excel']})")

            if 'csv' in report_paths:
                st.markdown(f"📄 [Download CSV Report]({report_paths['csv']})")

            if 'pdf' in report_paths:
                st.markdown(f"📕 [Download PDF Report]({report_paths['pdf']})")

    # Clear results
    if st.session_state.prediction_results and st.button("🗑️ Clear Results"):
        st.session_state.prediction_results = None
        st.session_state.uploaded_df = None
        st.rerun()


# ════════════════════════════════════════════════════════════════════════════
# MAIN APP
# ════════════════════════════════════════════════════════════════════════════

def main():
    """Main application router"""
    
    # Initialize database on first run
    try:
        init_db()
    except:
        pass
    
    # Route based on authentication state
    if not st.session_state.authenticated:
        page_login()
    else:
        # Sidebar navigation
        with st.sidebar:
            st.markdown("### 🎫 Service Desk")
            st.markdown(f"**Welcome, {st.session_state.user.full_name}**")
            
            # Role-based navigation
            pages = []
            if st.session_state.user.role == UserRole.EMPLOYEE:
                pages = ["Dashboard", "AI Assistant"]
            elif st.session_state.user.role == UserRole.IT_SUPPORT:
                pages = ["Dashboard", "Asset Prediction", "AI Assistant"]
            elif st.session_state.user.role == UserRole.MANAGER:
                pages = ["Dashboard", "Asset Prediction", "Analytics", "AI Assistant"]
            
            selected_page = st.radio("Navigation", pages, label_visibility="collapsed")
            
            if st.button("🚪 Logout"):
                st.session_state.authenticated = False
                st.session_state.user = None
                st.rerun()
        
        # Route to selected page
        if selected_page == "Dashboard":
            if st.session_state.user.role == UserRole.EMPLOYEE:
                page_employee_dashboard()
            elif st.session_state.user.role == UserRole.IT_SUPPORT:
                page_it_dashboard()
            elif st.session_state.user.role == UserRole.MANAGER:
                page_manager_dashboard()
        elif selected_page == "Asset Prediction":
            page_asset_prediction()
        elif selected_page == "Analytics":
            page_analytics()
        elif selected_page == "AI Assistant":
            page_ai_chatbot()


if __name__ == "__main__":
    main()
