# MSA-C Navigator v0.1 inventory

| Module | Behaviors and data carried forward |
|---|---|
| config, http | Paths, NCBI key/email/tool, MeSH/title/abstract and condition queries, disclaimer. urllib JSON/bytes, host spacing, exponential and Retry-After retries. |
| sources/pubmed | Entry-date history searches, recursive windows, batches of XML. PMID, DOI, PMCID, nested titles, labeled abstracts, date/year, journal, authors, publication types, keywords and MeSH. |
| sources/europepmc | FIRST_IDATE and cursorMark, core records, cleaned HTML, preprint publisher, source ID, citation count, URL. |
| sources/clinicaltrials | Token pages and single study. NCT ID, brief/official titles, status, phases, type, conditions, interventions, summary, eligibility, ages, sex, healthy volunteers, dates, sponsor, enrollment, central and local contact details, site facility/address/status/coordinates. |
| models | Article and Trial dataclasses, serialization, UID precedence, rich merge and URL, enrollment and phase properties. |
| storage | WAL SQLite, indexed facts + JSON, tag matches, run log, search and pagination. |
| mechanisms, pipeline | Editable concepts and named agents, evidence hierarchy, split eligibility blocks, relevance gate, annotate after merge, 250-item commits, retag and purge. |
| analysis | Activity score, three-year momentum, phase, study status, country, age, sex, proximity, sorted sites, links, criteria and editable inquiry. |
| cli, __main__ | ingest, retag, mechanisms, trials, trial, serve, stats. |
| web | Home totals, recent runs, leading mechanisms/open trials. Mechanism overview/detail with evidence and papers, finder/detail with enrollment, research library with filters/pagination, mechanism and NCT JSON endpoints. Shared header/footer, cards, badges, responsive colors. |
| tests | PubMed nested XML, Europe PMC preprint, rich merge, tags/evidence/category, four eligibility cases, unrelated trial purge, parsing/enrollment/distance, ranking + article search, Flask route smoke (12 collected cases). |

The supplied snapshot has no single-file exporter, grade formula, ranked trial components, city file or phone shell.
