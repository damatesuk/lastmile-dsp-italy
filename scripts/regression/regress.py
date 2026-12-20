"""Regresión basada en datos: recorre 12 páginas × todos los periodos del catálogo × red + cada estación, y compara lo que
muestra la UI (atributos data-kpi / data-row) con el oráculo independiente (oracle.py)."""
import asyncio, json, re, sys, time
from collections import Counter
from playwright.async_api import async_playwright
from oracle import Data

URL = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:4173/?debug=1"
JSX = sys.argv[2] if len(sys.argv) > 2 else "/home/claude/fix/Dashboard.jsx"
D = Data(JSX)
H = re.search(r'ACCESS_HASH\s*=\s*"([0-9a-f]+)"', D.s).group(1)
ALL = ["UIT4", "UIT1", "UIT7", "UBA1", "UIL7"]
PAGES = ["goals", "pip", "overview", "depots", "upstream", "cycles", "ncc", "late", "scorecard", "productivity", "flow", "geo"]
READ_JS = """() => { const out = {kpi:{}, rows:{}, rec:[]};
  document.querySelectorAll('[data-kpi]').forEach(e => out.kpi[e.dataset.kpi] = e.textContent.trim());
  document.querySelectorAll('[data-row]').forEach(e => { (out.rows[e.dataset.row] = out.rows[e.dataset.row] || []).push({...e.dataset}); });
  document.querySelectorAll('[data-rec-head]').forEach(e => out.rec.push({...e.dataset}));
  out.undef = (document.body.innerText.match(/undefined|NaN/g) || []).length;
  return out; }"""
num = lambda s: None if s in (None, "—", "n/a", "n/d", "") else float(str(s).replace(",", "").replace("%", "").replace("≈", ""))
fails = []; checks = Counter(); known = []
def check(name, cond, detail=""):
    checks[name] += 1
    if not cond: fails.append(f"{name}: {detail}")
def fmtp(v): return None if v is None else f"{v:.2f}%"

