# dsp-console-collector — Amazon DSP Console (logistics.amazon.it) → Supabase

Read-only collector for the DIT8 station data of the DSP Console (scorecard, station metrics, work summaries, Harmony worksheets and weekly ZIP, invoices). Python 3.11+ and Playwright, the same stack as `quicksight-downloader/`. Discovery notes: `claude/dit8-dsp-console-discovery-2026-12-22.md` in the project.

## How it works
- The console is a single-page app that calls JSON endpoints on `logistics.amazon.it` with the Amazon session cookies. After a one-off interactive sign-in (email, password and MFA typed by the operator in a visible browser window), the collector reuses that session headlessly: `dspc login` also exports the cookies to `data/dspconsole/state.json` (gitignored, mode 600), which every headless run loads — from the Mac or from the Cowork VM — and refreshes on exit; the persistent profile (`DSPC_PROFILE_DIR`, default `~/.dspc-profile`) is only used for the interactive sign-in. Endpoints are read directly — no table scraping, no UI clicks after login.
- Every response is written as a raw artefact under `data/dspconsole/raw/<run>/` (gitignored) with sha256, request parameters and retrieval time, then normalised into JSONL rows under `data/dspconsole/runs/<run>/rows/` and loaded into Supabase (schema `dsp`) with idempotent keys and content hashes. The scorecard keeps a version history (`station_week_scorecard_history`) when Amazon restates a week.
- Session expiry or an interactive challenge stops the run cleanly with status `needs_login`; nothing partial is loaded.
- Range limits of the source (observed 22/12/2026): weekly datasets ≤ 6 weeks per call, daily ≤ 7 days; the collector chunks accordingly.

## Setup (on any Mac, once) — `bash setup_mac.sh [HH:MM]`
Does all of the following and installs the daily launchd task (see `SETUP_MAC_MINI.md` for the Mac mini runbook):
```
cd ~/lastmile-dsp-italy/dsp-console-collector
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && playwright install chromium
cp .env.example .env            # fill SUPABASE_URL and SUPABASE_SERVICE_KEY (service role — never in the frontend)
python dspc.py login            # a Chromium window opens: sign in to the console (MFA); the session is saved in the profile
python dspc.py check            # "sesión: OK" when the headless session works
python dspc.py discover         # stations.json, invoice_regions.json, manifest.json + pageconfig_<page>.json; upserts dsp.stations / dsp.metric_manifest
```

## Operator commands
```
python dspc.py backfill --station DIT8 --from 2026-W49 --to 2026-W51          # everything for those weeks, then load
python dspc.py backfill --station DIT8 --from 2026-W50 --to 2026-W50 --dry-run  # collect only → data/dspconsole/runs/<run>/rows/*.jsonl
python dspc.py load --run data/dspconsole/runs/<run>                            # load a dry run later
python dspc.py sync --station DIT8 --weeks 3                                    # recent weeks + open invoices + today's snapshots (the scheduled job)
python dspc.py reconcile --station DIT8 --week 2026-W50 --checkpoints checkpoints.json
python dspc.py backfill --station DIT8 --from 2026-W50 --to 2026-W50 --sources invoices,worksheets,weekly_zip
```
Sources: `scorecard, da, weekly, daily, quality, reports, work, snapshots, harmony_status, worksheets, weekly_zip, invoices, manifest`. `quality` = the native-grain datasets of the Qualità / Addetti alla consegna pages (`dsp.perf_rows`; driver and package rows are `ops`-only). `reports` = the Report supplementari page: weekly report list per station + each file, uploaded to the private bucket `dsp-raw` under `reports/<station>/<week>/` (`dsp.station_reports`; ops/admin download via signed URL). `weekly`/`daily` also pull the company totals (`station=ALL` → the `dsp_agg_*` datasets) into pseudo-station `ALL`.

## Scheduled job
`daily_dspc.sh` runs `check` → `sync --station <each of DSPC_STATIONS> --weeks 3` (+ company totals, station=ALL, into station «ALL»); `com.otl.dspc-daily.plist.template` is rendered by `setup_mac.sh` into `~/Library/LaunchAgents/` (08:15 local by default, after the Lighthouse job). A `needs_login` result is written to `logs/`, a macOS notification is shown and the job exits 3 without loading anything — run `python dspc.py login` again.

## What is never stored in git, logs or the bundle
Browser profile, `.env`, raw artefacts (driver names, invoice PDFs). Supabase RLS restricts driver-level and invoice tables to the `ops` / `finance` roles; the dashboard reads station aggregates only.
