"""FastAPI application for the Port Cargo Handling Cost Estimation System."""

import base64
import hashlib
import hmac
import logging
import math
import os
import pickle
import re
import secrets
from io import BytesIO
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

import joblib
import pandas as pd
from fastapi import Depends, FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, inspect, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.middleware.sessions import SessionMiddleware

from database import Base, SessionLocal, engine, get_db
from models import Estimate, User, UserRole, utc_now_naive


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncGenerator[None, None]:
    await run_in_threadpool(create_database_tables)
    yield


app = FastAPI(
    title="Port Cargo Handling & Cost Estimation System",
    lifespan=lifespan,
)
session_secret = os.getenv("SESSION_SECRET")
if not session_secret:
    session_secret = secrets.token_urlsafe(32)
    logging.warning("SESSION_SECRET is unset; sessions will expire when the app restarts.")

app.add_middleware(
    SessionMiddleware,
    secret_key=session_secret,
    same_site="lax",
    https_only=os.getenv("SESSION_HTTPS_ONLY", "false").lower() == "true",
)

PROJECT_ROOT = Path(__file__).resolve().parent
app.mount(
    "/static",
    StaticFiles(directory=str(PROJECT_ROOT / "static")),
    name="static",
)

templates = Jinja2Templates(directory=str(PROJECT_ROOT / "templates"))
PASSWORD_ITERATIONS = 600_000
COO_USERNAME = "admin"
COO_EMAIL = "coo@port.gov"
COO_EMPLOYEE_ID = "EMP-00001"
COO_FULL_NAME = "Port Administrator"
ESTIMATE_STATUSES = (
    "Pending Review",
    "Approved",
    "Rejected",
    "Corrections Requested",
)
PREDICTION_MODEL_PATH = (
    PROJECT_ROOT / "artifacts" / "cargo_cost_model.joblib"
)


@lru_cache(maxsize=1)
def _load_prediction_model() -> dict[str, Any]:
    if not PREDICTION_MODEL_PATH.is_file():
        raise FileNotFoundError(f"Prediction model not found: {PREDICTION_MODEL_PATH}")
    model_bundle = joblib.load(PREDICTION_MODEL_PATH)
    required_keys = {
        "pipeline",
        "feature_columns",
        "numeric_columns",
        "integer_columns",
        "category_values",
        "valid_cargo_combinations",
    }
    if not isinstance(model_bundle, dict) or not required_keys.issubset(model_bundle):
        raise ValueError("Prediction model artifact has an invalid format.")
    feature_columns = model_bundle["feature_columns"]
    numeric_columns = model_bundle["numeric_columns"]
    integer_columns = model_bundle["integer_columns"]
    category_values = model_bundle["category_values"]
    cargo_combinations = model_bundle["valid_cargo_combinations"]
    if (
        not isinstance(feature_columns, list)
        or not feature_columns
        or any(not isinstance(column, str) for column in feature_columns)
        or len(feature_columns) != len(set(feature_columns))
        or not isinstance(numeric_columns, list)
        or any(not isinstance(column, str) for column in numeric_columns)
        or not set(numeric_columns).issubset(feature_columns)
        or not isinstance(integer_columns, list)
        or any(not isinstance(column, str) for column in integer_columns)
        or not set(integer_columns).issubset(numeric_columns)
        or not isinstance(category_values, dict)
        or set(category_values) != set(feature_columns).difference(numeric_columns)
        or not {"cargo_type", "cargo_subtype", "quantity_unit"}.issubset(
            category_values
        )
        or any(
            not isinstance(values, list)
            or not values
            or any(not isinstance(value, str) for value in values)
            for values in category_values.values()
        )
        or not isinstance(cargo_combinations, list)
        or not cargo_combinations
        or any(
            not isinstance(combination, list)
            or len(combination) != 3
            or any(not isinstance(value, str) for value in combination)
            for combination in cargo_combinations
        )
        or not callable(getattr(model_bundle["pipeline"], "predict", None))
    ):
        raise ValueError("Prediction model artifact has invalid or inconsistent metadata.")
    return model_bundle


