"""Stream source records, merging and annotating before writing to SQLite."""
from datetime import date

from .sources import clinicaltrials, europepmc, pubmed
from .screen import relevant

ALL_SOURCES = ("clinicaltrials", "pubmed", "europepmc")
COMMIT_EVERY = 250


def annotate_article(a):
    from .mechanisms import classify_article, tag_text
    classify_article(a)
    return tag_text(a.text)


def annotate_trial(t, profile=None):
    from .mechanisms import trial_fit, tag_text
    t.fit, t.fit_reasons = trial_fit(t, profile)
    return tag_text(t.text + " " + " ".join(alias for i in t.interventions for alias in i.get("aliases", [])))


def save_article(store, article):
    existing = store.get_article(article.uid)
    if article.doi:
        row = store.conn.execute("SELECT uid FROM articles WHERE lower(json_extract(data,'$.doi'))=? "
                                 "AND uid != ? LIMIT 1", (article.doi.lower(), article.uid)).fetchone()
        if row:
            other = store.get_article(row[0])
            if not (article.pmid and other.pmid and article.pmid != other.pmid):
                article = article.merge(other)
                article.uid = article.make_uid(article.pmid, article.doi, article.uid)
                if other.uid != article.uid:
                    store.conn.execute("DELETE FROM articles WHERE uid=?", (other.uid,))
                    store._set_tags("article", other.uid, {})
    merged = existing.merge(article) if existing else article
    if existing and merged.to_dict() | {} == existing.to_dict():
        return True
    store.put_article(merged, annotate_article(merged))
    return True


def save_trial(store, t, profile=None):
    store.conn.execute("INSERT OR IGNORE INTO source_trials VALUES (?)", (t.nct_id,))
    if not relevant(t):
        store.delete_trial(t.nct_id)
        return False
    store.put_trial(t, annotate_trial(t, profile))
    return True


def ingest(store, sources=ALL_SOURCES, *, since=None, max_results=None, log=print):
    summary = {}
    for source in sources:
        adapter = {"pubmed": pubmed, "europepmc": europepmc, "clinicaltrials": clinicaltrials}[source]
        run_id = store.start_run(source)
        started = date.today().isoformat()
        kept = 0
        try:
            for raw, item in enumerate(adapter.search(since=since, max_results=max_results), 1):
                kept += bool(save_trial(store, item) if source == "clinicaltrials" else save_article(store, item))
                if raw % COMMIT_EVERY == 0:
                    store.commit()
                    log(f"[{source}] {raw} fetched, {kept} kept")
            if max_results is None:
                store.conn.execute("INSERT INTO ingest_state VALUES (?,?,?) ON CONFLICT(source) DO UPDATE SET "
                                   "watermark=excluded.watermark,full_date=coalesce(excluded.full_date,full_date)",
                                   (source, started, started if since is None else None))
            store.finish_run(run_id, kept, "ok")
        except Exception as exc:
            store.finish_run(run_id, kept, "error", f"{type(exc).__name__}: {exc}")
            log(f"[{source}] stopped: {exc}")
        summary[source] = kept
    return summary


def retag(store):
    count = 0
    for a in store.iter_articles():
        store.put_article(a, annotate_article(a))
        count += 1
        if count % COMMIT_EVERY == 0:
            store.commit()
    kept = sum(save_trial(store, t) for t in store.iter_trials())
    store.commit()
    return count, kept
