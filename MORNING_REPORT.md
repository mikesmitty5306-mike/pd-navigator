# Trial Navigator handoff

The public Git checkout is in `public-repo/` on branch `main`, with `origin` set to `https://github.com/mikesmitty5306-mike/pd-navigator.git`. The Research update is in the checkout as working-tree changes. [GitHub and phone setup](GITHUB_SETUP.md) covers the release upload, repository secrets, Pages, first run and phone subscription.

## Research and Trials for me

The navigator now opens on **Trials for me** on desktop and phone. The local and portable rankings both start with public registry data. A visitor can browse anonymously or use **My details** to check a possible match on this device.

**Research** opens with the requested explanation about Parkinson’s and disease slowing. Each approach shows active trials, the furthest phase reached and the change in publication activity between two three-year periods. **How this is measured** opens the score breakdown. The reading list opens separately. The cutoff scores remain 45, 55 and 65, and the two highest stages still require three human findings. Detection research has no treatment stage.

All 15 scores outside the symptom category match the previous public snapshot, including their component scores. The symptom score moved from 51.23 to 82.29 using the same weights and findings about symptom benefit. **Proven for symptoms** identifies levodopa, dopamine agonists and deep brain stimulation. The broader symptom research score also covers treatments still under study.

The export now carries named stages and counted findings. The rebuilt public seed has the same checksum because it stores the source records. Restoring the seed reproduced the export with profile access disabled. The self-contained HTML is 2,072,377 bytes.

## What will run

GitHub Actions builds on Ubuntu 24.04 with Python 3.12 on pushes to main, on manual runs and hourly at minute 17. The build restores the most recent SQLite cache or downloads the seed release. Trials refresh every run with a daily full reconciliation. Literature uses the saved source watermarks with a two-day overlap. On a refresh failure, the workflow checkpoints and validates the partial database for the next run. Publication requires a successful build and tests.

The public repository records changes to counts, selected trials and research evidence. Refresh timestamps appear on the site. An hourly check with identical research data creates no Git commit. The build uploads the tested Pages artifact and the deploy job publishes it. The manual test job makes one ntfy POST when selected.

## Privacy and phone behavior

The Pages artifact contains one self-contained HTML file titled **Trial Navigator**. Its 161 selected studies carry public registry criteria. **My details** stores the visitor’s answers in localStorage. The browser computes eligibility labels, reasons, ranking points and nearby results. Clearing details restores the anonymous view.

During hosted refresh, the private profile selects which study changes trigger a notification. The push has fixed text. Neither a profile fingerprint nor a private notification ledger is needed in the Actions cache. Missing secrets disable matching alerts while public updates continue. A requested test reports an error if its delivery settings are unusable.

The seed was rebuilt from public source tables in a new SQLite file. It includes 166,281 articles, 4,162 screened trials and all three source watermarks. Both the indexed fit column and the fit fields inside trial JSON are absent. Private settings, watchlists, trial snapshots, event queues and notification logs are excluded.

| Release asset | Verified value |
|---|---|
| File | `seed/pdnav.sqlite3.gz` |
| Compressed size | 159,330,539 bytes |
| SHA-256 | `f536d479fa17d59d19d23f36ee197df557ae85b6f21c8f891a99e96006afe165` |
| SQLite integrity check after decompression | `ok` |

## Verification

- All **105 tests** passed in the prepared Git checkout on Python 3.14, including the six public-data and privacy tests. The suite invokes Node.js for 336 Python/JavaScript comparisons covering complete, partial and unknown profiles, inclusion and exclusion clauses, drug history, gene aliases, stage and duration boundaries. Both labels and ordered explanations must agree.
- An additional comparison using one fictional profile across **all 4,162 real registry records** returned identical Python and JavaScript labels and explanations.
- The privacy tests poison stored fit values and private settings, scan the compressed and uncompressed publication contents for synthetic profile values, and compare the actual site and public JSON against a fresh anonymous render byte for byte. The production seed restored successfully and reproduced the site.
- Offline DOM checks on the rebuilt export verified the initial Trials for me tab, the separate symptom section, all 16 score toggles and the absence of the old scoring language in the rendered screens. Saving and clearing browser details changed and restored the trial list. All form fields were saved, restored and cleared. The rendered page passed navigation, theme, lookup and inquiry-link checks.
- Ruff, JavaScript syntax, workflow YAML, trigger and permission checks, and workflow shell syntax passed. Notification tests used a fake sender. A failed-refresh retry retained the public before-image and produced one matching update.

## Environment and first live checks

The managed filesystem refused to create `.git` at the project root. The nested checkout is a normal repository made from the bundle’s source history. Historical HTML exports and Markdown reports were omitted from the imported history so older artifacts and private-status descriptions cannot accompany a public push. The original bundle remains available locally.

Native Chromium and WebKit exited during startup on this Mac. Offline DOM checks ran against the rebuilt HTML. The workflow runs the offline Playwright check in Ubuntu, including phone and desktop layouts. Live source access, the hosted cache, Pages deployment and delivery to a phone still require the first GitHub run. No branch, release or notification was sent during preparation.
