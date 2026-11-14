from app.research.http import clip, safe_url


def test_safe_url_rules() -> None:
    assert safe_url("https://example.com/a?b=1") == "https://example.com/a?b=1"
    assert safe_url("http://example.com") == "http://example.com"
    for bad in [
        "javascript:alert(1)",
        "data:text/html,hi",
        "ftp://example.com/x",
        "//example.com",
        "http://",
        "https://example.com/" + "a" * 1000,
        "",
        None,
    ]:
        assert safe_url(bad) is None, bad


def test_clip_truncates_and_strips_controls() -> None:
    assert clip("a\x00b" + "x" * 50, 5) == "abxxx"
    assert clip("   ", 10) is None
    assert clip(None, 10) is None
