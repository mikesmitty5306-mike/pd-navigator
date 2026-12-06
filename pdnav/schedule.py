"""Install user-owned schedulers without modifying system-wide configuration."""

import os
import platform
import plistlib
import shlex
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring

from . import alerts, config

NAME = "org.pdnav.refresh"


def execute(args, **kwargs):
    return subprocess.run(args, check=True, text=True, capture_output=True, **kwargs).stdout.strip()


def install_files(action, store):
    system = platform.system()
    db = store.conn.execute("PRAGMA database_list").fetchone()["file"]
    args = [sys.executable, "-m", "pdnav", "--db", db, "refresh"]
    work = str(config.APP_DIR)
    if system == "Darwin":
        path = Path.home() / "Library/LaunchAgents" / (NAME + ".plist")
        domain = f"gui/{os.getuid()}"
        if action == "status":
            return execute(["launchctl", "print", domain + "/" + NAME])
        if path.exists():
            subprocess.run(["launchctl", "bootout", domain, str(path)], check=False, capture_output=True)
        if action == "remove":
            path.unlink(missing_ok=True)
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(
            plistlib.dumps(
                dict(
                    Label=NAME,
                    ProgramArguments=args,
                    WorkingDirectory=work,
                    StartCalendarInterval=dict(Minute=0),
                    RunAtLoad=True,
                )
            )
        )
        execute(["launchctl", "bootstrap", domain, str(path)])
        return
    if system == "Windows":
        if action == "status":
            return execute(["schtasks", "/Query", "/TN", NAME, "/FO", "LIST", "/V"])
        if action == "remove":
            return execute(["schtasks", "/Delete", "/TN", NAME, "/F"])
        # Task Scheduler's /TR lacks a working-directory option.
        task = Element("Task", version="1.2", xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task")
        triggers = SubElement(task, "Triggers")
        trigger = SubElement(triggers, "TimeTrigger")
        rep = SubElement(trigger, "Repetition")
        SubElement(rep, "Interval").text = "PT1H"
        SubElement(trigger, "StartBoundary").text = datetime.now().replace(microsecond=0).isoformat()
        settings = SubElement(task, "Settings")
        SubElement(settings, "StartWhenAvailable").text = "true"
        cmd = SubElement(SubElement(task, "Actions"), "Exec")
        SubElement(cmd, "Command").text = args[0]
        SubElement(cmd, "Arguments").text = subprocess.list2cmdline(args[1:])
        SubElement(cmd, "WorkingDirectory").text = work
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "task.xml"
            path.write_bytes(tostring(task, encoding="utf-16", xml_declaration=True))
            return execute(["schtasks", "/Create", "/TN", NAME, "/XML", str(path), "/F"])
    if system != "Linux":
        raise ValueError("Unsupported scheduler platform")
    systemd = (
        shutil.which("systemctl")
        and subprocess.run(["systemctl", "--user", "show-environment"], capture_output=True).returncode == 0
    )
    if systemd:
        root = Path.home() / ".config/systemd/user"
        service = root / "pdnav.service"
        timer = root / "pdnav.timer"
        if action == "status":
            return execute(["systemctl", "--user", "list-timers", "pdnav.timer", "--all"])
        if action == "remove":
            execute(["systemctl", "--user", "disable", "--now", "pdnav.timer"])
            service.unlink(missing_ok=True)
            timer.unlink(missing_ok=True)
        else:
            root.mkdir(parents=True, exist_ok=True)
            from json import dumps

            service.write_text(
                "[Unit]\nDescription=Refresh PD Navigator\n[Service]\nType=oneshot\nWorkingDirectory="
                + dumps(work)
                + "\nExecStart="
                + " ".join(dumps(v).replace("%", "%%") for v in args)
                + "\n"
            )
            timer.write_text(
                "[Unit]\nDescription=Hourly PD Navigator\n[Timer]\nOnCalendar=hourly\nPersistent=true\n[Install]\nWantedBy=timers.target\n"
            )
        execute(["systemctl", "--user", "daemon-reload"])
        if action == "install":
            execute(["systemctl", "--user", "enable", "--now", "pdnav.timer"])
    else:
        proc = subprocess.run(["crontab", "-l"], capture_output=True, text=True)
        if proc.returncode and "no crontab" not in proc.stderr.lower():
            raise RuntimeError(proc.stderr)
        marker = "# pdnav-hourly"
        if action == "status":
            return next((line for line in proc.stdout.splitlines() if line.endswith(marker)), "Not installed")
        lines = [line for line in proc.stdout.splitlines() if not line.endswith(marker)]
        if action == "install":
            lines.append("0 * * * * cd " + shlex.quote(work) + " && " + shlex.join(args) + " " + marker)
        execute(["crontab", "-"], input="\n".join(lines) + "\n")


def schedule(store, action):
    compose = os.getenv("PDNAV_SCHEDULER") == "compose"
    if action == "status":
        row = store.conn.execute(
            "SELECT * FROM ingest_runs WHERE source='refresh' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        error = store.conn.execute(
            "SELECT message FROM ingest_runs WHERE status='error' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        print("Last refresh:", dict(row) if row else "never", "\nLast error:", error[0] if error else "none")
        if not compose and alerts.setting(store, "schedule_installed") != "1":
            print("Next run: no installed native schedule recorded")
        if alerts.setting(store, "notify_error"):
            print("Last notification error:", alerts.setting(store, "notify_error"))
    if compose:
        if action != "status":
            alerts.set_value(store, "compose_enabled", int(action == "install"))
            store.commit()
        enabled = alerts.setting(store, "compose_enabled", "1") == "1"
        next_hour = datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
        print("Compose hourly worker · next run:", next_hour.isoformat() if enabled else "disabled")
        return
    try:
        result = install_files(action, store)
        if result:
            print(result)
        if action == "status" and alerts.setting(store, "schedule_installed") == "1":
            print(
                "Next hourly boundary:",
                (datetime.now().replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).isoformat(),
            )
        elif action != "status":
            alerts.set_value(store, "schedule_installed", int(action == "install"))
            store.commit()
            print("Schedule", action, "complete.")
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print("Scheduler unavailable:", getattr(exc, "stderr", "") or exc)
        if action != "status":
            raise SystemExit(1) from exc


def compose_worker():
    """Run in the Compose hourly service. Each tick reopens the shared DB."""
    import time

    from .refresh import refresh
    from .storage import Store

    while True:
        store = Store(config.DB_PATH)
        try:
            if alerts.setting(store, "compose_enabled", "1") == "1":
                refresh(store)
        finally:
            store.close()
        time.sleep(3600 - time.time() % 3600)


if __name__ == "__main__":
    compose_worker()
