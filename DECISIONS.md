# Decisions

- The Pages snapshot contains public registry criteria. The phone stores My details in browser storage and calculates personal labels there.
- The publishable checkout retains source history from the Git bundle. The release database is built separately from public records.

- Compared all seed agent names with intervention names and aliases in 5,107 downloaded CT.gov studies. Added posiphen/ANVS401 (NCT05357989), RO7046015 (NCT03100149), MSK-DA01/BRT-DA01 (NCT06944522), ABBV-951 (NCT04750226), KW-6002 (NCT00199394), PF-06649751/CVL-751 (NCT04223193). The registry names BIIB054 and BIIB094. Retained their requested aliases cinpanemab and ION859 even though neither appeared in intervention names. Space/hyphen variants match.
- Clinical/lab support is the mean of positive=1, mixed=0.5 and negative=0 with two neutral pseudo-observations, zero when there are no directional results. Safety-only and unclear papers are visible. Trial record adds 20 points per phase and 5 per active interventional trial (up to four), subtracts 12 per safety/futility stop, then clips to 0–100. Fewer than three directional human results marks limited evidence. The weights and grade cuts follow the brief. These are retrieval heuristics.

- The downloadable snapshot carries selected recruiting and closed records per mechanism. Every selected study includes all its recorded sites, contacts and full criteria. The private Flask directory and paginated library retain all ingested records. The browser evaluates fit when opening the public export.
- Push previews identify a study by its public NCT number. Free-text study titles, stop reasons and fit excerpts can contain disease details or names, so the linked private detail page displays those. Hosted push notifications use a fixed message. Location and distance stay off the lock screen.
- Delivery reserves queued events before contacting the provider. If delivery cannot be confirmed, the log marks it uncertain for manual review. This trades automatic retries of ambiguous deliveries for the requested at-most-once behavior. Research stays in the digest.

- The quality review used seed 1106 on an in-progress recent-paper snapshot and the completed registry, before taxonomy corrections. The frozen IDs, original predictions, reading judgments and reasons are in scripts/audit.csv. The synthetic fit profile is in scripts/review_audit.py. Clinical and lab outcomes refer to tested interventions. Associations, reviews and model characterizations are unclear for efficacy. Fit judgments cover profile gates plus explicit specialist assessments, medication stability and prerequisite procedures. Common medical exclusions still require team review. These are same-sample checks by the builder, with no independent clinical adjudication.
- Full literature ingest fills missing entry-date history and refreshes the two-day leading edge when a contiguous completed window already exists locally. Optional publication-year limits are independent of entry-date watermarks.

- Real source runs began with the registry. Recent literature was prefetched to local compressed spools while the app was being built. The importer streamed those exact responses through the normal merge, tagging and storage paths. After the host slept, a recent-PMID census recovered the missing identifiers before the historical backfill.
- For large libraries the browser loads full public details for selected offline studies. On the local server it uses a compact index of every study and loads full details when a card opens.
- A nightly reconciliation is due at 02:00 local time. A machine that was asleep catches it up at the next refresh. Quiet hours and daily caps follow the machine’s local clock.

- Registry stop-reason review found explicit business decisions and statements such as “not due to safety” (NCT05344365). A safety follow-up visit or negated safety statement no longer reduces a grade. Affirmative insufficient efficacy, futility, toxicity and safety reasons count. The original registry wording is retained.

During the historical run, a large Europe PMC core response exhausted gateway retries. The adapter now retries the same cursor with fewer records after repeated network or server failures. Both Europe PMC and CT.gov check the reported count before accepting an exhausted cursor. PubMed also retries a truncated HTTP body before falling back to its identifier checks.

The broad Europe PMC title/abstract search also retrieved patent abstracts, theses and guidance. The paper library keeps MED, PMC, AGR, CBA and PPR records, plus manually curated CTX records with a journal. The historical cursor returned 65,099 rows for 65,091 distinct source IDs, including eight repeated IDs. Completeness checks count distinct source IDs before the publication-type filter.

The “Data updated” timestamp uses the latest successful source ingest. Source history includes failed source attempts. The scheduler and CLI retain the enclosing refresh job’s status. This keeps the hourly export consistent with a later export of the same source data.
