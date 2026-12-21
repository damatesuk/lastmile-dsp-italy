"""Captura el estado «antes» de las reproducciones de la auditoría sobre la build actual (HEAD) en http://localhost:4173."""
import asyncio, json, re, sys
from playwright.async_api import async_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/"
src = open("/home/claude/fix/Dashboard.head.jsx", encoding="utf-8").read()
H = re.search(r'ACCESS_HASH\s*=\s*"([0-9a-f]+)"', src).group(1)

async def tab(pg, name):
    await pg.get_by_role("button", name=re.compile("^" + re.escape(name) + "$")).first.click(); await pg.wait_for_timeout(350)

async def year(pg, y):
    await pg.locator("button", has_text=re.compile(f"^{y}$")).first.click(); await pg.wait_for_timeout(250)

async def weeks(pg, a, b):
    sels = pg.locator("select"); await sels.nth(0).select_option(a); await sels.nth(1).select_option(b); await pg.wait_for_timeout(250)

async def station(pg, st):
    # la barra de filtros es el segundo grupo de botones; el botón ALL de estaciones es el 1º "ALL" tras los años
    await pg.locator("button", has_text=re.compile(f"^{st}$")).first.click(); await pg.wait_for_timeout(250)

async def station_only(pg, st):
    await pg.locator("button", has_text=re.compile("^ALL$")).first.click(); await pg.wait_for_timeout(150)
    await station(pg, st)

async def text(pg): return await pg.inner_text("body")

