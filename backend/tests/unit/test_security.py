from app.core.security import hash_password, hash_token, new_session_token, verify_password


def test_hash_and_verify_roundtrip() -> None:
    h = hash_password("correct horse battery")
    assert h.startswith("$argon2id$")
    assert verify_password("correct horse battery", h)
    assert not verify_password("wrong password!!", h)


def test_verify_password_garbage_hash_is_false() -> None:
    assert verify_password("anything at all", "not-a-hash") is False


def test_session_token_is_random_and_hash_is_stable() -> None:
    a, b = new_session_token(), new_session_token()
    assert a != b
    assert len(a) >= 43
    assert hash_token(a) == hash_token(a)
    assert len(hash_token(a)) == 64
    assert hash_token(a) != a
