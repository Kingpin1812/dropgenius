"""S2: at most two argon2 password checks run at once (each costs ~64 MB and CPU)."""

import threading
import time

import pytest

from app.services import auth as auth_service


def test_password_checks_are_capped_concurrently(monkeypatch: pytest.MonkeyPatch) -> None:
    lock = threading.Lock()
    running = peak = 0

    def slow_verify(password: str, password_hash: str) -> bool:
        nonlocal running, peak
        with lock:
            running += 1
            peak = max(peak, running)
        time.sleep(0.05)
        with lock:
            running -= 1
        return False

    monkeypatch.setattr(auth_service, "verify_password", slow_verify)
    threads = [
        threading.Thread(target=auth_service.check_password, args=("pw", "hash")) for _ in range(6)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak == auth_service.PASSWORD_CHECK_SLOTS == 2


def test_password_check_gives_up_when_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    slots = threading.BoundedSemaphore(1)
    slots.acquire()  # someone else holds the only slot
    monkeypatch.setattr(auth_service, "_password_slots", slots)
    with pytest.raises(auth_service.LoginBusy):
        auth_service.check_password("pw", "hash", wait_seconds=0.01)
