# DSP Console collector on the Mac mini — daily pull

Goal: the Mac mini at home pulls the Amazon DSP Console once a day (08:15 Rome time by default) and loads Supabase; the dashboard (`performance.lastmile2you.com`) reads Supabase live, so no deploy is involved. Everything below is run on the Mac mini unless stated.

## 1. Copy the repo to the Mac mini (from the MacBook, on the same Wi-Fi)
On the Mac mini: System Settings → General → Sharing → turn on **Remote Login** (ssh). Then on the MacBook:
```
rsync -av --exclude .venv --exclude node_modules --exclude 'data/dspconsole/raw' --exclude 'data/dspconsole/runs' --exclude logs --exclude dist --exclude dist_preview --exclude dist_auth \
  ~/lastmile-dsp-italy/ <user>@<mac-mini>.local:~/lastmile-dsp-italy/
```
`.env` files are copied by this command (they are not excluded on purpose, so the service key does not have to be typed again). The Amazon session is NOT copied (`data/dspconsole/state.json`, `~/.dspc-profile`): it is created on the mini in step 2 — one interactive sign-in with MFA.

If the mini is set up later from a newer MacBook state, run the same `rsync` again; it only transfers what changed. (The repo is not on GitHub; if that changes, `git clone` replaces this step.)

## 2. Install (once; the script is idempotent)
```
cd ~/lastmile-dsp-italy/dsp-console-collector
bash setup_mac.sh 08:15
```
What it does: finds Python ≥ 3.11 (installs `python@3.12` via Homebrew if needed), creates `.venv`, installs the requirements and Playwright's Chromium, checks `.env` (creates it from `.env.example` and stops if it is missing), checks the console session — if there is none it opens a Chromium window for the sign-in (email, password, MFA typed by you; nothing is stored in the repo except the exported cookies in `data/dspconsole/state.json`, mode 600) — then installs the launchd task `com.otl.dspc-daily` for your user from `com.otl.dspc-daily.plist.template` with the mini's paths, and runs `dspc.py discover` as a first check (station list + page manifests).

Sign-in must be done at the Mac mini's screen or via Screen Sharing (the browser window needs a display). Headless runs afterwards do not.

## 3. Verify
```
cd ~/lastmile-dsp-italy/dsp-console-collector && . .venv/bin/activate
bash daily_dspc.sh; tail -30 logs/dspc_$(date +%Y-%m-%d).log      # a full run, same as the scheduled one
launchctl print gui/$(id -u)/com.otl.dspc-daily | grep -E "state|last exit"
```
In Supabase (`dsp.import_runs`) the newest row should show `host = <mac-mini name>`, `status = succeeded`.

## 4. Switch the MacBook off this job (after the mini has run cleanly once)
On the MacBook: `launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.otl.dspc-daily.plist`. Both machines running it is harmless (idempotent upserts, snapshot pruning per period), just redundant. The Lighthouse/QuickSight job (`com.otl.lighthouse-daily`, `daily_update.sh`) is separate and stays where it is unless moved the same way.

## Day to day
- Session expiry: the job exits with code 3, writes `NEEDS_LOGIN` to `logs/dspc_<date>.log` and shows a macOS notification. Fix: `python dspc.py login` on the mini (MFA), nothing else.
- Keep the mini awake at the scheduled time: System Settings → Energy → "Prevent automatic sleeping when the display is off" (or `sudo pmset -a sleep 0`). launchd runs missed calendar jobs when the Mac wakes, but only if it was asleep, not off.
- Stations: `DSPC_STATIONS=DIT8` in `.env` (comma-separated to add more); `DSPC_WEEKS` (default 3) is how many recent weeks each run refreshes; `DSPC_COMPANY_TOTALS=0` disables the company-wide (station=ALL) pull.
- Run now by hand: `launchctl kickstart -k gui/$(id -u)/com.otl.dspc-daily`. Change the hour: `bash setup_mac.sh 07:30`.
- Logs older than 60 days are deleted by the job itself. Raw artefacts under `data/dspconsole/raw/` grow (~2 MB/day); prune by date when needed.
