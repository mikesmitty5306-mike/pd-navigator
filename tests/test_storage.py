from pdnav.models import Article
from pdnav.storage import Store


def test_merge_keeps_richest():
    a = Article(uid="pmid:1", title="T", sources=["pubmed"], pub_types=["Journal Article"])
    b = Article(uid="pmid:1", title="T", abstract="long abstract", sources=["europepmc"], cited_by=7)
    m = a.merge(b)
    assert m.abstract == "long abstract" and m.cited_by == 7 and m.sources == ["pubmed", "europepmc"]
    store = Store(":memory:")
    store.put_article(m, {"genetics": ["gene"]})
    assert store.tags_for("article", m.uid) == {"genetics": ["gene"]}
    assert store.get_article(m.uid) == m