def _prediction_page(
    request: Request,
    user: User,
    error: str | None = None,
    estimate: float | None = None,
    status_code: int = 200,
):
    return templates.TemplateResponse(
        request,
        "user/predict_your_cost.html",
        {
            "user": user,
            "csrf_token": _csrf_token(request),
            "model_ready": PREDICTION_MODEL_PATH.is_file(),
            "error": error,
            "estimate": estimate,
            "form_values": getattr(request.state, "prediction_form_values", {}),
            "estimate_id": getattr(request.state, "estimate_id", None),
        },
        status_code=status_code,
    )


def create_database_tables():
    Base.metadata.create_all(bind=engine)
    columns = {column["name"] for column in inspect(engine).get_columns("users")}
    if "username" not in columns:
        with engine.begin() as connection:
            connection.execute(text("ALTER TABLE users ADD COLUMN username VARCHAR(80)"))
            connection.execute(
                text("CREATE UNIQUE INDEX ix_users_username ON users (username)")
            )
    db = SessionLocal()
    try:
        for existing_user in db.query(User).filter(User.username.is_(None)).all():
            candidate = existing_user.employee_id.strip().lower()
            collision = (
                db.query(User.id)
                .filter(User.username == candidate, User.id != existing_user.id)
                .first()
            )
            existing_user.username = (
                candidate if candidate and collision is None else f"staff-{existing_user.id}"
            )
        db.commit()
    finally:
        db.close()
    _provision_coo_account()


def _provision_coo_account():
    password = os.getenv("COO_PASSWORD", "")
    if not password:
        logging.warning(
            "COO account is not provisioned. Configure COO_PASSWORD in the backend environment."
        )
        return
    if len(password) < 12 or len(password) > 1024:
        logging.error(
            "COO account is not provisioned. COO_PASSWORD must be between 12 and 1024 characters."
        )
        return

    try:
        with SessionLocal() as db:
            existing = (
                db.query(User)
                .filter(
                    or_(
                        User.username == COO_USERNAME,
                        User.email == COO_EMAIL,
                        User.employee_id == COO_EMPLOYEE_ID,
                    )
                )
                .first()
            )
            if existing is None:
                db.add(
                    User(
                        full_name=COO_FULL_NAME,
                        username=COO_USERNAME,
                        email=COO_EMAIL,
                        employee_id=COO_EMPLOYEE_ID,
                        hashed_password=_hash_password(password),
                        role=UserRole.COO,
                    )
                )
                db.commit()
            elif (
                existing.role == UserRole.COO
                and existing.email == COO_EMAIL
                and existing.employee_id == COO_EMPLOYEE_ID
            ):
                if existing.username != COO_USERNAME:
                    existing.username = COO_USERNAME
                    db.commit()
            else:
                logging.error(
                    "COO account provisioning was skipped because configured identity "
                    "details conflict with an existing account."
                )
    except IntegrityError:
        logging.exception("COO account provisioning failed due to a database conflict.")


def _csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def _csrf_is_valid(request: Request, submitted_token: str) -> bool:
    expected_token = request.session.get("csrf_token", "")
    return bool(expected_token) and hmac.compare_digest(expected_token, submitted_token)


def _hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PASSWORD_ITERATIONS)
    encoded_salt = base64.urlsafe_b64encode(salt).decode("ascii")
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${encoded_salt}${digest.hex()}"


