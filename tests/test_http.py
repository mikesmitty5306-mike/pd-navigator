import io
import urllib.error
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

from pdnav import http


def test_retry_after_http_date(monkeypatch):
    times = []

    class Resp(io.BytesIO):
        headers = {}

    responses = iter(
        [
            urllib.error.HTTPError(
                "https://test",
                429,
                "slow",
                {"Retry-After": format_datetime(datetime.now(timezone.utc) + timedelta(seconds=2))},
                None,
            ),
            Resp(b"ok"),
        ]
    )

    def urlopen(*a, **kw):
        r = next(responses)
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(http.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(http.time, "sleep", times.append)
    assert http.get("https://test") == b"ok" and 0 <= times[0] <= 2


def test_partial_network_read_retried(monkeypatch):
    from http.client import IncompleteRead

    class Resp(io.BytesIO):
        headers = {}

    replies = iter([IncompleteRead(b"partial"), Resp(b"complete")])

    def urlopen(*a, **kwargs):
        result = next(replies)
        if isinstance(result, Exception):
            raise result
        return result

    monkeypatch.setattr(http.urllib.request, "urlopen", urlopen)
    monkeypatch.setattr(http.time, "sleep", lambda _: None)
    assert http.get("https://example.invalid") == b"complete"
