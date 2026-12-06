import socket

import pytest

from pdnav import config


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    def forbidden(*args, **kwargs):
        raise AssertionError("Network access in offline suite")

    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)
    monkeypatch.setattr(config, "PROFILE_PATH", tmp_path / "profile.toml")
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "pdnav.sqlite3")
    monkeypatch.setattr(config, "EXPORT_PATH", tmp_path / "snapshot.html")
    monkeypatch.setattr(config, "PUBLISH_CMD", "")
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("NTFY_TOKEN", raising=False)
