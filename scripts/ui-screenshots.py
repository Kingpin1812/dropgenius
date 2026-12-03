"""Screenshots of the DropGenius dashboard in light and dark mode, on desktop and phone (Phase 12).

Run from the repo root, in PowerShell:

    .\\.tools-venv\\Scripts\\python.exe scripts\\ui-screenshots.py

First run only (creates the git-ignored tools folder and installs Playwright 1.65.3; it drives your
installed Microsoft Edge, so no browser is downloaded). pip needs the full path after --python:

    .\\backend\\.venv\\Scripts\\python.exe -m venv .tools-venv
    $tools = "$PWD\\.tools-venv\\Scripts\\python.exe"
    .\\backend\\.venv\\Scripts\\python.exe -m pip --python $tools install "playwright==1.65.3"

What it does:
- starts the backend on 8010 and the dashboard (`npm run dev`) on 3000, and stops both at the end;
- makes a temporary admin "ui-shot-<time>@example.org" with a random password that lives only in
  this process (never printed or written to disk), and one product with a 120-character unbroken
  name, in your LOCAL dev database (clearly named test records, like scripts/e2e-check.ps1);
- saves PNGs of every main page, light and dark, at 1280x800 and 375x812, plus a keyboard-focus
  picture, to %TEMP%\\dropgenius-ui-<time>\\. Nothing leaves this PC.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

REPO = Path(__file__).resolve().parent.parent
BACKEND = REPO / "backend"
FRONTEND = REPO / "frontend"
BACKEND_PY = BACKEND / ".venv" / "Scripts" / "python.exe"
API = "http://127.0.0.1:8010"
WEB = "http://127.0.0.1:3000"
SIZES = {"desktop": (1280, 800), "phone": (375, 812)}
SCHEMES = ("light", "dark")
CREATE_ADMIN = (
    "import os; from app.cli import run_create_admin; from app.core.config import get_settings; "
    "from app.db.session import make_engine, make_session_factory; "
    "db = make_session_factory(make_engine(get_settings().database_url.get_secret_value()))(); "
    "raise SystemExit(run_create_admin(db, os.environ['UI_SHOT_EMAIL'], os.environ['UI_SHOT_PW'], "
    "os.environ['UI_SHOT_PW']))"
)


def port_busy(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def wait_http(url: str, seconds: int) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=10):  # noqa: S310 - fixed local URL
                return True
        except OSError:
            time.sleep(1)
    return False


def post_json(url: str, body: dict, token: str | None = None) -> dict:
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed local URL
        return json.loads(response.read())


def stop(proc: subprocess.Popen | None) -> None:
    if proc and proc.poll() is None:
        # /T stops the whole tree (npm starts node children).
        kill = [shutil.which("taskkill") or "taskkill", "/PID", str(proc.pid), "/T", "/F"]
        subprocess.run(kill, capture_output=True, check=False)  # noqa: S603


def shoot(page: Page, url: str, path: Path) -> None:
    page.goto(url, wait_until="load", timeout=120_000)  # the first visit compiles the page
    try:  # some pages keep polling, so "network idle" may never come
        page.wait_for_load_state("networkidle", timeout=8_000)
    except PlaywrightTimeout:
        pass
    page.wait_for_timeout(400)  # let fonts and transitions settle
    page.screenshot(path=str(path), full_page=True)


def main() -> int:
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    out = Path(os.environ.get("TEMP", ".")) / f"dropgenius-ui-{stamp}"
    out.mkdir(parents=True)
    for port in (8010, 3000):
        if port_busy(port):
            print(f"Port {port} is already in use. Stop whatever uses it and run this again.")
            return 1

    email = f"ui-shot-{stamp}@example.org"
    password = secrets.token_urlsafe(24)
    admin_env = {**os.environ, "UI_SHOT_EMAIL": email, "UI_SHOT_PW": password}
    create = [str(BACKEND_PY), "-c", CREATE_ADMIN]
    made = subprocess.run(create, cwd=BACKEND, env=admin_env, capture_output=True, text=True)  # noqa: S603
    if made.returncode != 0:
        detail = (made.stdout + made.stderr).strip().splitlines()[-1:] or ["no output"]
        print(f"Could not create the temporary admin (is PostgreSQL running?): {detail[0]}")
        return 1

    logs = [open(out / name, "w", encoding="utf-8") for name in ("backend.log", "dashboard.log")]  # noqa: SIM115
    api = web = None
    try:
        uvicorn = [str(BACKEND_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1"]
        uvicorn += ["--port", "8010"]
        api = subprocess.Popen(uvicorn, cwd=BACKEND, stdout=logs[0], stderr=subprocess.STDOUT)  # noqa: S603
        npm = [shutil.which("npm.cmd") or "npm.cmd", "run", "dev"]
        web_env = {**os.environ, "DROPGENIUS_API_URL": API}
        web_out = {"stdout": logs[1], "stderr": subprocess.STDOUT}
        web = subprocess.Popen(npm, cwd=FRONTEND, env=web_env, **web_out)  # noqa: S603
        if not wait_http(f"{API}/health", 120) or not wait_http(f"{WEB}/login", 180):
            print(f"The servers did not start. Logs: {out}")
            return 1

        token = post_json(f"{API}/api/v1/auth/login", {"email": email, "password": password})[
            "access_token"
        ]
        long_name = (f"UiCheck{stamp}" + "Supercalifragilisticexpialidocious" * 4)[:120]
        product = post_json(
            f"{API}/api/v1/products", {"name": long_name, "category": "UI check"}, token
        )
        pages = {
            "research": "/research",
            "products": "/products",
            "product-detail": f"/products/{product['id']}",
            "suppliers": "/suppliers",
            "pricing": "/settings/pricing",
            "approvals": "/approvals",
            "analytics": "/analytics",
            "evaluations": "/evaluations",
        }

        with sync_playwright() as p:
            browser = p.chromium.launch(channel="msedge")
            # Log in once through the real form, then reuse the session cookie everywhere.
            first = browser.new_context(viewport={"width": 1280, "height": 800})
            page = first.new_page()
            page.goto(f"{WEB}/login")
            page.fill("input[name=email]", email)
            page.fill("input[name=password]", password)
            page.get_by_role("button", name="Log in").click()
            page.wait_for_url(f"{WEB}/research", timeout=60_000)
            session = first.storage_state()
            first.close()

            for scheme in SCHEMES:
                for size, (width, height) in SIZES.items():
                    viewport = {"width": width, "height": height}
                    anon = browser.new_context(color_scheme=scheme, viewport=viewport)
                    shoot(anon.new_page(), f"{WEB}/login", out / f"{scheme}-{size}-login.png")
                    anon.close()
                    ctx = browser.new_context(
                        color_scheme=scheme, viewport=viewport, storage_state=session
                    )
                    page = ctx.new_page()
                    for name, path in pages.items():
                        shoot(page, f"{WEB}{path}", out / f"{scheme}-{size}-{name}.png")
                    if size == "desktop":
                        page.goto(f"{WEB}/products", wait_until="load")
                        page.wait_for_timeout(1_000)
                        for _ in range(3):
                            page.keyboard.press("Tab")
                        page.screenshot(path=str(out / f"{scheme}-{size}-keyboard-focus.png"))
                    ctx.close()
            browser.close()
    finally:
        stop(web)
        stop(api)
        for log in logs:
            log.close()
        password = ""

    shots = sorted(out.glob("*.png"))
    print(f"{len(shots)} screenshots in {out}")
    print(f"Test records left in the dev database: user {email}, product '{long_name[:30]}...'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
