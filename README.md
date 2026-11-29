# ⚡ Excelerator

Triggers an SCE→MHS baseload and pulls every cutover report straight into
Excel and PDF — no manual gcloud commands, no copy-pasting signed URLs out of
a terminal, no Copilot prompts.

Generates: **Error Report**, **Last Count Date Error Report**, **Comparison Report**, **Fusion Inventory Report**,
**MHS Snapshot**, **SCE Snapshot** - each saved as `.json`, `.xlsx` and `.pdf`
into a timestamped folder per run.

---

## Two ways to run it

- **Desktop exe** (below): each person runs their own copy; needs the Google
  Cloud SDK installed.
- **Hosted** (free): one shared link, a password, no SDK needed - see
  **[DEPLOY.md](DEPLOY.md)**. Read its security section first: it puts a
  service-account key on a server.

---

## Read this first: what the .exe does and doesn't remove

Packaging removes the **Python / Streamlit** setup for your teammates. It
**cannot** bundle the Google Cloud SDK, because Excelerator shells out to the
real `gcloud` command the same way you do by hand.

So each teammate still needs, one time:

1. **Google Cloud SDK installed**, with `gcloud` either on their PATH or its
   exact path entered during first-run setup (see below).
2. **A service account key JSON** they have access to.

Both of these are asked for automatically the first time Excelerator opens
on a machine — see "First-run setup" below. Everything else (Python,
Streamlit, openpyxl, reportlab, the native window) is inside the exe.

If you'd rather teammates didn't need the SDK either, that's doable but a
bigger change: swapping the `gcloud` shell-outs for the Google Cloud Python
client libraries, which authenticate directly from the key file. Contained
to `gcloud_ops.py` if you want it later.

---

## It's a real desktop app, not "opens your browser"

Excelerator runs the Streamlit server in a background thread and shows it in
its own native window (via `pywebview`) instead of a browser tab — no address
bar, no other tabs, just the app.

This is also what fixes the "close the window, backend won't die, relaunch
does nothing" problem: closing the window hard-exits the *entire* process,
server included, immediately. There's nothing left running for a relaunch to
collide with. On top of that, each launch picks a free port on its own rather
than a fixed one, so even a leftover process from something unexpected can't
block a fresh start. Opening the exe again while Excelerator is already open
just opens a second window onto the same running app, the way you'd expect
from any normal desktop program.

## First-run setup

The very first time Excelerator opens on a machine, it shows a short setup
screen instead of the main app:

1. **Google Cloud SDK** — auto-detects `gcloud` if it's on PATH; otherwise
   paste its full path (get it from `where gcloud` in a terminal).
2. **Service account key** — path to the `.json` key file.
3. **Reports folder** — where output gets saved.

This is saved to a small settings file per Windows user
(`%APPDATA%\Excelerator\settings.json`) and reused on every future launch —
each teammate configures it once. All three fields stay editable afterward
from the sidebar, and there's a **"Redo first-time setup"** button there too
if someone wants to start over.

---

## Building the .exe (you do this once, on Windows)

The build must run on Windows — PyInstaller produces a binary for the OS it
runs on.

```
build_exe.bat
```

Installs dependencies, runs PyInstaller, and produces:

```
dist\Excelerator\
    Excelerator.exe      <- teammates double-click this
    _internal\...        <- bundled runtime, leave it alone
```

**Before sharing:** double-click it yourself first. Confirm it opens in its
own window, and that after closing that window, `Excelerator.exe` is
actually gone from Task Manager. `build_exe.bat` reminds you of this at the
end - it's the one thing worth checking manually since it can't be verified
from outside a real Windows/WebView2 environment.

**To share:** zip the whole `dist\Excelerator` folder and send it. Teammates
unzip anywhere and double-click `Excelerator.exe`.

