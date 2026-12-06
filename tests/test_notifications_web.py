from pdnav import alerts
from pdnav.storage import Store
from pdnav.web.app import create_app


def test_phone_setup_pause_resume(tmp_path, monkeypatch):
    path = tmp_path / "web.db"
    client = create_app(path).test_client()
    assert client.post("/setup/start", headers={"Origin": "https://unrelated.invalid"}).status_code == 403
    assert client.post("/setup/start").status_code == 302
    assert b"data:image/svg+xml" in client.get("/setup").data
    sent = []
    monkeypatch.setattr(alerts.Ntfy, "send", lambda self, title, body: sent.append(body))
    assert client.post("/setup/test").status_code == 302 and len(sent) == 1
    s = Store(path)
    client.post("/setup/pause")
    assert alerts.setting(s, "paused") == "1"
    client.post("/setup/resume")
    assert alerts.setting(s, "paused") == "0"
    assert client.get("/digest").status_code == 200


def test_email_has_unsubscribe_without_network(monkeypatch):
    from email.message import EmailMessage

    received = []

    class SMTP:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def starttls(self, **kwargs):
            pass

        def send_message(self, msg: EmailMessage):
            received.append(msg)

    monkeypatch.setattr(alerts.smtplib, "SMTP", SMTP)
    for key, value in {
        "SMTP_HOST": "localhost",
        "SMTP_FROM": "sender@example.invalid",
        "SMTP_TO": "receiver@example.invalid",
        "SMTP_USER": "",
    }.items():
        monkeypatch.setenv(key, value)
    alerts.Email().send("Weekly digest", "A research update.")
    assert "Unsubscribe" in received[0].get_content()
