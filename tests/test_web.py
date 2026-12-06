from test_sources import FIX, study

from pdnav.pipeline import save_article, save_trial
from pdnav.sources.pubmed import parse_efetch
from pdnav.storage import Store
from pdnav.web.app import create_app


def test_web_smoke(tmp_path):
    path = tmp_path / "db"
    s = Store(path)
    save_trial(s, study())
    save_article(s, next(parse_efetch((FIX / "pubmed.xml").read_bytes())))
    s.commit()
    s.close()
    c = create_app(path).test_client()
    for url in [
        "/mechanisms",
        "/mechanisms/neuroinflammation",
        "/trials?lat=40.7&lon=-74",
        "/trials/NCT00000001",
        "/articles?q=LRRK2",
        "/api/mechanisms",
        "/api/trials/NCT00000001",
    ]:
        assert c.get(url).status_code in (200, 302), url
    assert b"Draft an inquiry email" in c.get("/trials/NCT00000001").data
