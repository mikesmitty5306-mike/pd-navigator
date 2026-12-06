import plistlib
import xml.etree.ElementTree as ET
from pathlib import Path
from types import SimpleNamespace

import pytest

from pdnav import schedule
from pdnav.storage import Store


@pytest.mark.parametrize("system", ["Darwin", "Linux", "Windows", "cron"])
def test_native_scheduler_without_installing(tmp_path, monkeypatch, system):
    s = Store(tmp_path / "db")
    calls = []
    monkeypatch.setattr(schedule.platform, "system", lambda: "Linux" if system == "cron" else system)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(schedule.shutil, "which", lambda name: system != "cron")
    monkeypatch.setattr(
        schedule.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout="", stderr=""),
    )

    def capture(args, **kwargs):
        calls.append(args)
        if "/XML" in args:
            xml = ET.parse(args[args.index("/XML") + 1])
            assert "PT1H" in list(xml.getroot().itertext())
        if args == ["crontab", "-"] and kwargs["input"].strip():
            assert "# pdnav-hourly" in kwargs["input"]
        return ""

    monkeypatch.setattr(schedule, "execute", capture)
    schedule.install_files("install", s)
    if system == "Darwin":
        data = plistlib.loads(next(tmp_path.rglob("*.plist")).read_bytes())
        assert data["StartCalendarInterval"] == {"Minute": 0} and "refresh" in data["ProgramArguments"]
    if system == "Linux":
        assert "OnCalendar=hourly" in next(tmp_path.rglob("*.timer")).read_text()
    schedule.install_files("remove", s)
    assert calls


def test_compose_status_and_removal(monkeypatch, capsys):
    monkeypatch.setenv("PDNAV_SCHEDULER", "compose")
    s = Store(":memory:")
    schedule.schedule(s, "remove")
    schedule.schedule(s, "status")
    assert "disabled" in capsys.readouterr().out
    schedule.schedule(s, "install")
    assert schedule.alerts.setting(s, "compose_enabled") == "1"
