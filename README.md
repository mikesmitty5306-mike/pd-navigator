# PD Navigator

Trial Navigator is a public Parkinson’s research and trial finder. On the public site, **My details** saves information on the device and updates trial matches there. The local Flask edition adds the complete SQLite library, inquiry drafts and private watchlists. Open **dist/pd-navigator.html** after exporting to use the portable edition offline.

To publish the GitHub Pages site, connect ntfy and install the shortcut on your phone, follow [GitHub setup](GITHUB_SETUP.md).

## Start locally

Install Python 3.11 or later with SQLite JSON support and Node.js for the browser-rule tests. From this folder run:

```sh
make setup
make test
make lint
make ingest
make export
make serve
```

Open **http://127.0.0.1:5000**. An existing database is available immediately. First ingest on a fresh machine downloads a large historical corpus and can take hours. The Make targets use the local virtual environment. To use the shorter commands below, first run `source .venv/bin/activate`. On Windows use `py -m venv .venv`, `.venv\Scripts\activate`, `python -m pip install -r requirements.txt` and `python -m pdnav serve`. The web server binds to loopback by default. Override an occupied port with `serve --port 5050`.

**Fill in profile.toml.** Setup creates an unknown profile if one is missing. The example contains fictional values. Give a city and country (e.g. `Paris, FR`), a travel radius and a unit. Use TOML booleans for known yes/no answers and the string `"unknown"` for missing answers. An empty city disables proximity matching. Coordinates such as `48.857, 2.352` also work. The local app can still be used without any personal details. After changing the profile, run `python -m pdnav retag` or let the next refresh pick it up.

## Use the navigator

- **Home** shows unique papers, preprints, studies, source overlap and raw versus retained registry studies. Expand the year chart for exact counts.
- **Grades** opens with established treatments rated **A · Proven for symptoms** for their symptom benefit. Each research approach shows its letter grade, stage and one-line reason. Active trials testing an intervention aimed at a disease-modifying mechanism can put it in **Early human testing** (phase 1) or **Being tested in people** (phase 2 or 3). Open **How this is measured** for the evidence score and its breakdown. The full local library supports text, category, personal match, year, preprint, evidence, outcome and mechanism filters. The offline edition selects up to six human and six lab records per mechanism.
- **Trials for me** opens first and ranks recruiting interventional studies with treatment as their primary purpose. Each bar shows the weighted contribution in points. Both editions use only **My details** in the browser for personal matching.
- **Find** separates recruiting and closed or otherwise non-recruiting studies. A radius uses straight-line distance to a recorded site. Confirm site status with the team. An inquiry link opens an editable message in your email app. You choose whether to send it.
- **Watch** on a local trial card registers it for alerts. In a standalone downloaded file it bookmarks that study in the browser. To enable hourly alerts for it, watch the same NCT number in the local app or use the command below.
- **About** explains the formulas and audit limits. This is information only, not medical advice. Confirm on ClinicalTrials.gov and join through the study team and your own doctors.

```sh
python -m pdnav stats
python -m pdnav mechanisms --all --top 10
python -m pdnav trials --city "Paris, FR" --distance 80 --unit km --status recruiting
python -m pdnav trial NCT06285643
python -m pdnav report
python -m pdnav watch NCT06285643
python -m pdnav export
```

## Ingestion and storage

The three adapters use stdlib HTTP with host-specific throttles and retries. PubMed splits large entry-date windows and uses search history. Europe PMC pages core records with cursorMark, counts distinct source IDs and includes journal publications and preprints. Patents, theses and guidance are excluded from evidence scoring. CT.gov supplies eligibility, design, contacts, sites, results and stop reasons. The PD eligibility gate requires a positive mention in inclusion text. A trial with incomplete or unconventional criteria can be missed.

SQLite stores full records, snippets, identifiers, indexes, watermarks, snapshots and events. The matching logic is editable in pdnav/mechanisms.py. Score formulas and ranking weights are in pdnav/analysis.py. Source errors remain visible in the run history. The public export is replaced atomically and contains aggregates and selected records. Its size budget is 3,000,000 bytes. The browser computes personal labels from its saved details. The hosted workflow uses a repository secret to select alerts.

```sh
python -m pdnav ingest --sources clinicaltrials
python -m pdnav ingest --sources pubmed europepmc --since 2015-01-01
python -m pdnav export
python -m pdnav ingest
python -m pdnav retag
```

`--since` filters entry dates for literature and last-posted update dates for studies. Set `PDNAV_YEAR_FROM` and/or `PDNAV_YEAR_TO` for a publication-year range (default all years). Use a separate `PDNAV_DB_PATH` for a distinct year-limited collection. A capped `--max` run does not advance a watermark. A full literature run can reuse a previously completed contiguous interval. To start a separate database, set `PDNAV_DATA_DIR` or pass `--db PATH` before the command.

