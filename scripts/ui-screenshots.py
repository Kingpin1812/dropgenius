"""Screenshots of DropGenius (dashboard) or DropShop (shop + admin) in light and dark mode, on
desktop and phone (Phases 12 and 12b).

Run from the repo root, in PowerShell:

    .\\.tools-venv\\Scripts\\python.exe scripts\\ui-screenshots.py                 # the dashboard
    .\\.tools-venv\\Scripts\\python.exe scripts\\ui-screenshots.py --target shop   # DropShop

First run only (creates the git-ignored tools folder and installs Playwright 1.65.3; it drives your
installed Microsoft Edge, so no browser is downloaded). pip needs the full path after --python:

    .\\backend\\.venv\\Scripts\\python.exe -m venv .tools-venv
    $tools = "$PWD\\.tools-venv\\Scripts\\python.exe"
    .\\backend\\.venv\\Scripts\\python.exe -m pip --python $tools install "playwright==1.65.3"

What it does:
- starts the target's API and website (dashboard: 8010 + 3000; shop: 8020 + 3100) and stops both
  at the end;
- makes a temporary admin "ui-shot-<time>@example.org" with a random password that lives only in
  this process (never printed or written to disk), in your LOCAL dev database (clearly named test
  records, like scripts/e2e-check.ps1). Neither website has a delete button for admins, so each
  run adds one, which nobody can log in as afterwards;
- uses one test product with a 120-character unbroken name: made on the first run, reused after.
  In DropShop it is a draft (SKU UICHECK-LONG), so shoppers never see it;
- saves PNGs of every main page, light and dark, at 1280x800 and 375x812, plus a keyboard-focus
  picture, to %TEMP%\\dropgenius-ui-<time>\\ or %TEMP%\\dropshop-ui-<time>\\.
  Nothing leaves this PC.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page, sync_playwright
from playwright.sync_api import TimeoutError as PlaywrightTimeout

REPO = Path(__file__).resolve().parent.parent
SIZES = {"desktop": (1280, 800), "phone": (375, 812)}
SCHEMES = ("light", "dark")
UI_PREFIX = "UiCheck"
UI_CATEGORY = "UI check"  # dashboard products
UI_SKU = "UICHECK-LONG"  # DropShop products
LONG_TAIL = "Supercalifragilisticexpialidocious" * 4


@dataclass(frozen=True)
class Target:
    name: str
    api_dir: Path
    web_dir: Path
    api_port: int
    web_port: int
    uvicorn_app: list[str]  # after "-m uvicorn"
    web_env_var: str
    create_admin: str  # python -c code; reads UI_SHOT_EMAIL / UI_SHOT_PW from the environment
    web_login_path: str
    after_login_path: str
    focus_path: str
    # (api, token) -> ({picture name: path}, which test product was used)
    pages: Callable[[str, str], tuple[dict[str, str], str]]

    @property
    def api(self) -> str:
        return f"http://127.0.0.1:{self.api_port}"

    @property
    def web(self) -> str:
        return f"http://127.0.0.1:{self.web_port}"

    @property
    def python(self) -> Path:
        return self.api_dir / ".venv" / "Scripts" / "python.exe"


def make_admin_code(module: str, settings_mod: str, db_mod: str, url: str) -> str:
    return (
        f"import os; from {module}.cli import run_create_admin; "
        f"from {settings_mod} import get_settings; "
        f"from {db_mod} import make_engine, make_session_factory; "
        f"db = make_session_factory(make_engine(get_settings().{url}))(); "
        "raise SystemExit(run_create_admin(db, os.environ['UI_SHOT_EMAIL'], "
        "os.environ['UI_SHOT_PW'], os.environ['UI_SHOT_PW']))"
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


def call_json(url: str, body: dict | None = None, token: str | None = None) -> object:
    """GET (no body) or POST (body) to the local API and return the parsed JSON."""
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    method = "GET" if body is None else "POST"
    request = urllib.request.Request(url, data, headers, method=method)  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310 - fixed local URL
        return json.loads(response.read())


def find_ui_product(products: list[dict]) -> dict | None:
    """The newest earlier dashboard test product, so runs reuse one instead of adding more."""
    for item in products:
        name = item.get("name") or ""
        if item.get("category") == UI_CATEGORY and name.startswith(UI_PREFIX):
            return item
    return None


def find_shop_ui_product(products: list[dict]) -> dict | None:
    """The earlier DropShop test product (found by its fixed SKU), so runs reuse it."""
    return next((item for item in products if item.get("sku") == UI_SKU), None)


def long_name(stamp: str) -> str:
    return (f"{UI_PREFIX}{stamp}" + LONG_TAIL)[:120]


NO_PRODUCT_NOTE = "no test product touched"


def product_note(product: dict, *, created: bool) -> str:
    """One line for the closing message: which test product this run used."""
    return f"{'new' if created else 'reused'} test product '{product['name'][:30]}...'"


def dashboard_pages(api: str, token: str) -> tuple[dict[str, str], str]:
    product = find_ui_product(call_json(f"{api}/api/v1/products?limit=100", token=token))
    created = product is None
    if product is None:
        new = {"name": long_name(datetime.now().strftime("%Y%m%d%H%M%S")), "category": UI_CATEGORY}
        product = call_json(f"{api}/api/v1/products", new, token)
    note = product_note(product, created=created)
    return {
        "research": "/research",
        "products": "/products",
        "product-detail": f"/products/{product['id']}",
        "suppliers": "/suppliers",
        "pricing": "/settings/pricing",
        "approvals": "/approvals",
        "analytics": "/analytics",
        "evaluations": "/evaluations",
    }, note


def shop_pages(api: str, token: str) -> tuple[dict[str, str], str]:
    admin = f"{api}/api/v1/admin/products"
    product = find_shop_ui_product(call_json(f"{admin}?q={UI_PREFIX}&limit=200", token=token))
    created = product is None
    if product is None:
        new = {
            "sku": UI_SKU,
            "name": long_name(datetime.now().strftime("%Y%m%d%H%M%S")),
            "description": "UI check product. A draft: shoppers never see it.",
            "price": "999.00",
            "stock": 0,
            "status": "draft",
        }
        product = call_json(admin, new, token)
    pages = {"shop": "/", "cart": "/cart"}
    published = call_json(f"{api}/api/v1/store/products?limit=1")
    if published:
        pages["shop-product"] = f"/products/{published[0]['id']}"
    pages |= {
        "admin-products": "/admin/products",
        "admin-product-detail": f"/admin/products/{product['id']}",
        "admin-orders": "/admin/orders",
        "admin-api-keys": "/admin/api-keys",
    }
    return pages, product_note(product, created=created)


TARGETS = {
    "dashboard": Target(
        name="dropgenius",
        api_dir=REPO / "backend",
        web_dir=REPO / "frontend",
        api_port=8010,
        web_port=3000,
        uvicorn_app=["app.main:app"],
        web_env_var="DROPGENIUS_API_URL",
        create_admin=make_admin_code(
            "app", "app.core.config", "app.db.session", "database_url.get_secret_value()"
        ),
        web_login_path="/login",
        after_login_path="/research",
        focus_path="/products",
        pages=dashboard_pages,
    ),
    "shop": Target(
        name="dropshop",
        api_dir=REPO / "shop" / "api",
        web_dir=REPO / "shop" / "web",
        api_port=8020,
        web_port=3100,
        uvicorn_app=["dropshop.main:create_app", "--factory"],
        web_env_var="DROPSHOP_API_URL",
        create_admin=make_admin_code("dropshop", "dropshop.config", "dropshop.db", "database_url"),
        web_login_path="/admin/login",
        after_login_path="/admin/products",
        focus_path="/",
        pages=shop_pages,
    ),
}
LOGIN_API = {"dashboard": "/api/v1/auth/login", "shop": "/api/v1/admin/login"}
TOKEN_FIELD = {"dashboard": "access_token", "shop": "token"}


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


def take_pictures(t: Target, email: str, password: str, pages: dict[str, str], out: Path) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge")
        # Log in once through the real form, then reuse the session cookie everywhere.
        first = browser.new_context(viewport={"width": 1280, "height": 800})
        page = first.new_page()
        page.goto(f"{t.web}{t.web_login_path}", timeout=120_000)
        page.fill("input[name=email]", email)
        page.fill("input[name=password]", password)
        page.get_by_role("button", name="Log in").click()
        page.wait_for_url(f"{t.web}{t.after_login_path}", timeout=60_000)
        session = first.storage_state()
        first.close()

        for scheme in SCHEMES:
            for size, (width, height) in SIZES.items():
                viewport = {"width": width, "height": height}
                anon = browser.new_context(color_scheme=scheme, viewport=viewport)
                login_png = out / f"{scheme}-{size}-login.png"
                shoot(anon.new_page(), f"{t.web}{t.web_login_path}", login_png)
                anon.close()
                ctx = browser.new_context(
                    color_scheme=scheme, viewport=viewport, storage_state=session
                )
                page = ctx.new_page()
                for name, path in pages.items():
                    shoot(page, f"{t.web}{path}", out / f"{scheme}-{size}-{name}.png")
                if size == "desktop":
                    page.goto(f"{t.web}{t.focus_path}", wait_until="load")
                    page.wait_for_timeout(1_000)
                    for _ in range(3):
                        page.keyboard.press("Tab")
                    page.screenshot(path=str(out / f"{scheme}-{size}-keyboard-focus.png"))
                ctx.close()
        browser.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target", choices=sorted(TARGETS), default="dashboard")
    target_key = parser.parse_args(argv).target
    t = TARGETS[target_key]

    for port in (t.api_port, t.web_port):
        if port_busy(port):
            print(f"Port {port} is already in use. Stop whatever uses it and run this again.")
            return 1
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    out = Path(os.environ.get("TEMP", ".")) / f"{t.name}-ui-{stamp}"
    out.mkdir(parents=True)

    email = f"ui-shot-{stamp}@example.org"
    password = secrets.token_urlsafe(24)
    admin_env = {**os.environ, "UI_SHOT_EMAIL": email, "UI_SHOT_PW": password}
    create = [str(t.python), "-c", t.create_admin]
    made = subprocess.run(create, cwd=t.api_dir, env=admin_env, capture_output=True, text=True)  # noqa: S603
    if made.returncode != 0:
        detail = (made.stdout + made.stderr).strip().splitlines()[-1:] or ["no output"]
        print(f"Could not create the temporary admin (is PostgreSQL running?): {detail[0]}")
        return 1

    logs = [open(out / name, "w", encoding="utf-8") for name in ("api.log", "web.log")]  # noqa: SIM115
    api = web = None
    note = NO_PRODUCT_NOTE
    try:
        uvicorn = [str(t.python), "-m", "uvicorn", *t.uvicorn_app, "--host", "127.0.0.1"]
        uvicorn += ["--port", str(t.api_port)]
        api = subprocess.Popen(uvicorn, cwd=t.api_dir, stdout=logs[0], stderr=subprocess.STDOUT)  # noqa: S603
        npm = [shutil.which("npm.cmd") or "npm.cmd", "run", "dev"]
        web_env = {**os.environ, t.web_env_var: t.api}
        web_out = {"stdout": logs[1], "stderr": subprocess.STDOUT}
        web = subprocess.Popen(npm, cwd=t.web_dir, env=web_env, **web_out)  # noqa: S603
        if not wait_http(f"{t.api}/health", 120) or not wait_http(
            f"{t.web}{t.web_login_path}", 180
        ):
            print(f"The servers did not start. Logs: {out}")
            return 1

        login = {"email": email, "password": password}
        token = call_json(f"{t.api}{LOGIN_API[target_key]}", login)[TOKEN_FIELD[target_key]]
        pages, note = t.pages(t.api, token)
        take_pictures(t, email, password, pages, out)
    finally:
        stop(web)
        stop(api)
        for log in logs:
            log.close()
        password = ""
        # Printed on failures too: the admin exists from here on, whatever happened next.
        print(f"Test records in the {t.name} dev database: admin {email}; {note}")

    shots = sorted(out.glob("*.png"))
    print(f"{len(shots)} screenshots in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
