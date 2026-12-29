"""SQLAlchemy models for the Port Cargo Handling Cost Estimation System."""

import enum
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Enum, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import relationship
from database import Base


def utc_now_naive() -> datetime:
    """Return UTC time as a naive value for the existing database columns."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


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
    created_at = Column(DateTime, default=utc_now_naive)


class Estimate(Base):
    """A submitted cost estimate and its COO review state."""

    __tablename__ = "estimates"

    id = Column(Integer, primary_key=True, index=True)
    estimate_id = Column(String(32), unique=True, nullable=False, index=True)
    submitted_by_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    cargo_type = Column(String(100), nullable=False, index=True)
    cargo_quantity = Column(Float, nullable=False)
    quantity_unit = Column(String(40), nullable=False)
    details = Column(JSON, nullable=False)
    predicted_cost = Column(Float, nullable=False)
    status = Column(String(32), nullable=False, default="Pending Review", index=True)
    review_note = Column(String(2000), nullable=True)
    reviewed_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now_naive, nullable=False, index=True)
    updated_at = Column(
        DateTime, default=utc_now_naive, onupdate=utc_now_naive, nullable=False
    )

    submitter = relationship("User", foreign_keys=[submitted_by_id])
    reviewer = relationship("User", foreign_keys=[reviewed_by_id])
