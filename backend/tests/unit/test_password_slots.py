"""S2: at most two argon2 password checks run at once (each costs ~64 MB and CPU)."""

import threading
import time

import pytest

from app.services import auth as auth_service


def test_password_checks_are_capped_concurrently() -> None:
    lock = threading.Lock()
    running = peak = 0

    def login_like() -> None:
        nonlocal running, peak
        with auth_service.password_slot():
            with lock:
                running += 1
                peak = max(peak, running)
            time.sleep(0.05)
            with lock:
                running -= 1

    threads = [threading.Thread(target=login_like) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert peak == auth_service.PASSWORD_CHECK_SLOTS == 2


def test_password_check_gives_up_when_busy(monkeypatch: pytest.MonkeyPatch) -> None:
    slots = threading.BoundedSemaphore(1)
    slots.acquire()  # someone else holds the only slot
    monkeypatch.setattr(auth_service, "_password_slots", slots)
    with pytest.raises(auth_service.LoginBusy), auth_service.password_slot(wait_seconds=0.01):
        pass


def test_slot_is_released_when_the_check_raises() -> None:
    with pytest.raises(RuntimeError), auth_service.password_slot():
        raise RuntimeError("boom")
    # Both slots must be free again.
    with (
        auth_service.password_slot(wait_seconds=0.01),
        auth_service.password_slot(wait_seconds=0.01),
    ):
        pass
