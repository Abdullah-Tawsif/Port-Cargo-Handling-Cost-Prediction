"""FastAPI application for the Port Cargo Handling Cost Estimation System."""

import base64
import hashlib
import hmac
import logging
import os
import re
import secrets

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import inspect, or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from database import Base, SessionLocal, engine, get_db
from models import User, UserRole

app = FastAPI(title="Port Cargo Handling & Cost Estimation System")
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

# Mount static files so url_for('static', path=...) resolves correctly.
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")
PASSWORD_ITERATIONS = 600_000
COO_USERNAME = "admin"
COO_EMAIL = "coo@port.gov"
COO_EMPLOYEE_ID = "EMP-00001"
COO_FULL_NAME = "Port Administrator"


@app.on_event("startup")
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
    username = COO_USERNAME
    email = COO_EMAIL
    employee_id = COO_EMPLOYEE_ID
    password = os.getenv("COO_PASSWORD", "")
    if not password:
        logging.warning(
            "COO account is not provisioned. Configure COO_PASSWORD in the backend environment."
        )
        return
    full_name = COO_FULL_NAME
    if (
        not re.fullmatch(r"[a-z0-9._-]{3,80}", username)
        or len(email) > 120
        or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email)
        or len(employee_id) > 60
        or len(full_name) > 120
        or len(password) < 12
        or len(password) > 1024
    ):
        logging.error(
            "COO account is not provisioned. Check that the built-in admin identity "
            "and configured password meet the account requirements."
        )
        return

    try:
        with SessionLocal() as db:
            existing = (
                db.query(User)
                .filter(
                    or_(
                        User.username == username,
                        User.email == email,
                        User.employee_id == employee_id,
                    )
                )
                .first()
            )
            if existing is None:
                db.add(
                    User(
                        full_name=full_name or "Port Operations Admin",
                        username=username,
                        email=email,
                        employee_id=employee_id,
                        hashed_password=_hash_password(password),
                        role=UserRole.COO,
                    )
                )
                db.commit()
            elif (
                existing.role == UserRole.COO
                and existing.email == email
                and existing.employee_id == employee_id
            ):
                if existing.username != username:
                    existing.username = username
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
    return templates.TemplateResponse(
        request,
        "user/user_dashboard.html",
        {"user": user, "csrf_token": _csrf_token(request)},
    )


@app.get("/predict-cost", response_class=HTMLResponse)
async def predict_your_cost(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.OFFICER:
        return RedirectResponse("/admin", status_code=303)
    return templates.TemplateResponse(
        request,
        "user/predict_your_cost.html",
        {"user": user, "csrf_token": _csrf_token(request)},
    )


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