## Set up hourly updates

1. Complete the first ingest on the machine that will remain on. Activate the virtual environment.
2. Run `python -m pdnav refresh` and check `python -m pdnav stats`.
3. Run `python -m pdnav schedule install` as the person who owns the app.
4. Run `python -m pdnav schedule status`. To remove the job, use `python -m pdnav schedule remove`.

On macOS this installs a user LaunchAgent at the top of the hour. Linux uses a systemd user timer when the user manager is available, otherwise a marked crontab line. Windows installs an hourly Task Scheduler task. The computer must be awake, with network access and its user scheduler available. The installer records the interpreter and working directory. Reinstall after moving the checkout or virtual environment.

Refresh locks the database job, updates all three sources with a two-day overlap, and runs a full registry reconciliation at the first run on or after 02:00 local time, catching up after sleep. Successful sources advance independently. New and merged records are tagged at ingest. Changed classifier code triggers a full retag. A changed profile triggers a trial retag. Refresh recomputes research stages and rankings, writes the snapshot, records changes and processes queued alerts. Any `PUBLISH_CMD` is run only during refresh after successful export. Leave it empty for local use.

**Always-on / no-terminal daily use.** A helper can configure the timer on a Raspberry Pi or always-on computer, enter the private profile there, and bookmark the local app on that computer. Alternatively a helper can start the two services with `docker compose up -d --build` (Compose 2.24+). The hourly service uses the same database, profile and export directory as the web service. Set the container time zone in .env (for example, `TZ=Europe/Paris`) so quiet hours use the intended local clock. Docker Desktop can start or stop the stack thereafter. Within the Compose stack, `schedule remove` and `schedule install` disable and enable checks by the hourly service. Enable either the native scheduler or the hourly container. The default container port is loopback-only. A helper who already provides private remote access can set `PDNAV_APP_URL` to the address reachable by the phone. A phone cannot use the computer’s loopback address. Registry links work independently.

## Connect a phone

1. Install the **ntfy** app and allow notifications.
2. With the navigator running, open **http://127.0.0.1:5000/setup** and click **Create my private subscription**, or run `python -m pdnav notify setup` for a terminal QR code. Both use the same private topic.
3. Scan the code and subscribe. If the camera does not open ntfy, use the app’s add-subscription screen with the server and topic displayed on the setup page.
4. Send the test from the setup page, or press Enter in the terminal after subscribing. In the terminal answer **y** when it arrives.

The random topic acts like a secret on the public server. Keep the QR code and profile private. A self-hosted server uses `NTFY_URL` and optionally `NTFY_TOKEN` from .env. Email is optional. Set `SMTP_HOST`, `SMTP_PORT`, `SMTP_FROM`, `SMTP_TO`, and credentials as needed. The SMTP client uses STARTTLS. Weekly digest delivery prefers configured email. With push only, the digest links to the full local digest. Every email includes an unsubscribe instruction.

```sh
python -m pdnav notify test
python -m pdnav notify log
python -m pdnav notify pause
python -m pdnav notify resume
```

Optional profile keys are `digest_frequency = "daily"` (default weekly), `quiet_start = "21:00"` and `quiet_end = "08:00"` in local 24-hour time. Multiple changes share a push. At most three automated pushes go out per local day. Overflow joins the digest. An uncertain transport outcome stays in the log for manual review, which prevents automatic duplicates. Manual test messages are sent when requested.

## Verification and attribution

See MORNING_REPORT.md for actual coverage, timings, audit outcomes and environmental limits. REFERENCE_NOTES.md maps the supplied implementation. PLAN.md and DECISIONS.md record adaptations. For the person receiving alerts, see ALERT_GUIDE.md.

The offline place index selects the 70,000 most populous places in the GeoNames cities1000 dump and rounds coordinates to three decimals. Rebuild it with `python scripts/build_places.py cities1000.zip`. Font files carry the SIL Open Font License in pdnav/assets. [GeoNames source](https://download.geonames.org/export/dump/) · [GeoNames CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) · [ntfy phone instructions](https://docs.ntfy.sh/subscribe/phone/).

To verify the exported page in a native browser on a machine that permits Chromium to start, run the following from the project folder. Playwright is optional.

```sh
.venv/bin/python -m pip install playwright
.venv/bin/python -m playwright install chromium
.venv/bin/python scripts/check_browser.py
```

The check opens the exported file with browser networking disabled. It visits all six sections in both themes on the desktop website, in the desktop phone preview and in a touch-enabled phone viewport. It checks the position of the phone tab bar, looks up Boston, opens a study card, verifies its inquiry link and checks the page console for errors.
