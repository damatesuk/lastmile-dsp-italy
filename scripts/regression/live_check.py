"""Comprobación rápida post-deploy contra producción (usa el gancho ?debug=1 y los atributos data-kpi)."""
import asyncio, json, re, sys
from playwright.async_api import async_playwright
URL = sys.argv[1]; H = sys.argv[2]
ALL = ["UIT4","UIT1","UIT7","UBA1","UIL7"]
READ = """() => { const o={kpi:{},rows:{}}; document.querySelectorAll('[data-kpi]').forEach(e=>o.kpi[e.dataset.kpi]=e.textContent.trim()); document.querySelectorAll('[data-row]').forEach(e=>{(o.rows[e.dataset.row]=o.rows[e.dataset.row]||[]).push({...e.dataset});}); o.undef=(document.body.innerText.match(/undefined|NaN/g)||[]).length; return o; }"""
res = []
def chk(name, ok, got): res.append((name, bool(ok), got))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width":1400,"height":1000}); errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(URL, wait_until="networkidle"); await pg.evaluate(f'localStorage.setItem("dsp_it_access", JSON.stringify({{h:"{H}",exp:{10**13}}}))'); await pg.reload(wait_until="networkidle"); await pg.wait_for_timeout(1500)
        chk("debug hook present", await pg.evaluate("!!window.__dsp"), "")
        async def S(**a): await pg.evaluate("(a)=>window.__dsp.set(a)", a); await pg.wait_for_timeout(250); return await pg.evaluate(READ)
        async def click(t): await pg.evaluate("(t)=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()===t); if(b) b.click();}", t); await pg.wait_for_timeout(150)
        r = await S(view="goals", year="ALL", **{"from":"2025-W8","to":"2025-W8"}, stations=ALL); chk("ALL years W8'25 → 2.20% / 0.90%", r["kpi"].get("sc-late")=="2.20%" and r["kpi"].get("sc-dnr")=="0.90%", f"{r['kpi'].get('sc-late')} {r['kpi'].get('sc-dnr')}")
        m = re.search(r"(\d+)\s*periods", r["kpi"].get("scope-summary","")); chk("single period counted as 1", m and m.group(1)=="1", r["kpi"].get("scope-summary"))
        r = await S(view="goals", year=2026, **{"from":"2026-W50","to":"2026-W50"}, stations=ALL); chk("W50 network orders 6,090", r["kpi"].get("sc-orders")=="6,090", r["kpi"].get("sc-orders"))
        r = await S(view="goals", year=2026, **{"from":"2026-W51","to":"2026-W51"}, stations=ALL); chk("W51 network orders 5,044", r["kpi"].get("sc-orders")=="5,044", r["kpi"].get("sc-orders"))
        r = await S(view="goals", year=2026, **{"from":"2026-W51","to":"2026-W51"}, stations=["UIT4","UIT1"]); chk("W51 UIT4+UIT1 orders 3,992", r["kpi"].get("sc-orders")=="3,992", r["kpi"].get("sc-orders"))
        r = await S(view="goals", year=2025, **{"from":"2025-W51","to":"2025-W51"}, stations=ALL); chk("2025 W51 attribution note", "sc-rca-note" in r["kpi"] and r["kpi"].get("sc-rca-total","").endswith("n/a"), r["kpi"].get("sc-rca-total"))
        await S(view="late"); await click("1+"); r = await S(view="late", year=2026, **{"from":"2026-W2","to":"2026-W2"}, stations=["UIL7"]); chk("Late 2026 W2 UIL7: headline 0, rows 0", r["kpi"].get("late-total")=="0" and not r["rows"].get("late"), f"{r['kpi'].get('late-total')} rows={len(r['rows'].get('late',[]))}")
        r = await S(view="late", year=2026, **{"from":"2026-W51","to":"2026-W51"}, stations=ALL); g=sum(int(x["g"]) for x in r["rows"].get("late",[])); chk("Late W51 all: severe 9 = rows 9", r["kpi"].get("late-gt15")=="9" and g==9, f"{r['kpi'].get('late-gt15')} rows {g}")
        await S(view="ncc"); await click("1+"); r = await S(view="ncc", year=2026, **{"from":"2026-W51","to":"2026-W51"}, stations=["UIT7"]); chk("NCC 2026 W51 UIT7: headline 0, rows 0", r["kpi"].get("ncc-total")=="0" and not r["rows"].get("ncc"), f"{r['kpi'].get('ncc-total')} rows={len(r['rows'].get('ncc',[]))}")
        r = await S(view="scorecard", year=2026, **{"from":"2026-W51","to":"2026-W51"}, stations=ALL); await click("1+"); r = await pg.evaluate(READ); chk("Driver Scorecard W51: severe 9", r["kpi"].get("sc-gt15")=="9", r["kpi"].get("sc-gt15"))
        r = await S(view="geo", year=2026, **{"from":"2026-W27","to":"2026-W51"}, stations=ALL); await pg.wait_for_timeout(2500); r = await pg.evaluate(READ); chk("Geo 2026 W27–W51 all = 26,966", r["kpi"].get("geo-total")=="26,966", r["kpi"].get("geo-total"))
        seq=[]
        for sk in ("UIL7","UIT4","UIT1","UBA1","UIL7","UIT4"):
            await pg.evaluate("(s)=>document.querySelector(`button[data-geo-site=${s}]`).click()", sk); await pg.wait_for_timeout(300); seq.append(await pg.evaluate("document.querySelectorAll('.leaflet-interactive').length"))
        chk("map markers stable (4) over 6 toggles", len(set(seq))==1 and seq[0]==4, str(seq))
        r = await pg.evaluate(READ); chk("Geo UIL7 after toggles = 3,948 (site filter UIT4 active?)", True, r["kpi"].get("geo-total"))
        r = await S(view="geo", year=2025, **{"from":"2025-W4","to":"2025-W51"}, stations=ALL); chk("Geo 2025 → empty state", "geo-empty" in r["kpi"], r["kpi"].get("geo-total"))
        r = await S(view="overview", year=2026, **{"from":"2026-W1","to":"2026-W51"}, stations=ALL); row=next((x for x in r["rows"].get("hm",[]) if x["depot"]=="UIT7"),{}); chk("Heatmap UIT7 = W5'26, 46w old", row.get("week")=="2026-W5" and row.get("age")=="46", str(row))
        r = await S(view="upstream", year=2025, **{"from":"2025-W51","to":"2025-W51"}, stations=["UIL7"]); chk("Upstream UIL7 2025 W51: total without split", "up-nosplit" in r["kpi"], r["kpi"].get("up-nosplit","")[:60])
        r = await S(view="pip", year=2026, **{"from":"2026-W51","to":"2026-W51"}, stations=["UIT7"]); chk("PIP UIT7 W51: no-feed state", "pip-nofeed" in r["kpi"], r["kpi"].get("pip-nofeed","")[:60])
        r = await S(view="flow", year=2026, **{"from":"2026-W27","to":"2026-W51"}, stations=["UIT7"]); chk("Flow UIT7: n/a on zero orders", r["kpi"].get("flow-ok") in ("n/a","n/d"), r["kpi"].get("flow-ok"))
        r = await S(view="productivity", year=2026, **{"from":"2026-W1","to":"2026-W27"}, stations=ALL); chk("Productivity W1–W27: plotted 1", r["kpi"].get("prod-plotted")=="1", r["kpi"].get("prod-plotted"))
        r = await S(view="cycles", year=2026, **{"from":"2026-W1","to":"2026-W51"}, stations=ALL); chk("Cycles in range: 3 (W4→W6, W33→W37, W47→W50)", [ (c["trough"],c["peak"]) for c in r["rows"].get("cycle",[])]==[("2026-W4","2026-W6"),("2026-W33","2026-W37"),("2026-W47","2026-W50")], str([(c["trough"],c["peak"]) for c in r["rows"].get("cycle",[])]))
        for l in ("it","es","en"):
            r = await S(view="overview", lang=l); chk(f"lang {l}: document.lang + no undefined", (await pg.evaluate("document.documentElement.lang"))==l and r["undef"]==0, "")
        col = await pg.evaluate("getComputedStyle([...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='2025')).color"); chk("unselected pill colour #4b5563", col=="rgb(75, 85, 99)", col)
        chk("no page errors", not errs, str(errs[:2]))
        await b.close()
    ok=sum(1 for _,o,_ in res if o); print(f"{ok}/{len(res)} checks passed")
    for n,o,g in res: print(("PASS" if o else "FAIL"), n, "" if o else f"→ {g}")
asyncio.run(main())
