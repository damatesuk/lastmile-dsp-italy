"""Exploración de las hojas «RFC - Deep Dive» y «DA Level View» de Lighthouse: pestañas, controles, visuales y columnas de los CSV."""
import sys, os, re, json, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from lighthouse_downloader import *  # noqa
out_dir = Path(sys.argv[1]); out_dir.mkdir(parents=True, exist_ok=True)
sheet = sys.argv[2]; export = sys.argv[3:]  # títulos (regex) de visuales a exportar
user = os.environ.get("QS_USERNAME"); pwd = os.environ.get("QS_PASSWORD")
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    kw = {"accept_downloads": True, "viewport": {"width": 1500, "height": 1700}}
    if STATE_FILE.exists(): kw["storage_state"] = str(STATE_FILE)
    ctx = browser.new_context(**kw); page = ctx.new_page(); page.set_default_timeout(30000)
    page.goto(DASH_URL, wait_until="domcontentloaded"); page.wait_for_timeout(6000)
    if not is_logged_in(page):
        login(page, user, pwd); page.goto(DASH_URL, wait_until="domcontentloaded"); page.wait_for_timeout(8000)
    ctx.storage_state(path=str(STATE_FILE)); dismiss_dialogs(page)
    tabs = page.get_by_role("tab").all_inner_texts(); log(f"Pestañas: {tabs}")
    open_sheet(page, sheet); expand_controls(page); page.wait_for_timeout(2000)
    ctrls = page.locator('[data-automation-id="sheet_control_value"]')
    log("Controles: " + json.dumps([(ctrls.nth(i).get_attribute("data-automation-context"), ctrls.nth(i).inner_text()[:40]) for i in range(ctrls.count())], ensure_ascii=False)[:1500])
    vis = page.locator('[data-automation-id="analysis_visual"]')
    titles = []
    for i in range(vis.count()):
        v = vis.nth(i); ctxt = v.get_attribute("data-automation-context") or ""
        txt = re.sub(r"\s+", " ", v.inner_text()[:160])
        titles.append((ctxt[:80], txt))
    log(f"Visuales ({len(titles)}): " + json.dumps(titles, ensure_ascii=False)[:3000])
    for pat in export:
        try:
            export_visual(page, pat, pat, out_dir / (re.sub(r"\W+", "_", pat)[:40] + ".csv"))
        except Exception as e:
            log(f"export {pat}: {e}", "WARN")
    browser.close()
