"""FastAPI application for the Port Cargo Handling Cost Estimation System."""

import base64
import hashlib
import hmac
import logging
import os
import secrets

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from database import Base, engine, get_db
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


@app.on_event("startup")
def create_database_tables():
    Base.metadata.create_all(bind=engine)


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


@app.get("/register", response_class=HTMLResponse)
async def register_page(request: Request, error: str | None = None):
    return templates.TemplateResponse(
        request,
        "auth/register.html",
        {"csrf_token": _csrf_token(request), "error": error},
    )


@app.post("/register", response_class=HTMLResponse)
async def register_user(
    request: Request,
    full_name: str = Form(...),
    email: str = Form(...),
    employee_id: str = Form(...),
    password: str = Form(...),
    password_confirmation: str = Form(...),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    if not _csrf_is_valid(request, csrf_token):
        return await register_page(request, error="Your form expired. Please try again.")
    full_name = full_name.strip()
    email = email.strip().lower()
    employee_id = employee_id.strip()
    if not full_name or len(full_name) > 120:
        return await register_page(request, error="Enter a name of at most 120 characters.")
    if not email or len(email) > 120 or "@" not in email:
        return await register_page(request, error="Enter a valid email address.")
    if not employee_id or len(employee_id) > 60:
        return await register_page(request, error="Enter an employee ID of at most 60 characters.")
    if len(password) < 12 or len(password) > 1024:
        return await register_page(request, error="Password must be between 12 and 1024 characters.")
    if password != password_confirmation:
        return await register_page(request, error="Passwords do not match.")

    user = User(
        full_name=full_name,
        email=email,
        employee_id=employee_id,
        hashed_password=_hash_password(password),
        role=UserRole.OFFICER,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return await register_page(
            request,
            error="That email address or employee ID is already registered.",
        )

    return RedirectResponse("/login?registered=true", status_code=303)


@app.post("/login")
async def authenticate_user(
    request: Request,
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
    return RedirectResponse("/dashboard", status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request, db: Session = Depends(get_db)):
    user_id = request.session.get("user_id")
    user = db.get(User, user_id) if user_id is not None else None
    if user is None:
        request.session.clear()
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse(
        request,
        "home/dashboard.html",
        {"user": user, "csrf_token": _csrf_token(request)},
    )


@app.post("/logout")
async def logout(request: Request, csrf_token: str = Form(...)):
    if not _csrf_is_valid(request, csrf_token):
        return PlainTextResponse("Invalid or expired form token.", status_code=400)
    request.session.clear()
    return RedirectResponse("/", status_code=303)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