def _password_matches(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, encoded_salt, expected_digest = stored_hash.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.urlsafe_b64decode(encoded_salt.encode("ascii"))
        actual_digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, int(iterations)
        ).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual_digest, expected_digest)


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Landing page describing the system and its two user roles."""
    return templates.TemplateResponse(request, "home/index.html")


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str | None = None):
    return templates.TemplateResponse(
        request,
        "auth/login.html",
        {"csrf_token": _csrf_token(request), "error": error},
    )


@app.post("/login")
async def authenticate_user(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    employee_id: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _csrf_is_valid(request, csrf_token):
        return await login_page(request, error="Your form expired. Please try again.")

    user = (
        db.query(User)
        .filter(
            User.username == username.strip().lower(),
            User.email == email.strip().lower(),
            User.employee_id == employee_id.strip(),
        )
        .first()
    )
    if (
        user is None
        or not _password_matches(password, user.hashed_password)
        or user.role.value != role
    ):
        return await login_page(request, error="The credentials or selected role are incorrect.")

    request.session.clear()
    request.session["user_id"] = user.id
    destination = "/admin" if user.role == UserRole.COO else "/dashboard"
    return RedirectResponse(destination, status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role == UserRole.COO:
        return RedirectResponse("/admin", status_code=303)
    estimates = (
        db.query(Estimate)
        .filter(Estimate.submitted_by_id == user.id)
        .order_by(Estimate.created_at.desc())
        .limit(6)
        .all()
    )
    estimate_count = db.query(Estimate).filter(Estimate.submitted_by_id == user.id).count()
    pending_count = (
        db.query(Estimate)
        .filter(
            Estimate.submitted_by_id == user.id,
            Estimate.status == "Pending Review",
        )
        .count()
    )
    approved_count = (
        db.query(Estimate)
        .filter(Estimate.submitted_by_id == user.id, Estimate.status == "Approved")
        .count()
    )
    return templates.TemplateResponse(
        request,
        "user/user_dashboard.html",
        {
            "user": user,
            "csrf_token": _csrf_token(request),
            "estimates": estimates,
            "estimate_count": estimate_count,
            "pending_count": pending_count,
            "approved_count": approved_count,
        },
    )


@app.get("/predict-cost", response_class=HTMLResponse)
async def predict_your_cost(
    request: Request,
    estimate_id: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.OFFICER:
        return RedirectResponse("/admin", status_code=303)
    if estimate_id:
        estimate = (
            db.query(Estimate)
            .filter(
                Estimate.estimate_id == estimate_id,
                Estimate.submitted_by_id == user.id,
                Estimate.status == "Corrections Requested",
            )
            .first()
        )
        if estimate is None:
            raise HTTPException(status_code=404, detail="Estimate not found.")
        request.state.prediction_form_values = estimate.details
        request.state.estimate_id = estimate.estimate_id
    return _prediction_page(request, user)


@app.post("/predict-cost", response_class=HTMLResponse)
async def submit_cost_prediction(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.OFFICER:
        return RedirectResponse("/admin", status_code=303)

    form = await request.form()
    request.state.prediction_form_values = {
        key: value
        for key, value in form.items()
        if key not in {"csrf_token", "estimate_id"} and isinstance(value, str)
    }
    if not _csrf_is_valid(request, str(form.get("csrf_token", ""))):
        return _prediction_page(
            request, user, error="Your form expired. Please try again.", status_code=400
        )

    try:
        model_bundle = _load_prediction_model()
    except (
        AttributeError,
        EOFError,
        ImportError,
        KeyError,
        OSError,
        pickle.UnpicklingError,
        ValueError,
    ):
        logging.exception("Cost prediction requested without a usable model artifact.")
        return _prediction_page(
            request,
            user,
            error="The prediction model is unavailable. Please contact an administrator.",
            status_code=503,
        )

    submitted_estimate_id = str(form.get("estimate_id", "")).strip()
    existing_estimate = None
    if submitted_estimate_id:
        existing_estimate = (
            db.query(Estimate)
            .filter(
                Estimate.estimate_id == submitted_estimate_id,
                Estimate.submitted_by_id == user.id,
                Estimate.status == "Corrections Requested",
            )
            .first()
        )
        if existing_estimate is None:
            raise HTTPException(status_code=404, detail="Estimate not found.")
        request.state.estimate_id = existing_estimate.estimate_id

    feature_columns = model_bundle["feature_columns"]
    numeric_columns = set(model_bundle["numeric_columns"])
    integer_columns = set(model_bundle["integer_columns"])
    category_values = model_bundle["category_values"]
    values: dict[str, Any] = {}
    form_fields = set(form.keys()).difference({"csrf_token", "estimate_id"})
    if form_fields != set(feature_columns):
        return _prediction_page(
            request,
            user,
            error="Please complete every field in the cost estimate form.",
            status_code=400,
        )

    for column in feature_columns:
        raw_value = form.get(column)
        if column in numeric_columns:
            if raw_value is None or str(raw_value).strip() == "":
                return _prediction_page(
                    request,
                    user,
                    error=f"Enter a valid value for {column.replace('_', ' ')}.",
                    status_code=400,
                )
            try:
                number = float(raw_value)
            except (TypeError, ValueError):
                number = float("nan")
            if not math.isfinite(number):
                return _prediction_page(
                    request,
                    user,
                    error=f"Enter a valid number for {column.replace('_', ' ')}.",
                    status_code=400,
                )
            if number < 0:
                return _prediction_page(
                    request,
                    user,
                    error=f"{column.replace('_', ' ').capitalize()} cannot be negative.",
                    status_code=400,
                )
            if column in {"cargo_quantity", "working_hours"} and number <= 0:
                return _prediction_page(
                    request,
                    user,
                    error=f"{column.replace('_', ' ').capitalize()} must be greater than zero.",
                    status_code=400,
                )
            if column in integer_columns and not number.is_integer():
                return _prediction_page(
                    request,
                    user,
                    error=f"{column.replace('_', ' ').capitalize()} must be a whole number.",
                    status_code=400,
                )
            values[column] = number
            continue

        category = str(raw_value or "").strip()
        if category not in category_values[column]:
            return _prediction_page(
                request,
                user,
                error=f"Select a valid {column.replace('_', ' ')}.",
                status_code=400,
            )
        values[column] = category

    cargo_combination = [
        values["cargo_type"],
        values["cargo_subtype"],
        values["quantity_unit"],
    ]
    if cargo_combination not in model_bundle["valid_cargo_combinations"]:
        return _prediction_page(
            request,
            user,
            error="The selected cargo type, subtype, and quantity unit do not match.",
            status_code=400,
        )

    try:
        prediction = model_bundle["pipeline"].predict(
            pd.DataFrame([values], columns=feature_columns)
        )
        estimate = float(prediction[0])
        if not math.isfinite(estimate):
            raise ValueError("The trained model returned a non-finite estimate.")
    except (AttributeError, IndexError, KeyError, OverflowError, TypeError, ValueError):
        logging.exception("Cost prediction failed for a validated form submission.")
        return _prediction_page(
            request,
            user,
            error="The model could not calculate this estimate. Please try again or contact an administrator.",
            status_code=503,
        )
    saved_estimate = existing_estimate or Estimate(
        estimate_id=f"EST-{utc_now_naive():%Y%m%d}-{secrets.token_hex(4).upper()}",
        submitted_by_id=user.id,
        cargo_type=values["cargo_type"],
        cargo_quantity=values["cargo_quantity"],
        quantity_unit=values["quantity_unit"],
        details=values,
        predicted_cost=estimate,
        status="Pending Review",
    )
    if existing_estimate is not None:
        existing_estimate.cargo_type = values["cargo_type"]
        existing_estimate.cargo_quantity = values["cargo_quantity"]
        existing_estimate.quantity_unit = values["quantity_unit"]
        existing_estimate.details = values
        existing_estimate.predicted_cost = estimate
        existing_estimate.status = "Pending Review"
        existing_estimate.review_note = None
        existing_estimate.reviewed_by_id = None
        existing_estimate.reviewed_at = None
    else:
        db.add(saved_estimate)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        logging.exception("Could not save a validated cost estimate.")
        return _prediction_page(
            request,
            user,
            error="The estimate could not be saved. Please submit it again.",
            status_code=503,
        )
    return RedirectResponse(f"/estimates/{saved_estimate.estimate_id}", status_code=303)


def _estimate_page(
    request: Request,
    user: User,
    estimate: Estimate,
    *,
    is_admin: bool,
    error: str | None = None,
):
    return templates.TemplateResponse(
        request,
        "estimates/estimate_detail.html",
        {
            "user": user,
            "estimate": estimate,
            "is_admin": is_admin,
            "error": error,
            "csrf_token": _csrf_token(request),
        },
    )


@app.get("/estimates", response_class=HTMLResponse)
async def estimate_history(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.OFFICER:
        return RedirectResponse("/admin/estimates", status_code=303)
    estimates = (
        db.query(Estimate)
        .filter(Estimate.submitted_by_id == user.id)
        .order_by(Estimate.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "estimates/history.html",
        {
            "user": user,
            "estimates": estimates,
            "is_admin": False,
            "csrf_token": _csrf_token(request),
        },
    )


@app.get("/estimates/{estimate_id}", response_class=HTMLResponse)
async def estimate_detail(
    request: Request, estimate_id: str, db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.OFFICER:
        return RedirectResponse(f"/admin/estimates/{estimate_id}", status_code=303)
    estimate = (
        db.query(Estimate)
        .filter(
            Estimate.estimate_id == estimate_id,
            Estimate.submitted_by_id == user.id,
        )
        .first()
    )
    if estimate is None:
        raise HTTPException(status_code=404, detail="Estimate not found.")
    return _estimate_page(
        request,
        user,
        estimate,
        is_admin=False,
        error=request.query_params.get("error"),
    )


@app.get("/admin/estimates", response_class=HTMLResponse)
async def admin_estimate_history(
    request: Request,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)
    query = db.query(Estimate).order_by(Estimate.created_at.desc())
    if status in ESTIMATE_STATUSES:
        query = query.filter(Estimate.status == status)
    estimates = query.all()
    return templates.TemplateResponse(
        request,
        "estimates/history.html",
        {
            "user": user,
            "estimates": estimates,
            "is_admin": True,
            "selected_status": status if status in ESTIMATE_STATUSES else "",
            "csrf_token": _csrf_token(request),
        },
    )


@app.get("/admin/estimates/{estimate_id}", response_class=HTMLResponse)
async def admin_estimate_detail(
    request: Request, estimate_id: str, db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)
    estimate = (
        db.query(Estimate).filter(Estimate.estimate_id == estimate_id).first()
    )
    if estimate is None:
        raise HTTPException(status_code=404, detail="Estimate not found.")
    return _estimate_page(
        request,
        user,
        estimate,
        is_admin=True,
        error=request.query_params.get("error"),
    )


@app.post("/admin/estimates/{estimate_id}/review")
async def review_estimate(
    request: Request,
    estimate_id: str,
    status: str = Form(...),
    review_note: str = Form(""),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)
    estimate = (
        db.query(Estimate).filter(Estimate.estimate_id == estimate_id).first()
    )
    if estimate is None:
        raise HTTPException(status_code=404, detail="Estimate not found.")
    if not _csrf_is_valid(request, csrf_token):
        return _estimate_page(
            request, user, estimate, is_admin=True, error="Your form expired. Please try again."
        )
    if status not in {"Approved", "Rejected", "Corrections Requested"}:
        return _estimate_page(
            request, user, estimate, is_admin=True, error="Choose a valid review decision."
        )
    review_note = review_note.strip()
    if len(review_note) > 2000:
        return _estimate_page(
            request, user, estimate, is_admin=True, error="Review notes must be 2000 characters or fewer."
        )
    if status in {"Rejected", "Corrections Requested"} and not review_note:
        return _estimate_page(
            request,
            user,
            estimate,
            is_admin=True,
            error="Add a note when rejecting an estimate or requesting corrections.",
        )
    if estimate.status != "Pending Review":
        return _estimate_page(
            request,
            user,
            estimate,
            is_admin=True,
            error="Only pending estimates can be reviewed.",
        )
    estimate.status = status
    estimate.review_note = review_note or None
    estimate.reviewed_by_id = user.id
    estimate.reviewed_at = utc_now_naive()
    db.commit()
    return RedirectResponse(f"/admin/estimates/{estimate_id}", status_code=303)


def _estimate_pdf(estimate: Estimate) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER, TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        Paragraph,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=f"PortCargo estimate {estimate.estimate_id}",
        author="PortCargo Estimator",
    )
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            name="PortBrand",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=20,
            leading=24,
            textColor=colors.HexColor("#123b4a"),
            alignment=TA_LEFT,
            spaceAfter=2,
        )
    )
    styles.add(
        ParagraphStyle(
            name="ReportSubtitle",
            parent=styles["Normal"],
            fontSize=9,
            textColor=colors.HexColor("#5c7077"),
            alignment=TA_LEFT,
        )
    )
    styles.add(
        ParagraphStyle(
            name="PortMark",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=15,
            textColor=colors.HexColor("#09263a"),
            alignment=1,
        )
    )
    styles.add(
        ParagraphStyle(
            name="CostValue",
            parent=styles["Heading1"],
            fontSize=22,
            leading=26,
            textColor=colors.HexColor("#146b60"),
            alignment=TA_CENTER,
        )
    )
    details = estimate.details
    submitted_date = estimate.created_at.strftime("%B %d, %Y")
    status = estimate.status
    unit_cost = estimate.predicted_cost / estimate.cargo_quantity
    brand = Table(
        [
            [
                Paragraph("P", styles["PortMark"]),
                [
                    Paragraph("PORTCARGO", styles["PortBrand"]),
                    Paragraph("PORT HANDLING COST ESTIMATE", styles["ReportSubtitle"]),
                ],
            ]
        ],
        colWidths=[15 * mm, 155 * mm],
    )
    brand.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, 0), colors.HexColor("#85d9c8")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (0, 0), 0),
                ("RIGHTPADDING", (0, 0), (0, 0), 0),
                ("LEFTPADDING", (1, 0), (1, 0), 10),
            ]
        )
    )
    story = [brand, Spacer(1, 10 * mm)]
    identity = [
        [
            Paragraph(f"<b>Estimate ID</b><br/>{estimate.estimate_id}", styles["Normal"]),
            Paragraph(f"<b>Submitted</b><br/>{submitted_date}", styles["Normal"]),
            Paragraph(f"<b>Review status</b><br/>{status}", styles["Normal"]),
        ]
    ]
    identity_table = Table(identity, colWidths=[57 * mm, 57 * mm, 57 * mm])
    identity_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#eff5f3")),
                ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor("#dce8e4")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#dce8e4")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 10),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
            ]
        )
    )
    story.extend([identity_table, Spacer(1, 7 * mm)])
    story.append(Paragraph("Estimated handling cost", styles["Heading2"]))
    story.append(
        Paragraph(f"BDT {estimate.predicted_cost:,.2f}", styles["CostValue"])
    )
    story.append(
        Paragraph(
            f"BDT {unit_cost:,.2f} per {estimate.quantity_unit} "
            f"({estimate.cargo_quantity:,.2f} {estimate.quantity_unit} total)",
            styles["ReportSubtitle"],
        )
    )
    story.extend([Spacer(1, 7 * mm), Paragraph("Cargo &amp; operation details", styles["Heading2"])])
    labels = {
        "cargo_type": "Cargo type",
        "cargo_subtype": "Cargo subtype",
        "cargo_quantity": "Cargo quantity",
        "quantity_unit": "Quantity unit",
        "operation_type": "Operation type",
        "handling_method": "Handling method",
        "handling_arrangement": "Handling arrangement",
        "working_hours": "Total working hours",
        "general_labourers": "General labourers",
        "crane_operators": "Crane operators",
        "payloader_operators": "Payloader operators",
        "forklift_operators": "Forklift operators",
        "reach_stacker_operators": "Reach stacker operators",
        "prime_mover_operators": "Prime mover operators",
        "crane_count": "Crane count",
        "crane_operating_hours": "Crane operating hours",
        "payloader_count": "Payloader count",
        "payloader_operating_hours": "Payloader operating hours",
        "prime_mover_count": "Prime mover count",
        "prime_mover_operating_hours": "Prime mover operating hours",
        "trailer_count": "Trailer count",
        "trailer_operating_hours": "Trailer operating hours",
        "grab_quantity": "Grab quantity",
        "other_lifting_gear_quantity": "Other lifting gear quantity",
        "reefer_power_consumption_kwh": "Reefer power consumption (kWh)",
        "diesel_consumption_litres": "Diesel consumption (litres)",
    }
    detail_rows = [["Detail", "Submitted value"]]
    for key, value in details.items():
        label = labels.get(key, key.replace("_", " ").title())
        rendered_value = f"{value:,.2f}" if isinstance(value, float) else str(value)
        detail_rows.append([label, rendered_value])
    detail_table = Table(detail_rows, colWidths=[85 * mm, 85 * mm], repeatRows=1)
    detail_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#123b4a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f5f8f7")]),
                ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#dce5e2")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    story.extend([detail_table, Spacer(1, 8 * mm)])
    story.append(
        Paragraph(
            f"<b>Prepared by:</b> {escape(estimate.submitter.full_name)} "
            f"({escape(estimate.submitter.employee_id)})",
            styles["Normal"],
        )
    )
    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            f"<b>COO review:</b> {status}"
            + (f" — {escape(estimate.review_note)}" if estimate.review_note else ""),
            styles["Normal"],
        )
    )
    story.extend(
        [
            Spacer(1, 16 * mm),
            Paragraph("COO signature: __________________________________________", styles["Normal"]),
            Spacer(1, 3 * mm),
            Paragraph("Date: __________________________", styles["Normal"]),
            Spacer(1, 8 * mm),
            Paragraph(
                "This estimate is generated from submitted operational details and the trained cost model.",
                styles["ReportSubtitle"],
            ),
        ]
    )
    document.build(story)
    return output.getvalue()


async def _download_estimate_report(
    estimate_id: str, db: Session, *, submitted_by_id: int | None = None
):
    query = db.query(Estimate).filter(Estimate.estimate_id == estimate_id)
    if submitted_by_id is not None:
        query = query.filter(Estimate.submitted_by_id == submitted_by_id)
    estimate = query.first()
    if estimate is None:
        raise HTTPException(status_code=404, detail="Estimate not found.")
    pdf_data = _estimate_pdf(estimate)
    return Response(
        content=pdf_data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{estimate.estimate_id}.pdf"'
        },
    )


@app.get("/estimates/{estimate_id}/report.pdf")
async def download_estimate_report(
    request: Request, estimate_id: str, db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.OFFICER:
        return RedirectResponse("/admin", status_code=303)
    return await _download_estimate_report(
        estimate_id, db, submitted_by_id=user.id
    )


@app.get("/admin/estimates/{estimate_id}/report.pdf")
async def admin_download_estimate_report(
    request: Request, estimate_id: str, db: Session = Depends(get_db)
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)
    return await _download_estimate_report(estimate_id, db)


@app.get("/admin", response_class=HTMLResponse)
async def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)

    employees = db.query(User).filter(User.role == UserRole.OFFICER).count()
    total_estimates = db.query(Estimate).count()
    pending_count = db.query(Estimate).filter(Estimate.status == "Pending Review").count()
    approved_count = db.query(Estimate).filter(Estimate.status == "Approved").count()
    rejected_count = db.query(Estimate).filter(Estimate.status == "Rejected").count()
    average_cost = db.query(func.avg(Estimate.predicted_cost)).scalar() or 0
    cargo_costs = (
        db.query(
            Estimate.cargo_type,
            func.count(Estimate.id),
            func.sum(Estimate.predicted_cost),
        )
        .group_by(Estimate.cargo_type)
        .order_by(func.sum(Estimate.predicted_cost).desc())
        .all()
    )
    maximum_cargo_cost = max((cost or 0 for _, _, cost in cargo_costs), default=0)
    cargo_analytics = [
        {
            "name": name,
            "count": count,
            "cost": cost or 0,
            "percent": round((cost or 0) * 100 / maximum_cargo_cost)
            if maximum_cargo_cost
            else 0,
        }
        for name, count, cost in cargo_costs
    ]
    current_month = utc_now_naive().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    trend_months = []
    for offset in range(5, -1, -1):
        year = current_month.year
        month = current_month.month - offset
        while month <= 0:
            year -= 1
            month += 12
        month_start = current_month.replace(year=year, month=month)
        if month == 12:
            next_month = month_start.replace(year=year + 1, month=1)
        else:
            next_month = month_start.replace(month=month + 1)
        count = (
            db.query(Estimate)
            .filter(Estimate.created_at >= month_start, Estimate.created_at < next_month)
            .count()
        )
        trend_months.append(
            {"label": month_start.strftime("%b"), "count": count}
        )
    maximum_month_count = max((item["count"] for item in trend_months), default=0)
    for month in trend_months:
        month["percent"] = round(month["count"] * 100 / maximum_month_count) if maximum_month_count else 0
    employee_activity = (
        db.query(User.full_name, User.employee_id, func.count(Estimate.id).label("estimate_count"))
        .join(Estimate, Estimate.submitted_by_id == User.id)
        .group_by(User.id, User.full_name, User.employee_id)
        .order_by(func.count(Estimate.id).desc())
        .limit(5)
        .all()
    )
    pending_estimates = (
        db.query(Estimate)
        .order_by(Estimate.created_at.asc())
        .filter(Estimate.status == "Pending Review")
        .limit(5)
        .all()
    )
    latest_accounts = (
        db.query(User)
        .filter(User.role == UserRole.OFFICER)
        .order_by(User.created_at.desc())
        .limit(5)
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/admin_dashboard.html",
        {
            "user": user,
            "employee_count": employees,
            "latest_accounts": latest_accounts,
            "total_estimates": total_estimates,
            "pending_count": pending_count,
            "approved_count": approved_count,
            "rejected_count": rejected_count,
            "average_cost": average_cost,
            "cargo_analytics": cargo_analytics,
            "trend_months": trend_months,
            "employee_activity": employee_activity,
            "pending_estimates": pending_estimates,
            "csrf_token": _csrf_token(request),
        },
    )


@app.get("/admin/users", response_class=HTMLResponse)
async def user_management(
    request: Request,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)
    employees = (
        db.query(User)
        .filter(User.role == UserRole.OFFICER)
        .order_by(User.created_at.desc())
        .all()
    )
    return templates.TemplateResponse(
        request,
        "admin/user_management.html",
        {
            "user": user,
            "employees": employees,
            "csrf_token": _csrf_token(request),
            "error": error,
        },
    )


@app.post("/admin/users")
async def create_employee(
    request: Request,
    full_name: str = Form(...),
    username: str = Form(...),
    email: str = Form(...),
    employee_id: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO:
        return RedirectResponse("/dashboard", status_code=303)
    if not _csrf_is_valid(request, csrf_token):
        return await user_management(request, error="Your form expired. Please try again.", db=db)

    full_name = full_name.strip()
    username = username.strip().lower()
    email = email.strip().lower()
    employee_id = employee_id.strip()
    if not full_name or len(full_name) > 120:
        return await user_management(request, error="Enter a name of at most 120 characters.", db=db)
    if not re.fullmatch(r"[a-z0-9._-]{3,80}", username):
        return await user_management(
            request,
            error="Username must be 3–80 characters: letters, numbers, dots, underscores, or hyphens.",
            db=db,
        )
    if len(email) > 120 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        return await user_management(request, error="Enter a valid email address.", db=db)
    if not employee_id or len(employee_id) > 60:
        return await user_management(
            request,
            error="Enter an employee ID of at most 60 characters.",
            db=db,
        )
    if len(password) < 12 or len(password) > 1024:
        return await user_management(
            request,
            error="Password must be between 12 and 1024 characters.",
            db=db,
        )

    db.add(
        User(
            full_name=full_name,
            username=username,
            email=email,
            employee_id=employee_id,
            hashed_password=_hash_password(password),
            role=UserRole.OFFICER,
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return await user_management(
            request,
            error="That username, email, or employee ID is already in use.",
            db=db,
        )
    return RedirectResponse("/admin/users?created=true", status_code=303)


@app.post("/logout")
async def logout(request: Request, csrf_token: str = Form(...)):
    if not _csrf_is_valid(request, csrf_token):
        return PlainTextResponse("Invalid or expired form token.", status_code=400)
    request.session.clear()
    return RedirectResponse("/", status_code=303)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
