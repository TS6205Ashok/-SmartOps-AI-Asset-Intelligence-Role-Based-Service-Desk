"""
Authentication Module
Handles user registration and login for the service desk app.
"""

import hashlib
from typing import Optional, Tuple

from service_desk.database import SessionLocal, User, UserRole
from service_desk.utils.helpers import log_audit_event


def hash_password(password: str) -> str:
    """Hash password using SHA256"""
    return hashlib.sha256(password.encode()).hexdigest()


def verify_password(password: str, password_hash: str) -> bool:
    """Verify password against hash"""
    return hash_password(password) == password_hash


def register_user(
    full_name: str,
    email: str,
    password: str,
    role: str = "employee"
) -> Tuple[bool, str]:
    """
    Register a new user directly in the database.
    Returns: (success, message)
    """
    db = SessionLocal()
    try:
        # Check if user already exists
        existing_user = db.query(User).filter(User.email == email).first()
        if existing_user:
            return False, "Email already registered"

        # Create and activate user immediately
        user = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=UserRole(role),
            is_verified=True
        )
        db.add(user)
        db.commit()

        log_audit_event(user.id, "user_registered", f"Role={role}")

        return True, "Registration successful! You can now login."

    except Exception as e:
        db.rollback()
        return False, f"Registration failed: {str(e)}"
    finally:
        db.close()


def login_user(email: str, password: str) -> Tuple[bool, Optional[User], str]:
    """
    Authenticate user
    Returns: (success, user_object, message)
    """
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == email).first()

        if not user:
            return False, None, "User not found"

        if not user.is_active:
            return False, None, "Account is inactive"

        if not verify_password(password, user.password_hash):
            return False, None, "Invalid password"

        log_audit_event(user.id, "login_success", f"Email={email}")
        return True, user, "Login successful"

    except Exception as e:
        return False, None, f"Login failed: {str(e)}"
    finally:
        db.close()


def get_user_by_id(user_id: int) -> Optional[User]:
    """Get user by ID"""
    db = SessionLocal()
    try:
        return db.query(User).filter(User.id == user_id).first()
    finally:
        db.close()


def get_user_by_email(email: str) -> Optional[User]:
    """Get user by email"""
    db = SessionLocal()
    try:
        return db.query(User).filter(User.email == email).first()
    finally:
        db.close()
