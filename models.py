"""SQLAlchemy models for the Port Cargo Handling Cost Estimation System."""

import enum
from datetime import datetime

from sqlalchemy import Column, DateTime, Enum, Integer, String
from database import Base


class UserRole(str, enum.Enum):
    """Supported user roles for the system."""

    COO = "COO"
    OFFICER = "Officer/Executive"


class User(Base):
    """Application user (either a COO or an Operations Officer/Executive)."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    username = Column(String(80), unique=True, index=True, nullable=True)
    email = Column(String(120), unique=True, index=True, nullable=False)
    employee_id = Column(String(60), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(Enum(UserRole), nullable=False, default=UserRole.OFFICER)
    created_at = Column(DateTime, default=datetime.utcnow)