async def main():
    t0 = time.time()
    async with async_playwright() as p:
        b = await p.chromium.launch(); pg = await b.new_page(viewport={"width": 1400, "height": 1000})
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        await pg.goto(URL); await pg.evaluate(f'localStorage.setItem("dsp_it_access", JSON.stringify({{h:"{H}",exp:{10**13}}}))'); await pg.reload(); await pg.wait_for_timeout(1500)
        async def setf(**a):
            await pg.evaluate("(a)=>window.__dsp.set(a)", a); await pg.wait_for_timeout(90)
        async def click_text(txt):
            await pg.evaluate("(t)=>{const b=[...document.querySelectorAll('button')].find(x=>x.textContent.trim()===t); if(b) b.click();}", txt); await pg.wait_for_timeout(60)
        async def read(): return await pg.evaluate(READ_JS)
        # mínimos a 1+ en las tres páginas de conductores (el estado persiste)
        for v in ("ncc", "late", "scorecard"):
            await setf(view=v); await click_text("1+")
        periods = D.periods
        scopes = [("ALL", ALL)] + [(st, [st]) for st in ALL]
        n = 0
        for P in periods:
            k, y, w = P["key"], P["year"], P["week"]
            for sname, S in scopes:
                allsel = len(S) == 5
                for page in PAGES:
                    await setf(view=page, year=y, **{"from": k, "to": k}, stations=S); n += 1
                    r = await read(); kpi, rows = r["kpi"], r["rows"]
                    check("no undefined/NaN", r["undef"] == 0, f"{page} {k} {sname}: {r['undef']}")
                    m = re.search(r"(\d+)\s*(periods|periodi|periodos)", kpi.get("scope-summary", "")); check("scope: 1 period", m and m.group(1) == "1", f"{page} {k} {sname}: {kpi.get('scope-summary')}")
                    if page == "goals":
                        has = (P["net"] or any(s in P["kpi"] for s in S)) if allsel else any(s in P["kpi"] for s in S)
                        if not has: check("sc empty when no data", "sc-empty" in kpi, f"{k} {sname}")
                        else:
                            exp = D.scope_values(y, w, S, allsel)
                            check("sc week selected", "sc-empty" not in kpi, f"{k} {sname}")
                            for f in ("late", "ftfdf", "ftpdf", "ftdc", "dnr"):
                                e = exp[f]; got = kpi.get(f"sc-{f}")
                                check(f"sc {f} value", (e is None and got == "—") or (e is not None and got is not None and abs(num(got) - e) < 0.006), f"{k} {sname}: ui {got} vs {e}")
                            if exp["orders"]: check("sc orders", num(kpi.get("sc-orders")) == exp["orders"], f"{k} {sname}: {kpi.get('sc-orders')} vs {exp['orders']}")
                            check("sc rca note when no FLOW", (k in D.FLOW) or ("sc-rca-note" in kpi), f"{k} {sname}")
                    elif page == "pip":
                        days = [iso for iso in D.DAILY if D.pk(*(lambda d: (d["year"], d["week"]))(next(x for x in periods if x["key"] == k))) == k]  # placeholder, recomputed below
                        # pedidos esperados del ámbito en la semana
                        import datetime as dt
                        sun = D.sunday(y, int(w[1:])); wd = [(sun + dt.timedelta(days=i)).isoformat() for i in range(7)]
                        def row_o(iso):
                            d = D.DAILY.get(iso)
                            if not d: return 0
                            if allsel: return (d.get("NETWORK") or {}).get("o", 0) or sum((d.get(s) or {}).get("o", 0) for s in S)
                            return sum((d.get(s) or {}).get("o", 0) for s in S)
                        exp_o = sum(row_o(iso) for iso in wd); exp_days = sum(1 for iso in wd if row_o(iso) > 0)
                        if exp_o == 0: check("pip empty/nofeed", ("pip-empty" in kpi) or ("pip-nofeed" in kpi), f"{k} {sname}")
                        else:
                            check("pip orders", num(kpi.get("pip-orders")) == exp_o, f"{k} {sname}: {kpi.get('pip-orders')} vs {exp_o}")
                            check("pip days", kpi.get("pip-days") == f"{exp_days}/7", f"{k} {sname}: {kpi.get('pip-days')} vs {exp_days}/7")
                    elif page == "overview":
                        for st in S:
                            rr = next((x for x in rows.get("hm", []) if x["depot"] == st), None); check("hm row present", rr is not None, f"{k} {st}")
                            if rr:
                                exp_w = k if st in P["kpi"] else ""; check("hm last observed week", rr["week"] == exp_w, f"{k} {st}: {rr['week']} vs {exp_w}")
                                row = next((x for x in D.DEPOT[st] if x["year"] == y and x["week"] == w), None)
                                got = kpi.get(f"ov-late-{st}"); e = row.get("late") if row else None
                                check("ov late", (e is None and got == "—") or (e is not None and got is not None and abs(num(got) - e) < 1e-9), f"{k} {st}: {got} vs {e}")
                    elif page == "upstream" and not allsel:
                        row = next((x for x in D.DEPOT[S[0]] if x["year"] == y and x["week"] == w), None)
                        if not row or row.get("ftfdf") is None: check("up empty", "up-empty" in kpi, f"{k} {sname}")
                        elif row.get("fondCtrl") is None: check("up nosplit shown", "up-nosplit" in kpi, f"{k} {sname}")
                        else: check("up split shown", "up-nosplit" not in kpi and "up-empty" not in kpi, f"{k} {sname}")
                    elif page == "cycles":
                        check("cycles single week → none", "cycles-empty" in kpi and not rows.get("cycle"), f"{k} {sname}")
                    elif page in ("ncc", "late", "scorecard"):
                        keys = [k] if P["drivers"] else []
                        sm = D.summarize(keys, S)
                        if page == "ncc":
                            check("ncc headline", num(kpi.get("ncc-total")) == sm["nccHead"], f"{k} {sname}: {kpi.get('ncc-total')} vs {sm['nccHead']}")
                            ui = {x["id"]: int(x["n"]) for x in rows.get("ncc", [])}; ex = {i: r["n"] for i, r in sm["ncc"].items() if r["n"] >= 1}
                            check("ncc rows match oracle", ui == ex, f"{k} {sname}: ui {sorted(ui.items())[:6]} vs {sorted(ex.items())[:6]}")
                            rec = r["rec"][0] if r["rec"] else None
                            check("ncc reconciliation identity", rec and int(rec["recHead"]) == int(rec["recRows"]) + int(rec["recBelow"]) + int(rec["recUnsplit"]) + int(rec["recRem"]), f"{k} {sname}: {rec}")
                            if rec and k in D.FLOW and int(rec["recRem"]) != 0: known.append(f"ncc remainder {rec['recRem']} at {k} {sname} (order-level week)")
                        elif page == "late":
                            check("late headline", num(kpi.get("late-total")) == sm["lateHead"], f"{k} {sname}: {kpi.get('late-total')} vs {sm['lateHead']}")
                            check("late severe headline", num(kpi.get("late-gt15")) == sm["gHead"], f"{k} {sname}: {kpi.get('late-gt15')} vs {sm['gHead']}")
                            ui = {x["id"]: (int(x["n"]), int(x["g"])) for x in rows.get("late", [])}; ex = {i: (r["n"], r["g"]) for i, r in sm["late"].items() if r["n"] >= 1}
                            check("late rows match oracle", ui == ex, f"{k} {sname}: ui {sorted(ui.items())[:5]} vs {sorted(ex.items())[:5]}")
                            for rec in r["rec"]:
                                check("late reconciliation identity", int(rec["recHead"]) == int(rec["recRows"]) + int(rec["recBelow"]) + int(rec["recUnsplit"]) + int(rec["recRem"]), f"{k} {sname}: {rec}")
                                if k in D.FLOW and int(rec["recRem"]) != 0: known.append(f"late remainder {rec['recRem']} at {k} {sname}")
                        else:
                            ui = {x["id"]: (int(x["ncc"]), int(x["late"]), int(x["g"])) for x in rows.get("sc", [])}
                            ex = {}
                            for i, rr in sm["ncc"].items(): ex[i] = [rr["n"], 0, 0]
                            for i, rr in sm["late"].items(): ex.setdefault(i, [0, 0, 0]); ex[i][1] = rr["n"]; ex[i][2] = rr["g"]
                            ex = {i: tuple(v) for i, v in ex.items() if v[0] + v[1] >= 1}
                            check("scorecard rows match oracle", ui == ex, f"{k} {sname}: {len(ui)} vs {len(ex)}")
                            check("scorecard tiles = Σ rows", num(kpi.get("sc-ncc")) == sum(v[0] for v in ui.values()) and num(kpi.get("sc-late")) == sum(v[1] for v in ui.values()) and num(kpi.get("sc-gt15")) == sum(v[2] for v in ui.values()) and num(kpi.get("sc-combined")) == num(kpi.get("sc-ncc")) + num(kpi.get("sc-late")), f"{k} {sname}: {kpi.get('sc-ncc')},{kpi.get('sc-late')},{kpi.get('sc-gt15')},{kpi.get('sc-combined')}")
                    elif page == "productivity":
                        exp_st = [s for s in S if any(x["year"] == y and x["week"] == w and (x.get("orders") or x.get("routes")) for x in D.PROD.get(s, []))]
                        check("prod plotted weeks", num(kpi.get("prod-plotted")) == (1 if exp_st else 0), f"{k} {sname}: {kpi.get('prod-plotted')} vs {1 if exp_st else 0}")
                        check("prod cards only with observations", sorted(x["depot"] for x in rows.get("prod", [])) == sorted(exp_st), f"{k} {sname}: {[x['depot'] for x in rows.get('prod', [])]} vs {exp_st}")
                    elif page == "flow":
                        fw = D.FLOW.get(k); eo = sum(fw["o"].get(s, 0) for s in S) if fw else 0; en = sum(x[4] for x in fw["r"] if x[2] in S) if fw else 0
                        check("flow orders", num(kpi.get("flow-orders")) == eo, f"{k} {sname}: {kpi.get('flow-orders')} vs {eo}")
                        check("flow total defects", num(kpi.get("flow-total")) == en, f"{k} {sname}: {kpi.get('flow-total')} vs {en}")
                        if eo == 0: check("flow n/a on zero denominator", kpi.get("flow-ok") in ("n/a", "n/d") and kpi.get("flow-rate") in ("n/a", "n/d"), f"{k} {sname}: {kpi.get('flow-ok')}")
                        if not fw: check("flow coverage message", "flow-empty" in kpi, f"{k} {sname}")
                    elif page == "geo":
                        fw = D.FLOW.get(k); en = sum(x[4] for x in fw["r"] if x[2] in S) if fw else 0
                        check("geo total", num(kpi.get("geo-total")) == en, f"{k} {sname}: {kpi.get('geo-total')} vs {en}")
                        if en: check("geo total = attribution total = driver total", num(kpi.get("geo-attr-total")) == en and num(kpi.get("geo-driver-total")) == en, f"{k} {sname}: {kpi.get('geo-attr-total')} / {kpi.get('geo-driver-total')}")
                        else: check("geo empty message", "geo-empty" in kpi, f"{k} {sname}")
            if n % 600 < 72: print(f"… {n} combinations, {len(fails)} failures, {time.time()-t0:.0f}s", flush=True)
        print(f"sweep: {n} page×period×scope combinations in {time.time()-t0:.0f}s")

        # ── escenarios adicionales ──
        # All years, W8'25 solo
        await setf(view="goals", year="ALL", **{"from": "2025-W8", "to": "2025-W8"}, stations=ALL); r = await read()
        check("ALL years W8'25 scorecard shows 2025 W8", r["kpi"].get("sc-late") == "2.20%" and r["kpi"].get("sc-dnr") == "0.90%", str(r["kpi"].get("sc-late")))
        await setf(view="goals", year="ALL", **{"from": "2026-W8", "to": "2026-W8"}, stations=ALL); r = await read()
        check("ALL years W8'26 (driver-only week) → scorecard empty with coverage", "sc-empty" in r["kpi"], str(r["kpi"].get("sc-empty")))
        # All years full range on every page + count
        await setf(view="goals", year="ALL", **{"from": periods[0]["key"], "to": periods[-1]["key"]}, stations=ALL); r = await read()
        m = re.search(r"(\d+)\s*periods", r["kpi"].get("scope-summary", "")); check("ALL years counts year-week periods", m and int(m.group(1)) == len(periods), r["kpi"].get("scope-summary"))
        for page in PAGES:
            await setf(view=page); r = await read(); check("ALL years full range loads", r["undef"] == 0, page)
        # controles de pedidos: W50 red 6,090 · W51 red 5,044 · W51 UIT4+UIT1 3,992
        await setf(view="goals", year=2026, **{"from": "2026-W50", "to": "2026-W50"}, stations=ALL); r = await read(); check("control W50 network orders 6,090", r["kpi"].get("sc-orders") == "6,090", r["kpi"].get("sc-orders"))
        await setf(view="goals", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=ALL); r = await read(); check("control W51 network orders 5,044", r["kpi"].get("sc-orders") == "5,044", r["kpi"].get("sc-orders"))
        await setf(view="goals", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=["UIT4", "UIT1"]); r = await read(); check("control W51 UIT4+UIT1 orders 3,992", r["kpi"].get("sc-orders") == "3,992", r["kpi"].get("sc-orders"))
        # tasas ponderadas: dos estaciones, cada semana con pedidos
        for pair in (["UIT4", "UIT1"], ["UBA1", "UIL7"], ["UIT4", "UIL7"]):
            for P in [p for p in periods if p["year"] == 2026 and p["prod"]]:
                await setf(view="goals", year=2026, **{"from": P["key"], "to": P["key"]}, stations=pair); r = await read()
                e = D.scope_values(P["year"], P["week"], pair, False)
                for f in ("late", "ftfdf", "ftpdf", "ftdc", "dnr"):
                    got = r["kpi"].get(f"sc-{f}"); ev = e[f]
                    check("two-station weighted rate", (ev is None and got == "—") or (ev is not None and got and abs(num(got) - ev) < 0.006), f"{pair} {P['key']} {f}: {got} vs {ev}")
        # semana parcial W51: etiqueta
        await setf(view="goals", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=ALL); txt = await pg.inner_text("body"); check("partial W51 flagged", "partial" in txt.lower(), "")
        # idiomas
        for l, needle in (("it", "Performance di Consegna"), ("es", "Rendimiento de Entrega"), ("en", "Delivery Performance")):
            await setf(view="ncc", lang=l); txt = await pg.inner_text("body"); r = await read()
            check(f"lang {l} title + document.lang", needle in txt and (await pg.evaluate("document.documentElement.lang")) == l and r["undef"] == 0, needle)
            for page in PAGES:
                await setf(view=page); r = await read(); check(f"lang {l} no undefined", r["undef"] == 0, page)
        await setf(lang="en")
        # mapa: conmutar estaciones repetidamente no acumula marcadores
        await setf(view="geo", year=2026, **{"from": "2026-W27", "to": "2026-W51"}, stations=ALL); await pg.wait_for_timeout(2500)
        seq = []
        for sk in ("UIL7", "UIT4", "UIT1", "UBA1", "UIL7", "UIT4", "UIT1", "UBA1"):
            await pg.evaluate("(s)=>document.querySelector(`button[data-geo-site=${s}]`).click()", sk); await pg.wait_for_timeout(300)
            seq.append(await pg.evaluate("document.querySelectorAll('.leaflet-interactive').length"))
        check("map markers stable across 8 toggles", len(set(seq)) == 1 and seq[0] == 4, str(seq))
        # geo: quitar «late» cambia el total
        t1 = num((await read())["kpi"].get("geo-total")); await pg.evaluate("document.querySelector('button[data-geo-toggle=late]').click()"); await pg.wait_for_timeout(200); t2 = num((await read())["kpi"].get("geo-total"))
        check("geo headline reacts to type filter", t2 < t1, f"{t1} -> {t2}")
        await pg.evaluate("document.querySelector('button[data-geo-toggle=late]').click()")
        # Depot: resaltado local se limpia al cambiar la selección global
        await setf(view="depots", year=2026, **{"from": "2026-W27", "to": "2026-W51"}, stations=ALL); await click_text("UIT1"); await setf(stations=["UIT4"]);
        pressed = await pg.evaluate("[...document.querySelectorAll('button[aria-pressed=true]')].map(b=>b.textContent.trim())"); check("depot highlight cleared", "UIT1" not in pressed, str(pressed))
        # móvil
        await pg.set_viewport_size({"width": 390, "height": 844}); await pg.wait_for_timeout(300)
        for page in PAGES:
            await setf(view=page); await pg.wait_for_timeout(150)
            sw = await pg.evaluate("document.documentElement.scrollWidth"); check("mobile: no horizontal page overflow", sw <= 392, f"{page}: {sw}")
        await pg.set_viewport_size({"width": 1400, "height": 1000})
        check("no page errors", not errs, str(errs[:3]))
        await b.close()
    print("checks:", sum(checks.values()), "| failures:", len(fails))
    print(json.dumps(dict(checks), indent=1))
    if fails: print("FAILURES (first 40):"); [print("  ", f) for f in fails[:40]]
    if known: print("known remainders:", Counter(known).most_common(10))
    json.dump({"checks": dict(checks), "fails": fails, "known": known}, open("/home/claude/fix/regress_result.json", "w"), indent=1)
asyncio.run(main())
