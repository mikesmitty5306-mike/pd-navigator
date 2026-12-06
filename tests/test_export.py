import json
import re

from test_sources import study

from pdnav import config, pipeline
from pdnav.export import export
from pdnav.places import locate
from pdnav.storage import Store
from pdnav.web.app import create_app


def test_portable_private_split(tmp_path, monkeypatch):
    db = tmp_path / "db"
    s = Store(db)
    pipeline.save_trial(s, study())
    s.commit()
    monkeypatch.setattr(
        config, "profile", lambda: dict(age=62, home_city="PRIVATE-CITY", treating_neurologist="SECRET")
    )
    html = export(s, tmp_path / "page.html").read_text()
    assert len(html.encode()) <= 3_000_000 and "PRIVATE-CITY" not in html and "SECRET" not in html
    data = json.loads(re.search(r'id="data">(.*?)</script>', html, re.S)[1])
    assert not data["private"] and data["stats"]["trials"] == 1 and data["places"]
    local = create_app(db).test_client().get("/")
    assert local.status_code == 200 and b"PRIVATE-CITY" in local.data
    assert locate("Paris, France") == locate("Paris, FR")
