# Migration milestones

1. Inventory the read-only snapshot and baseline tests.
2. Retain HTTP, records, SQLite and their public source fields. Add local-only configuration and profile.
3. Retain parser/pagination/merge flow. Adapt queries, screening, and watermark boundaries.
4. Replace MSA subtypes and mechanism agents with PD categories, fit rules and auditable outcome labels.
5. Replace the activity score and MSA-C bonus with success grades. Retain momentum, filters, site ordering, enrollment draft and searchable evidence.
6. Retain CLI, web detail pages, paginated library and JSON endpoints. Serve on loopback.
7. Add offline bounded export, website and phone shells, theme switch, GeoNames lookup.
8. Ingest registry, then recent literature, export, then backfill. Summarize real coverage.
9. Add locked hourly refresh, platform schedules, watchlist, durable events, quiet hours and digests.
10. Review random records and report measured errors, limitations and reproduction commands.

All ten milestones are complete. MORNING_REPORT.md records the source counts, classifier review, offline browser checks and final hourly refresh timings. The milestone commits are in pdnav-history.bundle.

MSA-specific screens, taxonomy and subtype filters are intentionally replaced because their values do not describe Parkinson’s disease. Local full detail and bounded portable evidence serve different storage budgets. No account or public profile is required.

## Feature disposition

| Reference item | Disposition in PD Navigator |
|---|---|
| Config, urllib throttles and retry | Keep. Adapt disease searches, environment loading, configurable publication years and export destination. |
| PubMed history, batches and split windows | Keep. Verify returned PMIDs, recover short batches, split a saturated single day, include book records. |
| Europe PMC core/preprint paging | Keep. Add incremental watermarks independent of publication year. |
| CT.gov v2 and site/contact fields | Keep. Add design, results, intervention aliases, stop reasons, last-update filtering and nightly reconciliation. |
| Article/Trial JSON, preferred identifier, rich merge | Keep. Add cross-ID DOI merging, evidence spans, PD categories, outcomes and fit explanations. |
| SQLite data, tags, runs and search | Keep. Index grade facts and source membership. Add state, watchlist, trial snapshots, events, digest and delivery log. |
| Mechanism concepts and named agents | Adapt all entries to the PD taxonomy. Remove the old MSA-specific agents and cerebellar pathology labels. |
| MSA-C article bonus and MSA-P exclusion labels | Remove. They describe a different diagnosis. Replace with genetic, onset, prodromal and general themes and criterion-level personal fit. |
| Activity/momentum ranking | Replace the activity score with outcome-based grades and retain three-year momentum as context. Biomarker grades are n/a. |
| Home counts, leading mechanisms, open studies and run history | Keep as sections of the long homepage and phone tabs. Add source overlap, category-year chart and evidence mix. |
| Mechanism table/detail | Adapt to expandable grades, component bars, linked stops, matched terms, recent and profile-matching papers, full results by kind and tagged trials. |
| Trial status, age, sex, country, subtype and coordinates | Retain status/age/sex/country/proximity in the CLI. Adapt the finder to recruitment groups, personal fit, city or coordinates, distance unit, mechanism and study type. |
| Enrollment steps, site contacts, inclusion/exclusion, interventions and inquiry | Keep the full private detail route. Add profile-prefilled drafts, ordered sites, stop reasons, results and Watch. |
| Research-library filters and pagination | Keep. Add outcome, paper kind and personal match. The complete library stays on the local server for scale. |
| CLI verbs, Flask routes, mechanism and trial JSON APIs | Keep. Add report, refresh, export, schedule, notify and watch. Binding remains local by default. |
| Shared components, responsive themes, informational footer | Keep reference cards, badges, tables and enrollment details. Reconstruct the described Beta 1.1 web/phone layout with a teal accent and local fonts. |
| Offline tests | Port the twelve collected cases, including the four fit variations. Extend with saved responses, source failures, hourly state, event snapshots, fake delivery, platform installer mocks and export privacy. |
