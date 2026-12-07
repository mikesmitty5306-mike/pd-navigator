"""Stream source records, merging and annotating before writing to SQLite."""

from datetime import date, timedelta
from itertools import chain

from . import config
from .screen import relevant
from .sources import clinicaltrials, europepmc, pubmed

ALL_SOURCES = ("clinicaltrials", "pubmed", "europepmc")
COMMIT_EVERY = 250


def annotate_article(a):
    from .mechanisms import classify_article, tag_text

    classify_article(a)
    return tag_text(a.text)


def trial_tags(t):
    from .mechanisms import tag_text

    return tag_text(t.text + " " + " ".join(alias for i in t.interventions for alias in i.get("aliases", [])))


def annotate_trial(t, profile=None):
    from .mechanisms import trial_fit

    t.fit, t.fit_reasons = trial_fit(t, profile)
    return trial_tags(t)


def save_article(store, article):
    existing = store.get_article(article.uid)
    if article.doi:
        row = store.conn.execute(
            "SELECT uid FROM articles WHERE lower(json_extract(data,'$.doi'))=? AND uid != ? LIMIT 1",
            (article.doi.lower(), article.uid),
        ).fetchone()
        if row:
            other = store.get_article(row[0])
            if not (article.pmid and other.pmid and article.pmid != other.pmid):
                article = article.merge(other)
                article.uid = article.make_uid(article.pmid, article.doi, article.uid)
                if other.uid != article.uid:
                    store.delete_article(other.uid)
    merged = existing.merge(article) if existing else article
    derived = {"category", "category_text", "kind", "evidence", "evidence_text", "outcome", "outcome_text"}
    if existing and all(getattr(merged, k) == v for k, v in vars(existing).items() if k not in derived):
        return True
    store.put_article(merged, annotate_article(merged))
    return True


def save_trial(store, t, profile=None, *, force=False):
    store.conn.execute("INSERT OR IGNORE INTO source_trials VALUES (?)", (t.nct_id,))
    if not relevant(t):
        store.delete_trial(t.nct_id)
        return False
    tags = trial_tags(t) if store.public else annotate_trial(t, profile)
    if not force and store.get_trial(t.nct_id) == t:
        return True
    store.put_trial(t, tags)
    return True


def ingest(store, sources=ALL_SOURCES, *, since=None, max_results=None, log=print):
    summary = {}
    for source in sources:
        adapter = {"pubmed": pubmed, "europepmc": europepmc, "clinicaltrials": clinicaltrials}[source]
        run_id = store.start_run(source)
        started = date.today().isoformat()
        kept = committed = 0
        coverage_key = f"coverage:{source}:{config.YEAR_FROM}:{config.YEAR_TO}"
        coverage = store.conn.execute("SELECT value FROM settings WHERE key=?", (coverage_key,)).fetchone()
        state = store.conn.execute("SELECT watermark FROM ingest_state WHERE source=?", (source,)).fetchone()
        raw_ids = set() if source == "clinicaltrials" and since is None and max_results is None else None
        try:
            if since and since > date.today():
                raise ValueError("The start date must be today or earlier")
            items = adapter.search(since=since, max_results=max_results)
            if source != "clinicaltrials" and since is None and max_results is None and coverage and state:
                # A completed contiguous entry-date window already lives in SQLite.
                # Refresh its leading edge and fetch the missing historical interval.
                edge = date.fromisoformat(state[0]) - timedelta(days=2)
                items = adapter.search(since=edge)
                earliest = date.fromisoformat(coverage[0])
                if earliest > date(1800, 1, 1):
                    items = chain(items, adapter.search(until=earliest - timedelta(days=1)))
            for raw, item in enumerate(items, 1):
                if raw_ids is not None:
                    raw_ids.add(item.nct_id)
                kept += bool(
                    save_trial(store, item) if source == "clinicaltrials" else save_article(store, item)
                )
                if raw % COMMIT_EVERY == 0:
                    store.commit()
                    committed = kept
                    log(f"[{source}] {raw} fetched, {kept} kept")
            if max_results is None:
                if raw_ids is not None:
                    prior_ids = {r[0] for r in store.conn.execute("SELECT id FROM source_trials")}
                    if prior_ids and not raw_ids:
                        raise ValueError("Empty full registry response; retaining the previous directory")
                    stale = prior_ids - raw_ids
                    for nct in stale:
                        store.delete_trial(nct)
                        store.conn.execute("DELETE FROM source_trials WHERE id=?", (nct,))
                if source != "clinicaltrials":
                    first = (since or date(1800, 1, 1)).isoformat()
                    if coverage and state and first <= state[0]:
                        first = min(first, coverage[0])
                    store.conn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (coverage_key, first))
                store.conn.execute(
                    "INSERT INTO ingest_state VALUES (?,?,?) ON CONFLICT(source) DO UPDATE SET "
                    "watermark=excluded.watermark,full_date=coalesce(excluded.full_date,full_date)",
                    (source, started, started if since is None else None),
                )
            store.finish_run(run_id, kept, "ok")
        except Exception as exc:
            store.conn.rollback()
            kept = committed
            store.finish_run(run_id, kept, "error", f"{type(exc).__name__}: {exc}")
            log(f"[{source}] stopped: {exc}")
        summary[source] = kept
    return summary


def retag(store):
    count = 0
    for a in store.iter_articles():
        if a.sources == ["europepmc"] and (a.alt_url or "").startswith("https://europepmc.org/article/"):
            source = a.alt_url.removeprefix("https://europepmc.org/article/").split("/", 1)[0]
            if not europepmc.is_publication(source, a.journal):
                store.delete_article(a.uid)
                continue
        before = (a.category, a.category_text, a.kind, a.evidence, a.evidence_text, a.outcome, a.outcome_text)
        tags = annotate_article(a)
        after = (a.category, a.category_text, a.kind, a.evidence, a.evidence_text, a.outcome, a.outcome_text)
        if before != after or tags != store.tags_for("article", a.uid):
            store.put_article(a, tags)
        count += 1
        if count % COMMIT_EVERY == 0:
            store.commit()
    kept = sum(save_trial(store, t, force=True) for t in store.iter_trials())
    store.commit()
    return count, kept
