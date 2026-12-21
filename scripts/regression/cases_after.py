"""Captura «después» de los 5 casos + comprobaciones puntuales."""
import asyncio, json, re, sys
from playwright.async_api import async_playwright
JSX = sys.argv[2] if len(sys.argv) > 2 else "src/Dashboard.jsx"; URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/?debug=1"
H = re.search(r'ACCESS_HASH\s*=\s*"([0-9a-f]+)"', open(JSX).read()).group(1)
ALL = ["UIT4", "UIT1", "UIT7", "UBA1", "UIL7"]
READ = """() => { const out = {kpi:{}, rows:{}};
  document.querySelectorAll('[data-kpi]').forEach(e => out.kpi[e.dataset.kpi] = e.textContent.trim());
  document.querySelectorAll('[data-row]').forEach(e => { (out.rows[e.dataset.row] = out.rows[e.dataset.row] || []).push({...e.dataset}); });
  const sel = document.querySelector('#sc-week'); out.scWeekOptions = sel ? [...sel.options].map(o => o.text) : null;
  const wk = document.querySelector('#wk-to'); out.wkOptions = wk ? [...wk.options].map(o => o.value) : null;
  out.undef = (document.body.innerText.match(/undefined|NaN/g) || []).length; out.text = document.body.innerText; return out; }"""
async def main():
    res = {}; errs = []
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1400, "height": 1000}); pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.evaluate(f'localStorage.setItem("dsp_it_access", JSON.stringify({{h:"{H}",exp:{10**13}}}))'); await pg.reload(); await pg.wait_for_timeout(1500)
        async def setf(**a): await pg.evaluate("(a)=>window.__dsp.set(a)", a); await pg.wait_for_timeout(150)
        async def read(): return await pg.evaluate(READ)
        def grab(r, keys): return {k: r["kpi"].get(k) for k in keys}
        await setf(view="goals", year=2026, **{"from": "2026-W46", "to": "2026-W50"}, stations=["UIT4"]); r = await read()
        res["c1_range"] = {**grab(r, ["header-range", "sc-title", "sc-stations", "sc-range", "sc-orders", "sc-late", "sc-method-late", "sc-delta-late", "sc-ftfdf", "sc-ftdc", "sc-ftpdf", "sc-dnr", "sc-rca-total", "sc-rca-note", "sc-routes", "sc-rfc", "sc-latePk", "sc-latePkFW", "sc-goal-seq"]), "undef": r["undef"]}
        await setf(scMode="single"); r = await read(); res["c1_single_default"] = {**grab(r, ["sc-title", "sc-week", "sc-orders", "sc-late", "sc-method-late", "sc-delta-late"]), "opts": r["scWeekOptions"]}
        await setf(**{"from": "2026-W1", "to": "2026-W51"}, focus="2026-W50"); r = await read(); res["c1b_pick_w50"] = grab(r, ["sc-title", "sc-orders", "sc-late"])
        await setf(stations=["UIT7"]); r = await read(); res["c1b_uit7"] = {**grab(r, ["sc-title", "sc-week", "sc-nodata-week", "sc-last-available", "sc-orders"]), "optsHead": (r["scWeekOptions"] or [])[:3]}
        await pg.click('[data-kpi="sc-last-available"]'); await pg.wait_for_timeout(150); r = await read(); res["c1b_uit7_last"] = grab(r, ["sc-title", "sc-late", "sc-orders"])
        await setf(focus="2026-W50", stations=["UIT4"], view="overview"); await setf(view="goals"); r = await read(); res["c1b_back_uit4_after_tab"] = grab(r, ["sc-title", "sc-late"])
        await setf(scMode="range", **{"from": "2026-W50", "to": "2026-W50"}, stations=["UIT4", "UIT1"]); r = await read()
        res["c2_pair"] = grab(r, ["sc-title", "sc-stations", "sc-orders", "sc-routes", "sc-late", "sc-method-late", "sc-latePk", "sc-method-latePk", "sc-latePkFW", "sc-method-latePkFW", "sc-rfc", "sc-method-rfc", "sc-dpr"])
        await setf(stations=ALL); r = await read(); res["c2_network_w50"] = grab(r, ["sc-title", "sc-stations", "sc-orders", "sc-late", "sc-method-late", "sc-latePk", "sc-method-latePk", "sc-latePkFW"])
        await setf(**{"from": "2026-W51", "to": "2026-W51"}); r = await read(); res["c3_wk_opts_2026"] = {"last": r["wkOptions"][-1], "n": len(r["wkOptions"])}
        await setf(year="ALL"); r = await read(); res["c3_wk_opts_all"] = {"last": r["wkOptions"][-1], "n": len(r["wkOptions"])}
        await setf(year=2026, **{"from": "2026-W52", "to": "2026-W52"}, stations=ALL); r = await read(); res["c3_w52_scorecard"] = {**grab(r, ["header-range", "sc-empty", "sc-title"]), "undef": r["undef"]}
        await setf(view="windows"); r = await read(); res["c3_w52_windows"] = {**grab(r, ["win-coverage", "win-pending", "win-late", "win-gt15", "win-exec", "win-rate", "win-heat-total"]), "days": [(x["day"], x["g"], x["state"], x["exec"]) for x in r["rows"].get("winday", [])]}
        await setf(view="windows", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=["UIT4"]); r = await read()
        res["c4_w51"] = {**grab(r, ["win-coverage", "win-pending", "win-late", "win-gt15", "win-lmdp", "win-exec", "win-rate", "win-compliance-line", "win-heat-total"]), "rateSub": re.search(r"[^\n]*covered days[^\n]*", r["text"]).group(0) if re.search(r"[^\n]*covered days[^\n]*", r["text"]) else None,
                         "hours": [(x["hour"], x["g"], x["exec"], x["covDays"], x["covG"], x["covExec"]) for x in r["rows"].get("win", [])], "days": [(x["day"], x["g"], x["state"], x["exec"]) for x in r["rows"].get("winday", [])]}
        await setf(**{"from": "2026-W46", "to": "2026-W51"}); r = await read(); res["c4_w46_w51"] = {**grab(r, ["win-coverage", "win-late", "win-gt15", "win-exec", "win-rate", "win-heat-total", "win-heat-page"]), "heatDays": len(r["rows"].get("winday", []))}
        await setf(**{"from": "2026-W46", "to": "2026-W50"}); r = await read(); days = r["rows"].get("winday", [])
        res["c5_w46_w50"] = {**grab(r, ["win-coverage", "win-late", "win-gt15", "win-exec", "win-rate", "win-heat-total", "win-heat-page", "win-drivers-shown"]), "heatDays": len(days), "heatSum": sum(int(x["g"] or 0) for x in days), "first": days[-1]["day"], "last": days[0]["day"], "undef": r["undef"]}
        await setf(view="goals"); r = await read(); res["c5_uit4_w46_w50_scorecard"] = grab(r, ["sc-late", "sc-method-late", "sc-orders"])
        res["errors"] = errs
        await b.close()
    json.dump(res, open(sys.argv[3] if len(sys.argv) > 3 else "cases_after.json", "w"), indent=1); print(json.dumps(res, indent=1, ensure_ascii=False))
asyncio.run(main())