Notes:
- First launch takes a few seconds while the runtime starts.
- Keep the folder together - `Excelerator.exe` needs `_internal\` beside it.
- The native window needs the **Microsoft Edge WebView2 Runtime**, which
  ships built into Windows 11 and has shipped via Windows Update on Windows
  10 since 2022 - normally already present. If it's genuinely missing (fully
  offline/locked-down images), grab the small Evergreen Bootstrapper from
  Microsoft; no admin rights needed for a per-user install.
- Windows SmartScreen may warn on an unsigned exe ("More info" ->
  "Run anyway"). Code-signing removes this if your org has a certificate.
- Some corporate AV scanners quarantine unsigned PyInstaller exes - IT
  allow-listing the folder is the usual fix.

## Running from source instead (no build)

```
pip install -r requirements.txt
streamlit run app.py
```
(Opens in your browser rather than a native window - the packaged exe is
what gives you the window + auto-shutdown behavior.)

---

## How it works

1. **Trigger** - authenticates with the service account, sets the project,
   generates a correlation ID, and publishes the baseload message. Shows the
   correlation ID and Pub/Sub message ID, both copyable.
2. **Generate Reports** - for each report, polls
   `gcloud pubsub subscriptions pull <subscription> | findstr <correlationId>`,
   pulls the signed URL out of the matching message, downloads it, unwraps
   gzip/zip automatically, then builds the `.xlsx` and `.pdf`.
3. **Summary** - each finished report appears with a Preview button (opens
   the PDF) and its key figures.

**Polling is round-robin.** Every pass tries all outstanding reports, so a
report that's slow to publish never blocks ones that are ready - those show
up in the summary and are previewable while the rest keep retrying. Default
timeout is 1 hour, adjustable in `config.py`
(`FETCH_POLL_INTERVAL_SECONDS`, `FETCH_MAX_WAIT_SECONDS`).

You can also skip the trigger entirely: paste an existing correlation ID
into the field and go straight to Generate Reports.

---

## Two error reports from one subscription

The error subscription now returns **two** messages for a single correlation
ID. Excelerator pulls the subscription once per pass and builds a report from
each: the usual **Error Report**, plus the **Last Count Date Error Report**
(same Excel/PDF layout, same Summary figures, own card on the summary page).

How the two messages are told apart (`config.py`, the `match_hints` on
`last_count_date_error_report`):

1. A message whose text contains a hint (`lastcount` / `countdate`, ignoring
   case and punctuation) is the Last Count Date report; the other is the
   Error Report.
2. If nothing in either message matches a hint, they're assigned by order of
   arrival (first = Error Report, second = Last Count Date) and the run log
   says "assigned by order". Edit the hints once you know what actually
   differs between the two messages.

If only one of the two ever arrives, the one that did still gets delivered
and the other is shown as unavailable with an explanation.

## Output

```
<reports root>/<storecode>_<yyyymmdd>_<hhmmss>/
    <store>_Error_Report_<date>_<time>.json / .xlsx / .pdf
    <store>_last-count-date-error-report_<date>_<time>.json / .xlsx / .pdf
    <store>_Comparison_Report_<date>_<time>.json / .xlsx / .pdf
    <store>_Fusion_Inventory_Report_<date>_<time>.json / .xlsx / .pdf
    <store>_MHS_Snapshot_Report_<date>_<time>.json / .xlsx / .pdf
    <store>_SCE_Snapshot_Report_<date>_<time>.json / .xlsx / .pdf
```

Every file from the same run shares the same date/time stamp as the folder
itself, so anything can be traced back to its run at a glance.

The `.xlsx` files were verified cell-for-cell against the Copilot-generated
reference files - MHS Snapshot and SCE Snapshot matched exactly across all
160,362 and 79,296 cells respectively.

**PDFs:** every table has full grid borders on every cell, matching the
xlsx. Error Report and Comparison Report both put their **Summary as a
standalone first page**, with the detail sheets starting fresh on the page
after. Fusion Inventory has 18 columns, which get cramped on a landscape
page regardless of borders - the `.xlsx` is the readable version for that
one; treat its PDF as an archival copy.

---

## Files

```
app.py               Streamlit UI
config.py            project id, subscriptions, columns, colors, polling settings
gcloud_ops.py        auth / trigger / poll / download + unwrap
report_builder.py    JSON -> xlsx (+ pdf) per report
pdf_builder.py       fast paginated, bordered PDF writer
settings.py          persisted per-user settings (gcloud path, key file, output folder)
run_excelerator.py   desktop entry point: native window, single-instance, clean shutdown
excelerator.ico      app icon
Excelerator.spec     PyInstaller build recipe
build_exe.bat        one-click build
requirements.txt     what's needed to run it (desktop or hosted)
requirements-desktop.txt  extras for building the .exe
hosted.py            hosted mode: password gate, per-session folders, zip
make_secrets_toml.py turns a service-account key into the hosted secrets block
DEPLOY.md            free deployment guide
.streamlit/          Streamlit config + secrets template
```

Turning a report on or off is a one-line change: edit `ENABLED_REPORTS` in
`config.py`.

---

*Excelerator - by Satyam*
