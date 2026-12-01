"""FastAPI application for the Port Cargo Handling Cost Estimation System.

Roles:
- COO (admin): reviews estimations and manages employee accounts.
- Officer/Executive: calculates vessel handling cost estimations.

There is no self-registration: employee accounts are created by the COO
from the admin user-management page and handed to each employee.
"""

import base64
import hashlib
import hmac
import logging
import os
import secrets
from urllib.parse import quote

from fastapi import Depends, FastAPI, Form, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from database import get_db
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

EMPLOYEE_ID_PREFIX = "EMP-"


def _next_employee_id(db: Session) -> str:
    """Generate the next sequential employee ID, e.g. EMP-00007."""
    numbers = []
    for (employee_id,) in db.query(User.employee_id).all():
        digits = "".join(ch for ch in employee_id if ch.isdigit())
        if digits:
            numbers.append(int(digits))
    next_number = max(numbers, default=1) + 1
    return f"{EMPLOYEE_ID_PREFIX}{next_number:05d}"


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


def _current_user(request: Request, db: Session) -> User | None:
    user_id = request.session.get("user_id")
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        return None
    return user


@app.get("/", response_class=HTMLResponse)
async def home(request: Request, db: Session = Depends(get_db)):
    """Public landing page describing the system and its two roles."""
    return templates.TemplateResponse(
        request,
        "home/index.html",
        {"user": _current_user(request, db)},
    )


@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request, error: str | None = None, next: str | None = None):
    return templates.TemplateResponse(
        request,
        "auth/login.html",
        {
            "csrf_token": _csrf_token(request),
            "error": error,
            "next": next or "",
        },
    )


@app.post("/login")
async def authenticate_user(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    role: str = Form(...),
    csrf_token: str = Form(...),
    next: str = Form(""),
    db: Session = Depends(get_db),
):
    if not _csrf_is_valid(request, csrf_token):
        return await login_page(request, error="Your form expired. Please try again.", next=next)

    identifier = username.strip()
    user = (
        db.query(User)
        .filter(
            (User.username == identifier)
            | (User.email == identifier.lower())
            | (User.employee_id == identifier)
        )
        .first()
    )
    if user is None or not user.is_active or not _password_matches(password, user.password_hash):
        return await login_page(request, error="Invalid credentials. Please try again.", next=next)

    # The chosen role tab must match the account's stored role.
    if role == "coo" and user.role != UserRole.COO.value:
        return await login_page(request, error="This account is not an Admin / COO account.", next=next)
    if role == "officer" and user.role != UserRole.OFFICER.value:
        return await login_page(request, error="This account is not an Officer / Executive account.", next=next)

    request.session.clear()
    request.session["user_id"] = user.id
    request.session["csrf_token"] = _csrf_token(request)

    # Open redirects are prevented by only allowing internal destinations.
    destination = "/admin/dashboard" if user.role == UserRole.COO.value else "/dashboard"
    if next.startswith("/") and not next.startswith("//"):
        destination = next
    return RedirectResponse(destination, status_code=303)


@app.get("/admin/dashboard", response_class=HTMLResponse)
async def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    """COO overview: team stats, estimation activity and quick links."""
    user = _current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO.value:
        return RedirectResponse("/dashboard", status_code=303)

    officers = db.query(User).filter(User.role == UserRole.OFFICER.value).count()
    coos = db.query(User).filter(User.role == UserRole.COO.value).count()
    stats = {
        "officers": officers,
        "coos": coos,
        "total": officers + coos,
    }
    return templates.TemplateResponse(
        request,
        "home/admin_dashboard.html",
        {"user": user, "stats": stats, "csrf_token": _csrf_token(request)},
    )


@app.get("/admin/users", response_class=HTMLResponse)
async def admin_users(request: Request, db: Session = Depends(get_db), created: str | None = None):
    """COO user management: create new employee accounts and list the team."""
    user = _current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user.role != UserRole.COO.value:
        return RedirectResponse("/dashboard", status_code=303)

    employees = db.query(User).order_by(User.id).all()
    return templates.TemplateResponse(
        request,
        "home/admin_users.html",
        {
            "user": user,
            "employees": employees,
            "next_employee_id": _next_employee_id(db),
            "created_username": created,
            "csrf_token": _csrf_token(request),
        },
    )


@app.post("/admin/users")
async def create_employee(
    request: Request,
    full_name: str = Form(...),
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    role: str = Form("Officer/Executive"),
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    """COO action: provision a new employee account."""
    user = _current_user(request, db)
    if user is None or user.role != UserRole.COO.value:
        return PlainTextResponse("Forbidden", status_code=403)
    if not _csrf_is_valid(request, csrf_token):
        return RedirectResponse("/admin/users", status_code=303)

    full_name = full_name.strip()
    username = username.strip().lower()
    email = email.strip().lower()
    employee_id = _next_employee_id(db)

    invalid_redirect = "/admin/users"
    if role not in (UserRole.COO.value, UserRole.OFFICER.value):
        return RedirectResponse(invalid_redirect, status_code=303)
    if not full_name or len(full_name) > 120:
        return RedirectResponse(invalid_redirect, status_code=303)
    if not username or len(username) > 60 or not username.replace("-", "").replace("_", "").isalnum():
        return RedirectResponse(invalid_redirect, status_code=303)
    if not email or len(email) > 120 or "@" not in email:
        return RedirectResponse(invalid_redirect, status_code=303)
    if len(password) < 8 or len(password) > 1024:
        return RedirectResponse(invalid_redirect, status_code=303)

    new_user = User(
        full_name=full_name,
        username=username,
        email=email,
        employee_id=employee_id,
        password_hash=_hash_password(password),
        role=role,
    )
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return RedirectResponse(invalid_redirect, status_code=303)

    return RedirectResponse(f"/admin/users?created={quote(username)}", status_code=303)


@app.post("/admin/users/{user_id}/delete")
async def delete_employee(
    user_id: int,
    request: Request,
    csrf_token: str = Form(...),
    db: Session = Depends(get_db),
):
    """COO action: deactivate an employee account (kept for audit safety)."""
    actor = _current_user(request, db)
    if actor is None or actor.role != UserRole.COO.value:
        return PlainTextResponse("Forbidden", status_code=403)
    if not _csrf_is_valid(request, csrf_token):
        return RedirectResponse("/admin/users", status_code=303)
    if user_id == actor.id:
        return RedirectResponse("/admin/users", status_code=303)

    target = db.get(User, user_id)
    if target is not None:
        target.is_active = False
        db.commit()
    return RedirectResponse("/admin/users", status_code=303)


@app.get("/dashboard", response_class=HTMLResponse)
async def officer_dashboard(request: Request, db: Session = Depends(get_db)):
    """Officer/Executive workspace: estimation tools and recent work."""
    user = _current_user(request, db)
    if user is None:
        return RedirectResponse("/login", status_code=303)
    if user.role == UserRole.COO.value:
        return RedirectResponse("/admin/dashboard", status_code=303)
    return templates.TemplateResponse(
        request,
        "home/officer_dashboard.html",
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
