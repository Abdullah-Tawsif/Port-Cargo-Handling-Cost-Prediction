"""FastAPI application: serves Jinja2 templates and static files for the
Port Cargo Handling & Cost Estimation System.

Placeholder routes are provided for the landing page, login, and register pages.
"""

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

app = FastAPI(title="Port Cargo Handling & Cost Estimation System")

# Mount static files so url_for('static', path=...) resolves correctly.
app.mount("/static", StaticFiles(directory="static"), name="static")

templates = Jinja2Templates(directory="templates")


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    """Landing page describing the system and its two user roles."""
    return templates.TemplateResponse("home/index.html", {"request": request})


@app.get("/login", response_class=HTMLResponse)
async def login(request: Request):
    """Login page with a glassmorphism card and role selector."""
    return templates.TemplateResponse("auth/login.html", {"request": request})


@app.get("/register", response_class=HTMLResponse)
async def register(request: Request):
    """Placeholder registration page (uses the login template shell)."""
    return templates.TemplateResponse("auth/login.html", {"request": request})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