async def main():
    out = {}
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1400, "height": 1000})
        await pg.goto(URL); await pg.evaluate(f'localStorage.setItem("dsp_it_access", JSON.stringify({{h:"{H}",exp:{10**13}}}))'); await pg.reload(); await pg.wait_for_timeout(1500)
        # 1. catálogo de semanas
        await year(pg, "All"); opts = await pg.locator("select").nth(0).locator("option").all_inner_texts(); out["allYears_weekOptions"] = len(opts)
        await year(pg, "2026"); o26 = await pg.locator("select").nth(0).locator("option").all_inner_texts(); out["2026_weekOptions"] = o26
        await year(pg, "2025"); o25 = await pg.locator("select").nth(0).locator("option").all_inner_texts(); out["2025_weekOptions_n"] = len(o25)
        # Scorecard All years W8–W8
        await tab(pg, "Scorecard"); await year(pg, "All"); await weeks(pg, "W8", "W8"); t = await text(pg); out["scorecard_ALL_W8"] = "no data in the selected range" in t
        await year(pg, "2025"); await weeks(pg, "W8", "W8"); t = await text(pg)
        m = re.search(r"LATES \+15\n([\d.]+%)", t); d = re.search(r"DNR\n([\d.]+%)", t); out["scorecard_2025_W8"] = {"late": m and m.group(1), "dnr": d and d.group(1)}
        # 2025 W20 / W22 network
        for w in ("W20", "W22"):
            await weeks(pg, w, w); t = await text(pg); out[f"scorecard_2025_{w}_nodata"] = "no data in the selected range" in t
        # 2025 W51 FTPDF + attributed orders
        await weeks(pg, "W51", "W51"); await pg.get_by_role("button", name="FTPDF").first.click(); await pg.wait_for_timeout(200); t = await text(pg)
        m = re.search(r"FTPDF\n([\d.]+%)", t); n = re.search(r"Orders with this defect in the week: (\d+)", t); out["scorecard_2025_W51_ftpdf"] = {"val": m and m.group(1), "attributed": n and n.group(1)}
        # Late Drivers 2026 W2 UIL7 min 1+
        await tab(pg, "Late Drivers"); await year(pg, "2026"); await weeks(pg, "W2", "W2"); await station_only(pg, "UIL7")
        await pg.locator("button", has_text=re.compile("^1\\+$")).first.click(); await pg.wait_for_timeout(250); t = await text(pg)
        head = re.search(r"TOTAL LATE DEFECTS\n([\d,]+)", t); rows = re.findall(r"\n(\d+)\n[^\n]+\n(?:UIT\d|UBA1|UIL7)[^\n]*\n(\d+)\n", t)
        out["late_2026W2_UIL7"] = {"headline": head and head.group(1), "rows_total_col": [r[1] for r in rows][:5]}
        # Late W51 all stations
        await pg.locator("button", has_text=re.compile("^ALL$")).first.click(); await weeks(pg, "W51", "W51"); await pg.wait_for_timeout(250); t = await text(pg)
        sev = re.search(r"LATE \+15MIN\n([\d,]+)", t); out["late_2026W51_ALL"] = {"severe_headline": sev and sev.group(1), "rows_plus15": re.findall(r"\n(\d+)\n(\d+)\n\d+%\n", t)[:12]}
        # Driver Scorecard W51 all 1+
        await tab(pg, "Driver Scorecard"); await pg.locator("button", has_text=re.compile("^1\\+$")).first.click(); await pg.wait_for_timeout(250); t = await text(pg)
        mm = re.search(r"LATE DEFECTS\n([\d,]+)\n(\d+) severe", t); out["drvsc_2026W51_ALL"] = {"late_defects": mm.group(1) if mm else None, "severe": mm.group(2) if mm else None}
        # NCC 2026 W51 UIT7 1+
        await tab(pg, "NCC Drivers"); await station_only(pg, "UIT7"); await pg.locator("button", has_text=re.compile("^1\\+$")).first.click(); await pg.wait_for_timeout(250); t = await text(pg)
        out["ncc_2026W51_UIT7"] = {"headline": (lambda m: m.group(1) if m else None)(re.search(r"TOTAL NCC DEFECTS\n([\d,]+)", t)), "rows": re.findall(r"\n1\n([^\n]+)\n[^\n]*\n(?:UIT\d|UBA1|UIL7)[^\n]*\n(\d+)\n", t)[:3]}
        # Geo: headline constant, markers accumulate
        await tab(pg, "Geo View"); await pg.wait_for_timeout(2500); t = await text(pg); out["geo_total_2026W51_UIT7"] = (lambda m: m.group(1) if m else None)(re.search(r"TOTAL DEFECTS\n([\d,]+)", t))
        await year(pg, "2025"); await pg.wait_for_timeout(300); t = await text(pg); out["geo_total_2025_UIT7"] = (lambda m: m.group(1) if m else None)(re.search(r"TOTAL DEFECTS\n([\d,]+)", t))
        async def markers(): return await pg.evaluate("document.querySelectorAll('.leaflet-interactive').length")
        m0 = await markers(); seq = [m0]
        for sk in ("UIL7", "UIT4", "UIT1"):
            await pg.locator("button", has_text=re.compile(f"^{sk}$")).nth(1).click(); await pg.wait_for_timeout(400); seq.append(await markers())
        out["geo_marker_sequence"] = seq
        t = await text(pg); out["geo_UIL7_typechart_vs_attr"] = {"late_type_count": (lambda m: m.group(1) if m else None)(re.search(r"\nlate\n([\d,]+)\n", t)), "attr_first_row": (lambda m: m.group(2) if m else None)(re.search(r"late\n(Pickup Delay|Late Batch[^\n]*)\n([\d,]+)", t))}
        # Overview heatmap UIT7 2026 full range
        await tab(pg, "Overview"); await year(pg, "2026"); await pg.locator("button", has_text=re.compile("^ALL$")).first.click(); await pg.wait_for_timeout(300); t = await text(pg)
        out["overview_heatmap_UIT7"] = (lambda m: list(m.groups()) if m else None)(re.search(r"UIT7\n(W\d+)\n([\d.]+%)", t))
        # Upstream UIL7 2025 W51
        await tab(pg, "Upstream vs Controllable"); await year(pg, "2025"); await weeks(pg, "W51", "W51"); await station_only(pg, "UIL7"); t = await text(pg); out["upstream_UIL7_2025W51"] = "no FTFDF data" in t
        await tab(pg, "Overview"); t = await text(pg); out["overview_UIL7_2025W51_ftfdf"] = (lambda m: m.group(1) if m else None)(re.search(r"FTFDF: ([\d.]+%)", t))
        # PIP UIT7 W51 2026
        await tab(pg, "PIP Tracker"); await year(pg, "2026"); await weeks(pg, "W51", "W51"); await station_only(pg, "UIT7"); t = await text(pg)
        out["pip_UIT7_W51"] = {"days": (lambda m: m.group(1) if m else None)(re.search(r"(\d/7) days in the data", t)), "max_zero": "Max for the week: 0" in t}
        # Defect Flow UIT7 W27–W51
        await tab(pg, "Defect Flow"); await weeks(pg, "W27", "W51"); t = await text(pg); out["flow_UIT7"] = {"ok": (lambda m: m.group(1) if m else None)(re.search(r"% ORDERS OK\n([\d.]+%)", t)), "orders": (lambda m: m.group(1) if m else None)(re.search(r"ORDERS TOTAL\n([\d,]+)", t))}
        # Productivity W1–W27 2026
        await tab(pg, "Productivity"); await pg.locator("button", has_text=re.compile("^ALL$")).first.click(); await weeks(pg, "W1", "W27"); t = await text(pg); out["prod_W1_W27_cols"] = re.findall(r"\n(W\d+)\n", t)[:6]
        # Cycles
        await tab(pg, "UIT4 Cycles"); t = await text(pg); out["cycles"] = re.findall(r"CYCLE (\d)\nTROUGH\n([\d.]+%)\n(W\d+)\n→\nPEAK\n([\d.]+%)\n(W\d+)", t)
        # pill colour
        col = await pg.evaluate("getComputedStyle([...document.querySelectorAll('button')].find(b=>b.textContent.trim()==='2025')).color"); out["unselected_pill_color"] = col
        out["document_lang"] = await pg.evaluate("document.documentElement.lang")
        await b.close()
    print(json.dumps(out, indent=1, ensure_ascii=False))

asyncio.run(main())
