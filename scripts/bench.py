"""Measure API latency under concurrent users (Phase 10). Read-only: it only sends GETs
after one login.

Run it against a backend that is already running, with the backend's venv:

    $env:BENCH_EMAIL = "you@example.com"; $env:BENCH_PASSWORD = "..."   # an existing user
    backend\\.venv\\Scripts\\python.exe scripts\\bench.py --users 10 --requests 200

The password is read from the environment and never printed.

The DropShop storefront (Phase 11b) needs no login: it reads the public catalog only.

    backend\\.venv\\Scripts\\python.exe scripts\\bench.py --target shop --users 20 --requests 200
"""

import argparse
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

ENDPOINTS = ["/health", "/api/v1/products", "/api/v1/research/runs", "/api/v1/approvals"]
SHOP_ENDPOINTS = ["/health", "/api/v1/store/products"]
DEFAULT_BASE = {"dropgenius": "http://127.0.0.1:8010", "shop": "http://127.0.0.1:8020"}


def percentile(values: list[float], pct: int) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, -(-pct * len(ordered) // 100))
    return ordered[rank - 1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--target", choices=["dropgenius", "shop"], default="dropgenius")
    parser.add_argument("--base", default=None, help="default: 8010 (dropgenius) or 8020 (shop)")
    parser.add_argument("--users", type=int, default=10, help="concurrent users")
    parser.add_argument("--requests", type=int, default=200, help="requests per endpoint")
    args = parser.parse_args()
    base = args.base or DEFAULT_BASE[args.target]
    endpoints = SHOP_ENDPOINTS if args.target == "shop" else ENDPOINTS
    headers: dict[str, str] = {}

    with httpx.Client(base_url=base, timeout=30) as client:
        if args.target == "dropgenius":
            host = httpx.URL(base).host
            if httpx.URL(base).scheme != "https" and host not in ("127.0.0.1", "localhost"):
                print(
                    "Refusing to send a password over plain http to another machine.",
                    file=sys.stderr,
                )
                return 2
            email, password = os.environ.get("BENCH_EMAIL"), os.environ.get("BENCH_PASSWORD")
            if not email or not password:
                print("Set BENCH_EMAIL and BENCH_PASSWORD (an existing user).", file=sys.stderr)
                return 2
            login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
            if login.status_code != 200:
                print(f"Login failed: HTTP {login.status_code}", file=sys.stderr)
                return 2
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        def call(path: str) -> tuple[float, bool]:
            started = time.perf_counter()
            try:
                ok = client.get(path, headers=headers).status_code < 400
            except httpx.HTTPError:
                ok = False
            return (time.perf_counter() - started) * 1000, ok

        print(f"{args.users} concurrent users, {args.requests} requests per endpoint")
        header = "".join(f"{h:>9}" for h in ("p50 ms", "p95 ms", "p99 ms", "max ms"))
        print(f"{'endpoint':<26}{'ok':>6}{'errors':>8}{header}")
        with ThreadPoolExecutor(max_workers=args.users) as pool:
            for path in endpoints:
                results = list(pool.map(call, [path] * args.requests))
                times = [t for t, _ in results]
                errors = sum(1 for _, ok in results if not ok)
                print(
                    f"{path:<26}{len(results) - errors:>6}{errors:>8}"
                    f"{statistics.median(times):>9.1f}{percentile(times, 95):>9.1f}"
                    f"{percentile(times, 99):>9.1f}{max(times):>9.1f}"
                )
    return 0


if __name__ == "__main__":
    sys.exit(main())
