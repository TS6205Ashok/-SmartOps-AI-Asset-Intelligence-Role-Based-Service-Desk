# 🎫 Internal Service Desk - Maintenance Management System

A complete **role-based internal service desk** application built with **Python, Streamlit, and MySQL** for managing IT support tickets, maintenance requests, and approval workflows.

## 🎯 Features

### ✅ Three-Role Architecture
- **Employee**: Raise support tickets, track status, view history
- **IT Support**: Verify tickets, work on repairs, request approvals
- **Manager**: Approve/reject requests, view analytics, generate reports

### 🎫 Ticket Management
- **Issue Types**: System, Printer, AC, Network, Machine, Software, Maintenance Request
- **Priority Levels**: Low, Medium, High, Critical
- **Status Workflow**: Open → Verified → In Progress → Resolved → Closed
- **SLA Tracking**: Automatic breach detection
- **Maintenance Logs**: Track all updates and work history

### 💰 Approval Workflow
- IT Support creates approval requests for repairs/services
- Managers review and approve/reject with reasons
- Email notifications throughout workflow
- Cost tracking and analytics

### 🔐 Authentication
- Secure registration and login with email/password
- Role-based access control (RBAC)
- Session management
- Bcrypt password hashing

### 📧 Email Integration
- Ticket creation notifications
- Approval request alerts
- Approval status updates

### 📊 Analytics & Reporting
- Ticket status distribution
- Priority breakdown
- Issue type analysis
- Approval statistics
- Cost reports

## 📁 Folder Structure

```
service_desk/
├── app.py                      # Main Streamlit application
├── .env                        # Environment configuration
├── requirements.txt            # Python dependencies
├── seed_data.py               # Sample data generator
│
├── database/
│   ├── models.py              # SQLAlchemy models (User, Ticket, Approval, etc)
│   ├── db.py                  # Database connection & initialization
│   └── __init__.py
│
├── auth/
│   ├── auth.py                # Authentication functions
│   └── __init__.py
│
├── tickets/
│   ├── operations.py          # Ticket CRUD operations
│   └── __init__.py
│
├── approvals/
│   ├── operations.py          # Approval request operations
│   └── __init__.py
│
├── dashboards/                # Dashboard UI components (optional)
│   └── __init__.py
│
├── utils/
│   ├── email_service.py       # Email sending utilities
│   ├── helpers.py             # Helper functions
│   └── __init__.py
│
├── uploads/                   # Ticket image/document uploads
└── README.md                  # This file
```

## 🚀 Quick Start

### 1. Prerequisites
- Python 3.8+
- MySQL Server running
- pip package manager

### 2. Installation

```bash
# Navigate to project directory
cd service_desk

# Create virtual environment
python -m venv venv

# Activate virtual environment
# On Windows:
venv\Scripts\activate
# On Linux/Mac:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Database Setup

```bash
# Create MySQL database
mysql -u root -p
CREATE DATABASE service_desk_db;
EXIT;
```

### 4. Environment Configuration

Create/update `.env` file:

```env
# Database
DATABASE_URL=mysql+pymysql://root:your_password@localhost:3306/service_desk_db

# Email Configuration
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your_email@gmail.com
SMTP_PASSWORD=your_app_password
EMAIL_FROM=noreply@servicedesk.com

# Application
APP_NAME=Internal Service Desk
APP_VERSION=1.0.0
DEBUG=True
SECRET_KEY=your-secret-key-change-in-production

# Upload Settings
MAX_UPLOAD_SIZE=5242880  # 5MB
UPLOAD_FOLDER=./uploads
ALLOWED_EXTENSIONS=jpg,jpeg,png,pdf,doc,docx
```

**For Gmail:**
1. Enable 2-Factor Authentication
2. Generate "App Password" at https://myaccount.google.com/apppasswords
3. Use the generated password as `SMTP_PASSWORD`

### 5. Seed Sample Data

```bash
python seed_data.py
```

This creates:
- 3 sample users (Employee, IT Support, Manager)
- 6 sample tickets for testing

### 6. Run Application

```bash
streamlit run app.py
```

The app will start at: `http://localhost:8501`

## 👥 Sample Login Credentials

After running `seed_data.py`:

| Role | Email | Password |
|------|-------|----------|
| 👤 Employee | employee@example.com | password123 |
| 🛠️ IT Support | it@example.com | password123 |
| 👨‍💼 Manager | manager@example.com | password123 |

## 🔄 Application Workflow

