"""Captura «antes» de los 5 casos del informe (build actual, ?debug=1)."""
import asyncio, json, re, sys
from playwright.async_api import async_playwright
JSX = sys.argv[2] if len(sys.argv) > 2 else "src/Dashboard.jsx"
URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/?debug=1"
OUT = sys.argv[3] if len(sys.argv) > 3 else "cases_before.json"
H = re.search(r'ACCESS_HASH\s*=\s*"([0-9a-f]+)"', open(JSX).read()).group(1)
ALL = ["UIT4", "UIT1", "UIT7", "UBA1", "UIL7"]
READ = """() => { const out = {kpi:{}, rows:{}};
  document.querySelectorAll('[data-kpi]').forEach(e => out.kpi[e.dataset.kpi] = e.textContent.trim());
  document.querySelectorAll('[data-row]').forEach(e => { (out.rows[e.dataset.row] = out.rows[e.dataset.row] || []).push({...e.dataset}); });
  const sel = document.querySelector('#sc-week'); out.scWeekOptions = sel ? [...sel.options].map(o => o.value) : null;
  const wk = document.querySelector('#wk-to'); out.wkOptions = wk ? [...wk.options].map(o => o.value) : null;
  out.text = document.body.innerText; return out; }"""
async def main():
    res = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1400, "height": 1000})
        await pg.goto(URL); await pg.evaluate(f'localStorage.setItem("dsp_it_access", JSON.stringify({{h:"{H}",exp:{10**13}}}))'); await pg.reload(); await pg.wait_for_timeout(1500)
        async def setf(**a): await pg.evaluate("(a)=>window.__dsp.set(a)", a); await pg.wait_for_timeout(150)
        async def read(): return await pg.evaluate(READ)
        def grab(r, keys): return {k: r["kpi"].get(k) for k in keys}
        # Caso 1: 2026 · UIT4 · W46–W50
        await setf(view="goals", year=2026, **{"from": "2026-W46", "to": "2026-W50"}, stations=["UIT4"]); r = await read()
        res["c1_uit4_w46_w50"] = {**grab(r, ["header-range", "scope-summary", "sc-week", "sc-orders", "sc-late", "sc-ftfdf", "sc-ftdc", "sc-ftpdf", "sc-dnr", "sc-rca-total", "sc-routes", "sc-rfc", "sc-latePk", "sc-latePkFW"]), "scWeekOptions": r["scWeekOptions"], "title": re.search(r"Last Mile \| [^\n]*", r["text"]).group(0) if re.search(r"Last Mile \| [^\n]*", r["text"]) else None}
        # Caso 1b: rango amplio 2026, elegir WK50, cambiar a UIT7
        await setf(view="goals", year=2026, **{"from": "2026-W1", "to": "2026-W51"}, stations=["UIT4"]); await pg.select_option("#sc-week", "2026-W50"); await pg.wait_for_timeout(150)
        r = await read(); res["c1b_uit4_pick_w50"] = grab(r, ["sc-week", "sc-orders", "sc-late"])
        await setf(stations=["UIT7"]); r = await read(); res["c1b_switch_uit7"] = {**grab(r, ["sc-week", "sc-orders", "sc-late", "sc-empty"]), "scWeekOptions": r["scWeekOptions"]}
        await setf(stations=["UIT4"]); r = await read(); res["c1b_back_uit4"] = grab(r, ["sc-week"])
        # Caso 2: UIT4+UIT1 W50 late pickup
        await setf(view="goals", year=2026, **{"from": "2026-W50", "to": "2026-W50"}, stations=["UIT4", "UIT1"]); r = await read()
        res["c2_pair_w50"] = grab(r, ["sc-week", "sc-orders", "sc-routes", "sc-late", "sc-latePk", "sc-latePkFW", "sc-rfc", "sc-dpr"])
        for st in ("UIT4", "UIT1"):
            await setf(stations=[st]); r = await read(); res[f"c2_{st}_w50"] = grab(r, ["sc-orders", "sc-routes", "sc-late", "sc-latePk", "sc-latePkFW", "sc-rfc"])
        # Caso 3: selector de semanas
        await setf(view="goals", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=ALL); r = await read()
        res["c3_periods_2026"] = {"last": r["wkOptions"][-1], "n": len(r["wkOptions"])}
        await setf(year="ALL"); r = await read(); res["c3_periods_all"] = {"last": r["wkOptions"][-1], "n": len(r["wkOptions"])}
        per = await pg.evaluate("window.__dsp.periods()"); res["c3_catalogue_last"] = per[-1]
        # Caso 4: ventanas UIT4 W51 y W46–W51
        await setf(view="windows", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=["UIT4"]); r = await read()
        m = re.search(r"[^\n]*per executed route[^\n]*", r["text"])
        res["c4_uit4_w51"] = {**grab(r, ["win-coverage", "win-late", "win-gt15", "win-lmdp", "win-exec", "win-compliance"]), "perRoute": m.group(0) if m else None, "hourRows": [(x["hour"], x["g"], x["exec"]) for x in r["rows"].get("win", [])], "dayRows": [(x["day"], x["g"]) for x in r["rows"].get("winday", [])]}
        await setf(**{"from": "2026-W46", "to": "2026-W51"}); r = await read(); m = re.search(r"[^\n]*per executed route[^\n]*", r["text"])
        res["c4_uit4_w46_w51"] = {**grab(r, ["win-coverage", "win-late", "win-gt15", "win-exec"]), "perRoute": m.group(0) if m else None, "heatDays": len(r["rows"].get("winday", []))}
        # Caso 5: UIT4 W46–W50 heat
        await setf(**{"from": "2026-W46", "to": "2026-W50"}); r = await read()
        days = r["rows"].get("winday", []); res["c5_uit4_w46_w50"] = {**grab(r, ["win-coverage", "win-late", "win-gt15", "win-drivers-shown"]), "heatDays": len(days), "heatSum": sum(int(x["g"]) for x in days), "heatFirst": days[-1]["day"] if days else None, "heatLast": days[0]["day"] if days else None, "hourSum": sum(int(x["g"]) for x in r["rows"].get("win", []))}
        await b.close()
    json.dump(res, open(OUT, "w"), indent=1); print(json.dumps(res, indent=1))
asyncio.run(main())
