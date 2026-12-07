# Trial Navigator handoff

The public Git checkout is in `public-repo/` on branch `main`, with `origin` set to `https://github.com/mikesmitty5306-mike/pd-navigator.git`. It is ready for the first push. [GitHub and phone setup](GITHUB_SETUP.md) covers the release upload, repository secrets, Pages, first run and phone subscription.

## What will run

GitHub Actions builds on Ubuntu 24.04 with Python 3.12 on pushes to main, on manual runs and hourly at minute 17. The build restores the most recent SQLite cache or downloads the seed release. Trials refresh every run with a daily full reconciliation. Literature uses the saved source watermarks with a two-day overlap. On a refresh failure, the workflow checkpoints and validates the partial database for the next run. Publication requires a successful build and tests.

The public repository records changes to counts, selected trials and research evidence. Refresh timestamps appear on the site. An hourly check with identical research data creates no Git commit. The build uploads the tested Pages artifact and the deploy job publishes it. The manual test job makes one ntfy POST when selected.

## Privacy and phone behavior

The Pages artifact contains one self-contained HTML file titled **Trial Navigator**. Its 159 selected studies carry public registry criteria. **My details** stores the visitor’s answers in localStorage. The browser computes eligibility labels, reasons, ranking points and nearby results. Clearing details restores the anonymous view.

During hosted refresh, the private profile selects which study changes trigger a notification. The push has fixed text. Neither a profile fingerprint nor a private notification ledger is needed in the Actions cache. Missing secrets disable matching alerts while public updates continue. A requested test reports an error if its delivery settings are unusable.

The seed was rebuilt from public source tables in a new SQLite file. It includes 166,281 articles, 4,162 screened trials and all three source watermarks. Both the indexed fit column and the fit fields inside trial JSON are absent. Private settings, watchlists, trial snapshots, event queues and notification logs are excluded.

| Release asset | Verified value |
|---|---|
| File | `seed/pdnav.sqlite3.gz` |
| Compressed size | 159,330,539 bytes |
| SHA-256 | `f536d479fa17d59d19d23f36ee197df557ae85b6f21c8f891a99e96006afe165` |
| SQLite integrity check after decompression | `ok` |

## Verification

- All **95 tests** passed locally on Python 3.14. The suite invokes Node.js for 336 Python/JavaScript comparisons covering complete, partial and unknown profiles, inclusion and exclusion clauses, drug history, gene aliases, stage and duration boundaries. Both labels and ordered explanations must agree.
- An additional comparison using one fictional profile across **all 4,162 real registry records** returned identical Python and JavaScript labels and explanations.
- The privacy tests poison stored fit values and private settings, scan the compressed and uncompressed publication contents for synthetic profile values, and compare the actual site and public JSON against a fresh anonymous render byte for byte. The production seed restored successfully and reproduced the site.
- Offline DOM checks exercised all form fields, saved and restored details, cleared storage and recalculated labels. The rendered page passed navigation, theme, lookup, inquiry-link and grading checks.
- Ruff, JavaScript syntax, workflow YAML, trigger and permission checks, and workflow shell syntax passed. Notification tests used a fake sender. A failed-refresh retry retained the public before-image and produced one matching update.

## Environment and first live checks

The managed filesystem refused to create `.git` at the project root. The nested checkout is a normal repository made from the bundle’s source history. Historical HTML exports and Markdown reports were omitted from the imported history so older artifacts and private-status descriptions cannot accompany a public push. The original bundle remains available locally.

Native Chromium exited during startup on this Mac. The workflow runs the offline Playwright check in Ubuntu, including phone and desktop layouts. Live source access, the hosted cache, Pages deployment and delivery to a phone still require the first GitHub run. No branch, release or notification was sent during preparation.