### Employee Workflow
1. **Register** → Email OTP verification → Login
2. **Raise Ticket** → Select issue type, add description, attach image
3. **Track** → View ticket status and updates in real-time
4. **Feedback** → Receive email notifications on status changes

### IT Support Workflow
1. **Verify Tickets** → Review open tickets and assign to self
2. **Work on Issues** → Update status, add notes, log work hours
3. **Request Approval** → For repair costs, create approval request
4. **Resolve** → Mark ticket as resolved with notes
5. **Close** → Archive resolved tickets

### Manager Workflow
1. **View Approvals** → See pending approval requests with costs
2. **Approve/Reject** → Review and make approval decisions
3. **View Analytics** → Track metrics, costs, and ticket trends
4. **Generate Reports** → View status distribution, issue breakdown, costs

## 🗄️ Database Schema

### Users Table
```sql
- id (PK)
- full_name
- email (UNIQUE)
- password_hash
- role (ENUM: employee, it_support, manager)
- is_verified
- department
- phone
- created_at, updated_at
```

### Tickets Table
```sql
- id (PK)
- ticket_number (UNIQUE)
- employee_id (FK)
- issue_type
- title
- description
- image_path
- status
- priority
- assigned_to (FK)
- resolution_notes
- resolution_date
- created_at, updated_at
```

### Approvals Table
```sql
- id (PK)
- ticket_id (FK)
- requested_by (FK)
- amount
- reason
- status
- approved_by (FK)
- rejection_reason
- requested_at, approved_at
```

### TicketUpdates (Maintenance Records)
```sql
- id (PK)
- ticket_id (FK)
- updated_by (FK)
- status
- notes
- parts_used
- work_hours
- created_at
```

## 🔐 Security Features

✅ **Password Security**
- Bcrypt hashing with salt
- Minimum 6 characters required

✅ **Email Verification**
- OTP-based email verification
- 10-minute OTP expiry
- One-time use OTP

✅ **Role-Based Access Control**
- Different dashboards per role
- Protected operations by role
- Session management

✅ **Data Protection**
- SQL parameterization prevents injection
- Async email sending (non-blocking)
- Upload file validation

## 📧 Email Templates

The system sends professional HTML emails for:
- ✅ OTP verification
- ✅ Password reset
- ✅ Ticket creation confirmation
- ✅ Approval request notifications
- ✅ Approval decision notifications
- ✅ Ticket resolution notifications

## 🎨 UI Features

- 🎯 **Modern Dashboard Design**: Gradient headers, metric cards
- 📱 **Responsive Layout**: Works on desktop and tablet
- 🌈 **Color-Coded Status**: Visual indicators for ticket status
- 📊 **Interactive Charts**: Status and priority distributions
- 🔍 **Advanced Filtering**: Filter by status, priority, type
- 📋 **Expandable Cards**: Detailed view without page changes

## 🐛 Troubleshooting

### Email Not Sending
- Check SMTP credentials in `.env`
- Enable "Less secure app access" (Gmail)
- Check firewall/proxy settings
- Review `email_service.py` error logs

### Database Connection Error
```
Error: "Access denied for user 'root'@'localhost'"
Solution: Update DATABASE_URL in .env with correct credentials
```

### Port Already in Use
```bash
# Find and kill process using port 8501
# On Windows:
netstat -ano | findstr :8501
taskkill /PID <PID> /F

# On Linux:
lsof -i :8501
kill -9 <PID>
```

## 🚀 Production Deployment

### Before Deployment
1. Change `DEBUG=False` in `.env`
2. Set strong `SECRET_KEY`
3. Update SMTP with production email account
4. Configure HTTPS/SSL
5. Use production database
6. Set proper firewall rules

### Deploy on Heroku/Azure
```bash
# Create Procfile
web: streamlit run app.py --logger.level=error

# Push to cloud
git push heroku main
```

## 📈 Future Enhancements

- [ ] Two-factor authentication (2FA)
- [ ] Email ticket responses
- [ ] Mobile app
- [ ] Escalation rules
- [ ] SLA automation
- [ ] Advanced reporting (PDF export)
- [ ] Multi-language support
- [ ] Chat/comments on tickets
- [ ] Integration with ticketing APIs
- [ ] Scheduled maintenance alerts

## 📝 License

Proprietary - Internal Use Only

## 👨‍💻 Developer

Created for internal IT operations management.

---

**Need Help?** Contact IT Support: it@example.com

**Report Issues** via Service Desk Portal
