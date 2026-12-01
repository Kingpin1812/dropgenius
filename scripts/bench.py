"""Measure API latency under concurrent users (Phase 10). Read-only: it only sends GETs
after one login.

Run it against a backend that is already running, with the backend's venv:

    $env:BENCH_EMAIL = "you@example.com"; $env:BENCH_PASSWORD = "..."   # an existing user
    backend\\.venv\\Scripts\\python.exe scripts\\bench.py --users 10 --requests 200

The password is read from the environment and never printed.
"""

import argparse
import os
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import httpx

ENDPOINTS = ["/health", "/api/v1/products", "/api/v1/research/runs", "/api/v1/approvals"]


def percentile(values: list[float], pct: int) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, -(-pct * len(ordered) // 100))
    return ordered[rank - 1]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--base", default="http://127.0.0.1:8010")
    parser.add_argument("--users", type=int, default=10, help="concurrent users")
    parser.add_argument("--requests", type=int, default=200, help="requests per endpoint")
    args = parser.parse_args()
    host = httpx.URL(args.base).host
    if httpx.URL(args.base).scheme != "https" and host not in ("127.0.0.1", "localhost"):
        print("Refusing to send a password over plain http to another machine.", file=sys.stderr)
        return 2
    email, password = os.environ.get("BENCH_EMAIL"), os.environ.get("BENCH_PASSWORD")
    if not email or not password:
        print("Set BENCH_EMAIL and BENCH_PASSWORD (an existing user).", file=sys.stderr)
        return 2

    with httpx.Client(base_url=args.base, timeout=30) as client:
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
            for path in ENDPOINTS:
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
