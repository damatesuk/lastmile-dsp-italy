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
PAGES = ["goals", "pip", "overview", "depots", "upstream", "cycles", "ncc", "late", "scorecard", "productivity", "windows", "flow", "geo"]
ONLY_SCENARIOS = "--scenarios" in sys.argv
READ_JS = """() => { const out = {kpi:{}, rows:{}, rec:[]};
  document.querySelectorAll('[data-kpi]').forEach(e => { out.kpi[e.dataset.kpi] = e.textContent.trim(); if (e.dataset.n !== undefined) out.nd = Object.assign(out.nd || {}, {[e.dataset.kpi]: [e.dataset.n, e.dataset.den]}); });
  document.querySelectorAll('[data-row]').forEach(e => { (out.rows[e.dataset.row] = out.rows[e.dataset.row] || []).push({...e.dataset}); });
  document.querySelectorAll('[data-rec-head]').forEach(e => out.rec.push({...e.dataset}));
  out.undef = (document.body.innerText.match(/undefined|NaN/g) || []).length;
  const sw = document.querySelector('#sc-week'); out.scw = sw ? [...sw.options].map(o => o.text) : null;
  const wt = document.querySelector('#wk-to'); out.wkopts = wt ? [...wt.options].map(o => o.value) : null;
  out.text = document.body.innerText; return out; }"""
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
        for P in ([] if ONLY_SCENARIOS else periods):
            k, y, w = P["key"], P["year"], P["week"]
            for sname, S in scopes:
                allsel = len(S) == 5
                for page in PAGES:
                    await setf(view=page, year=y, **{"from": k, "to": k}, stations=S); n += 1
                    r = await read(); kpi, rows = r["kpi"], r["rows"]
                    check("no undefined/NaN", r["undef"] == 0, f"{page} {k} {sname}: {r['undef']}")
                    m = re.search(r"(\d+)\s*(period|periodo|periodi|periods|periodos)\b", kpi.get("scope-summary", "")); check("scope: 1 period", m and m.group(1) == "1", f"{page} {k} {sname}: {kpi.get('scope-summary')}")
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
                            nd = (r.get("nd") or {}).get("sc-late"); en, ed = exp["n"].get("late"), exp["den"].get("late")
                            check("sc late count/population", (en is None and (not nd or nd[0] == "")) or (nd and nd[0] == str(en) and nd[1] == str(ed)), f"{k} {sname}: ui {nd} vs {en}/{ed}")
                            check("sc latePk routes-based", exp["latePk"] is None or abs(num(kpi.get("sc-latePk")) - exp["latePk"]) < 0.006, f"{k} {sname}: {kpi.get('sc-latePk')} vs {exp['latePk']}")
                            check("sc latePkFW unavailable iff >1 station-week", (kpi.get("sc-latePkFW") in ("unavailable", "non disponibile", "no disponible")) == bool(exp["unavailable"].get("latePkFW")), f"{k} {sname}: {kpi.get('sc-latePkFW')}")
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
                    elif page == "windows":
                        wm = D.win_model([k], S)
                        if not wm["days"] or not (wm["tot"]["late"] or wm["rfcDays"] or wm["measured"]): check("win empty state", "win-empty" in kpi, f"{k} {sname}")
                        else:
                            check("win late total", (num(kpi.get("win-late")) == wm["tot"]["late"]) if wm["measured"] else kpi.get("win-late") == "…", f"{k} {sname}: {kpi.get('win-late')} vs {wm['tot']['late']}")
                            check("win gt15 total", (num(kpi.get("win-gt15")) == wm["tot"]["gt15"]) if wm["measured"] else kpi.get("win-gt15") == "…", f"{k} {sname}: {kpi.get('win-gt15')} vs {wm['tot']['gt15']}")
                            check("win exec total", (num(kpi.get("win-exec")) == wm["tot"]["exec"]) if wm["rfcDays"] else kpi.get("win-exec") == "—", f"{k} {sname}: {kpi.get('win-exec')} vs {wm['tot']['exec']}")
                            nd = (r.get("nd") or {}).get("win-rate"); er = wm["ovl"]
                            check("win rate on covered cells", (not wm["rfcDays"] and kpi.get("win-rate") == "—") or (er["exec"] == 0 and kpi.get("win-rate") in ("n/a", "n/d")) or (nd and nd[0] == str(er["gt15"]) and nd[1] == str(er["exec"]) and abs(num(kpi.get("win-rate")) - er["rate"]) < 0.006), f"{k} {sname}: {kpi.get('win-rate')} {nd} vs {er}")
                            days = rows.get("winday", []); check("win heat rows = days in coverage", len(days) == len(wm["days"]), f"{k} {sname}: {len(days)} vs {len(wm['days'])}")
                            check("win heat total = Σ measured rows = model", num(kpi.get("win-heat-total").split(":")[1].split("·")[0]) == wm["heatTotal"] == sum(int(x["g"]) for x in days if x["g"] != ""), f"{k} {sname}: {kpi.get('win-heat-total')} vs {wm['heatTotal']}")
                            check("win pending days flagged", sum(1 for x in days if x["state"] == "pending") == len(wm["pending"]) and (("win-pending" in kpi) == bool(wm["pending"])), f"{k} {sname}: {len(wm['pending'])}")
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
        m = re.search(r"(\d+)\s*periods?", r["kpi"].get("scope-summary", "")); check("ALL years counts year-week periods", m and int(m.group(1)) == len(periods), r["kpi"].get("scope-summary"))
        for page in PAGES:
            await setf(view=page); r = await read(); check("ALL years full range loads", r["undef"] == 0, page)
        # controles de pedidos: W50 red 6,090 · W51 red 5,044 · W51 UIT4+UIT1 3,992
        # controles de pedidos (21/12/2026: W50 red 6,090 · W51 red 5,044 parcial · W51 UIT4+UIT1 3,992) — esperados desde el oráculo para cualquier snapshot
        for keys, S, allsel in ((["2026-W50"], ALL, True), (["2026-W51"], ALL, True), (["2026-W51"], ["UIT4", "UIT1"], False)):
            await setf(view="goals", year=2026, **{"from": keys[0], "to": keys[-1]}, stations=S, scMode="range"); r = await read(); e = D.scope_range(keys, S, allsel)
            check("control orders = Σ PRODUCTIVITY", num(r["kpi"].get("sc-orders")) == e["orders"], f"{keys} {S}: {r['kpi'].get('sc-orders')} vs {e['orders']}")
        # tasas ponderadas: dos estaciones, cada semana con pedidos
        for pair in (["UIT4", "UIT1"], ["UBA1", "UIL7"], ["UIT4", "UIL7"]):
            for P in [p for p in periods if p["year"] == 2026 and p["prod"]]:
                await setf(view="goals", year=2026, **{"from": P["key"], "to": P["key"]}, stations=pair); r = await read()
                e = D.scope_values(P["year"], P["week"], pair, False)
                for f in ("late", "ftfdf", "ftpdf", "ftdc", "dnr"):
                    got = r["kpi"].get(f"sc-{f}"); ev = e[f]
                    check("two-station weighted rate", (ev is None and got == "—") or (ev is not None and got and abs(num(got) - ev) < 0.006), f"{pair} {P['key']} {f}: {got} vs {ev}")
        # ── Scorecard: modo rango, denominadores, semana fija, sólo rutas, estación cerrada, límites de año, ventanas ──
        async def sc_expect(keys, S, allsel, label):
            r = await read(); kpi = r["kpi"]; e = D.scope_range(keys, S, allsel)
            for f in ("late", "ftfdf", "ftpdf", "ftdc", "dnr", "rfc", "latePk"):
                got = kpi.get(f"sc-{f}"); ev = e[f]
                check("range: value = Σcounts/Σpopulation", (ev is None and got in ("—", None)) or (ev is not None and got not in (None, "—") and abs(num(got) - ev) < 0.006), f"{label} {f}: {got} vs {ev}")
                nd = (r.get("nd") or {}).get(f"sc-{f}")
                if e["n"].get(f) is not None: check("range: numerator/denominator exposed", nd and nd[0] == str(e["n"][f]) and nd[1] == str(e["den"][f]), f"{label} {f}: {nd} vs {e['n'].get(f)}/{e['den'].get(f)}")
            check("range: orders", (e["orders"] is None and kpi.get("sc-orders") == "—") or num(kpi.get("sc-orders")) == e["orders"], f"{label}: {kpi.get('sc-orders')} vs {e['orders']}")
            check("range: latePkFW unavailable iff aggregate", (kpi.get("sc-latePkFW") == "unavailable") == bool(e["unavailable"].get("latePkFW")), f"{label}: {kpi.get('sc-latePkFW')} / {e['unavailable']}")
            check("range: no undefined", r["undef"] == 0, label)
            return r
        async def sc_set(keys, S, year=2026, mode="range"):
            await setf(view="goals", year=year, **{"from": keys[0], "to": keys[-1]}, stations=S, scMode=mode, focus=None)
        # caso 1: UIT4 W46–W50 en modo rango
        await sc_set(["2026-W46", "2026-W50"], ["UIT4"]); r = await sc_expect([f"2026-W{n}" for n in range(46, 51)], ["UIT4"], False, "UIT4 W46-W50")
        check("case1: 17,331 orders / 625 Late+15 / 3.61%", r["kpi"].get("sc-orders") == "17,331" and r["kpi"].get("sc-late") == "3.61%" and (r.get("nd") or {}).get("sc-late") == ["625", "17331"], f"{r['kpi'].get('sc-orders')} {r['kpi'].get('sc-late')} {(r.get('nd') or {}).get('sc-late')}")
        check("case1: title shows the range and week count", "W46–W50" in r["kpi"].get("sc-title", "") and "5 weeks" in r["kpi"].get("sc-title", ""), r["kpi"].get("sc-title"))
        check("case1: header count matches scorecard weeks", "5 periods" in r["kpi"].get("header-range", ""), r["kpi"].get("header-range"))
        check("case1: stations line lists selection + contributors", "1 of 5" in r["kpi"].get("sc-stations", "") and "UIT4 17,331" in r["kpi"].get("sc-stations", ""), r["kpi"].get("sc-stations"))
        check("case1: comparison period labelled", "vs W41–W45" in r["kpi"].get("sc-delta-late", ""), r["kpi"].get("sc-delta-late"))
        check("case1: RCA total over the range", r["kpi"].get("sc-rca-total", "").endswith(": 99") and "W46–W50" in r["kpi"].get("sc-rca-total", ""), r["kpi"].get("sc-rca-total"))
        # estrechar y ampliar
        await setf(**{"from": "2026-W48", "to": "2026-W50"}); await sc_expect(["2026-W48", "2026-W49", "2026-W50"], ["UIT4"], False, "narrow W48-W50")
        await setf(**{"from": "2026-W40", "to": "2026-W51"}); r = await sc_expect([f"2026-W{n}" for n in range(40, 52)], ["UIT4"], False, "widen W40-W51")
        is_partial = lambda k: (D.sunday(int(k[:4]), int(k.split("W")[1])) + __import__("datetime").timedelta(days=6)).isoformat() > D.DATA_THROUGH
        check("widen: partial week flagged iff the range's last week is incomplete", ("partial" in r["text"].lower()) == is_partial("2026-W51"), f"partial(W51)={is_partial('2026-W51')}")
        # cambios de objetivo dentro del rango
        await setf(**{"from": "2026-W44", "to": "2026-W50"}); r = await read()
        check("goal changes listed across the range", "October 2026 (WK44)" in r["kpi"].get("sc-goal-seq", "") and "November 2026 (W45–W50)" in r["kpi"].get("sc-goal-seq", ""), r["kpi"].get("sc-goal-seq"))
        # modo semana única: por defecto la última completa; WK50 = 254/2,831
        await setf(scMode="single"); r = await read(); check("single: default = latest complete week", r["kpi"].get("sc-title", "").endswith("WK50") and r["kpi"].get("sc-orders") == "2,831" and r["kpi"].get("sc-late") == "8.97%", f"{r['kpi'].get('sc-title')} {r['kpi'].get('sc-orders')}")
        # caso 2: dos estaciones W50 — recogidas tardías con rutas, Late+15 con pedidos; red
        await sc_set(["2026-W50", "2026-W50"], ["UIT4", "UIT1"]); r = await sc_expect(["2026-W50"], ["UIT4", "UIT1"], False, "UIT4+UIT1 W50")
        check("case2: late pickup 410/999 = 41.04%", r["kpi"].get("sc-latePk") == "41.04%" and (r.get("nd") or {}).get("sc-latePk") == ["410", "999"], f"{r['kpi'].get('sc-latePk')} {(r.get('nd') or {}).get('sc-latePk')}")
        check("case2: Late +15 260/4,845 = 5.37%", r["kpi"].get("sc-late") == "5.37%" and (r.get("nd") or {}).get("sc-late") == ["260", "4845"], f"{r['kpi'].get('sc-late')}")
        check("case2: first-window unavailable with reason", r["kpi"].get("sc-latePkFW") == "unavailable" and "first-window" in r["kpi"].get("sc-method-latePkFW", ""), r["kpi"].get("sc-method-latePkFW"))
        for pair in (["UIT4", "UIT1"], ["UBA1", "UIL7"], ["UIT4", "UIL7"]):
            for P in [p for p in periods if p["year"] == 2026 and p["prod"]]:
                await setf(**{"from": P["key"], "to": P["key"]}, stations=pair); await sc_expect([P["key"]], pair, False, f"pair {pair} {P['key']}")
        await setf(stations=ALL, **{"from": "2026-W50", "to": "2026-W50"}); r = await sc_expect(["2026-W50"], ALL, True, "network W50")
        check("network: contributors + no-data station named", "no data in this period: UIT7" in r["kpi"].get("sc-stations", "") and "UIT4 2,831" in r["kpi"].get("sc-stations", ""), r["kpi"].get("sc-stations"))
        await setf(**{"from": "2026-W27", "to": "2026-W51"}); await sc_expect([f"2026-W{n}" for n in range(27, 52)], ALL, True, "network W27-W51")
        await setf(stations=["UBA1"], **{"from": "2026-W46", "to": "2026-W50"}); await sc_expect([f"2026-W{n}" for n in range(46, 51)], ["UBA1"], False, "UBA1 W46-W50")
        # semana única fija al cambiar de estación y de pestaña; estación cerrada
        await sc_set(["2026-W1", "2026-W51"], ["UIT4"], mode="single"); await setf(focus="2026-W50"); r = await read(); check("single: explicit WK50 kept", r["kpi"].get("sc-title", "").endswith("WK50"), r["kpi"].get("sc-title"))
        await setf(stations=["UIT7"]); r = await read()
        check("single: UIT7 keeps WK50 + no-data notice + last available offered", r["kpi"].get("sc-title", "").endswith("WK50") and "No UIT7 data for WK50" in r["kpi"].get("sc-nodata-week", "") and r["kpi"].get("sc-last-available") == "Show WK5", f"{r['kpi'].get('sc-title')} | {r['kpi'].get('sc-nodata-week')}")
        check("single: dropdown marks weeks without data", r["scw"] and r["scw"][0].endswith("(no data)") and r["scw"][-1] == "WK1", str((r.get("scw") or [])[:2]))
        await pg.click('[data-kpi="sc-last-available"]'); await pg.wait_for_timeout(150); r = await read(); check("single: last available → WK5 with UIT7 values", r["kpi"].get("sc-title", "").endswith("WK5") and r["kpi"].get("sc-late") == "4.46%", f"{r['kpi'].get('sc-title')} {r['kpi'].get('sc-late')}")
        await setf(focus="2026-W50", stations=["UIT4"]); await setf(view="windows"); await setf(view="overview"); await setf(view="goals"); r = await read()
        check("single: WK50 survives tab switches", r["kpi"].get("sc-title", "").endswith("WK50") and r["kpi"].get("sc-late") == "8.97%", r["kpi"].get("sc-title"))
        st = await pg.evaluate("window.__dsp.state()"); check("mode persists across tabs", st["scMode"] == "single" and st["focus"] == "2026-W50", str(st))
        await setf(**{"from": "2026-W27", "to": "2026-W51"}, stations=["UIT7"], scMode="range"); r = await read(); check("closed station: range mode empty with coverage", "sc-empty" in r["kpi"], str(r["kpi"].get("sc-empty")))
        # caso 3: W52 (sólo rutas) en el selector de ambos años
        # (21/12/2026: W52 era sólo rutas — 170 ejecutadas el 20/12, retrasos pendientes; desde el 22/12 W52 tiene también KPIs) — comprobado contra el oráculo
        per = await pg.evaluate("window.__dsp.periods()"); last = per[-1]; lastP = D.periods[-1]
        check("case3: catalogue includes the last route week (RFC Deep Dive) on the Sunday–Saturday calendar", last["key"] == lastP["key"] and sorted(last["routes"]) == sorted(lastP["routes"]) and last["key"] >= max(D.WIN_COVERAGE["rfc"][1][:4] + "-W0", D.pk(*D.week_of_day(D.WIN_COVERAGE["rfc"][1]))), str(last))
        for yr in (2026, "ALL"):
            await setf(year=yr); r = await read(); check(f"case3: last route week selectable ({yr})", r["wkopts"][-1] == lastP["key"], str(r["wkopts"][-2:]))
        route_only = [p for p in D.periods if p["routes"] and not p["kpi"] and not p["net"]]
        await setf(view="goals", year=2026, **{"from": lastP["key"], "to": lastP["key"]}, stations=ALL, scMode="range"); r = await read()
        if route_only:
            ro = route_only[-1]; await setf(**{"from": ro["key"], "to": ro["key"]}); r = await read(); ex, dd = D.routes_in([ro["key"]], ALL)
            check("case3: route-only week → scorecard message with executed routes", f"{ex:,} executed routes" in r["kpi"].get("sc-empty", ""), f"{ro['key']}: {r['kpi'].get('sc-empty')}")
        else: check("case3: scorecard on the last week shows data (no route-only week in this snapshot)", "sc-empty" not in r["kpi"], str(r["kpi"].get("sc-title")))
        check("case3: header singular period", "1 period" in r["kpi"].get("header-range", "") and "periods" not in r["kpi"].get("header-range", ""), r["kpi"].get("header-range"))
        await setf(view="windows", **{"from": lastP["key"], "to": lastP["key"]}); r = await read(); wm = D.win_model([lastP["key"]], ALL); rows_ = r["rows"].get("winday", [])
        check("case3: last week routes = model; days after the order feed pending (not zero)", num(r["kpi"].get("win-exec")) == wm["tot"]["exec"] and (r["kpi"].get("win-late") == "…" if not wm["measured"] else num(r["kpi"].get("win-late")) == wm["tot"]["late"]) and sum(1 for x in rows_ if x["state"] == "pending") == len(wm["pending"]) and (("win-pending" in r["kpi"]) == bool(wm["pending"])), f"{r['kpi'].get('win-exec')} vs {wm['tot']['exec']}; pending {len(wm['pending'])}")
        await setf(**{"from": "2026-W50", "to": "2026-W52"}); r = await read(); wm = D.win_model(["2026-W50", "2026-W51", "2026-W52"], ALL)
        check("partial + route-only weeks together: totals = model", num(r["kpi"].get("win-gt15")) == wm["tot"]["gt15"] and num(r["kpi"].get("win-exec")) == wm["tot"]["exec"] and len(r["rows"].get("winday", [])) == len(wm["days"]) and sum(1 for x in r["rows"]["winday"] if x["state"] == "pending") == len(wm["pending"]), f"{r['kpi'].get('win-gt15')} vs {wm['tot']['gt15']}; days {len(r['rows'].get('winday', []))} vs {len(wm['days'])}")
        # caso 4: tasas sobre la misma cobertura
        # (21/12/2026: UIT4 W51 = 184/499 = 0.37 sobre 6 días cubiertos, 19/12 pendiente con 79 rutas; desde el 22/12 los 7 días están medidos) — contra el oráculo
        await setf(view="windows", year=2026, **{"from": "2026-W51", "to": "2026-W51"}, stations=["UIT4"]); r = await read(); wm = D.win_model(["2026-W51"], ["UIT4"])
        nd = (r.get("nd") or {}).get("win-rate")
        check("case4: UIT4 W51 rate on covered cells; feed totals kept", nd == [str(wm["ovl"]["gt15"]), str(wm["ovl"]["exec"])] and abs(num(r["kpi"].get("win-rate")) - wm["ovl"]["rate"]) < 0.006 and num(r["kpi"].get("win-gt15")) == wm["tot"]["gt15"] and num(r["kpi"].get("win-exec")) == wm["tot"]["exec"], f"{r['kpi'].get('win-rate')} {nd} vs {wm['ovl']} / {wm['tot']['gt15']}/{wm['tot']['exec']}")
        exp_rows = {x["iso"]: x for x in wm["heat"]}
        check("case4: days after the order feed are pending with their routes", all((x["state"] == exp_rows[x["day"]]["state"]) and (x["exec"] == ("" if exp_rows[x["day"]]["exec"] is None else str(exp_rows[x["day"]]["exec"]))) and ((x["g"] == "") == (exp_rows[x["day"]]["state"] == "pending")) for x in r["rows"].get("winday", [])), str(r["rows"].get("winday", [])[:2]))
        fm = lambda iso: f"{iso[8:10]}/{iso[5:7]}"
        check("case4: coverage line shows both feeds with dates", f"{fm(wm['rfcDays'][0])} → {fm(wm['rfcDays'][-1])} ({len(wm['rfcDays'])} days)" in r["kpi"].get("win-coverage", "") and f"{fm(wm['measured'][0])} → {fm(wm['measured'][-1])} ({len(wm['measured'])} days)" in r["kpi"].get("win-coverage", "") and ((f"{len(wm['pending'])} pending" in r["kpi"].get("win-coverage", "")) == bool(wm["pending"])), r["kpi"].get("win-coverage"))
        hrs = {x["hour"]: x for x in r["rows"].get("win", [])}
        check("case4: per-window rates on covered cells", all(hrs[str(c["h"])]["covG"] == str(c["covGt15"]) and hrs[str(c["h"])]["covExec"] == str(c["covExec"]) and hrs[str(c["h"])]["covDays"] == str(c["covDays"]) for c in wm["hours"]), str([(h, x["covG"], x["covExec"]) for h, x in hrs.items()][:3]))
        w51 = D.win_model(["2026-W51"], ["UIT4"])
        await setf(**{"from": "2026-W46", "to": "2026-W51"}); r = await read(); wm = D.win_model([f"2026-W{n}" for n in range(46, 52)], ["UIT4"])
        check("case4: widening to W46–W51 keeps the covered-cell rate (lates without routes do not inflate it)", abs(num(r["kpi"].get("win-rate")) - wm["ovl"]["rate"]) < 0.006 and wm["ovl"]["rate"] == w51["ovl"]["rate"] and num(r["kpi"].get("win-gt15")) == wm["tot"]["gt15"] and num(r["kpi"].get("win-exec")) == wm["tot"]["exec"] and wm["tot"]["gt15"] > wm["ovl"]["gt15"], f"{r['kpi'].get('win-rate')} {r['kpi'].get('win-gt15')}/{r['kpi'].get('win-exec')} vs {wm['ovl']}")
        # caso 5: todos los días alcanzables
        await setf(**{"from": "2026-W46", "to": "2026-W50"}); r = await read(); days = r["rows"].get("winday", [])
        check("case5: 35 day rows, Σ = 625 = headline = full-period total", len(days) == 35 and sum(int(x["g"]) for x in days) == 625 and r["kpi"].get("win-gt15") == "625" and "625 · 35 days" in r["kpi"].get("win-heat-total", "") and days[-1]["day"] == "2026-11-08", f"{len(days)} {r['kpi'].get('win-heat-total')}")
        check("case5: driver table labelled with source dates + active filter", "DA Level View" in r["kpi"].get("win-drivers-shown", "") and "06/12 → 12/12" in r["kpi"].get("win-drivers-shown", "") and "≥ 3 Late +15" in r["kpi"].get("win-drivers-shown", ""), r["kpi"].get("win-drivers-shown"))
        await click_text("1+"); r = await read(); check("case5: filter label follows the control", "≥ 1 Late +15" in r["kpi"].get("win-drivers-shown", ""), r["kpi"].get("win-drivers-shown")); await click_text("3+")
        # paginación > 49 días (UIT4 W27–W51 = 77 días): total independiente de la página
        await setf(**{"from": "2026-W27", "to": "2026-W51"}); r = await read(); wm = D.win_model([f"2026-W{n}" for n in range(27, 52)], ["UIT4"])
        d1 = r["rows"].get("winday", []); check("pagination: page 1 = 49 of 77 days, total = model", len(d1) == 49 and "Days 1–49 of 77" in r["kpi"].get("win-heat-page", "") and num(r["kpi"].get("win-heat-total").split(":")[1].split("·")[0]) == wm["heatTotal"], f"{len(d1)} {r['kpi'].get('win-heat-page')}")
        await pg.click('[data-kpi="win-heat-older"]'); await pg.wait_for_timeout(150); r2 = await read(); d2 = r2["rows"].get("winday", [])
        check("pagination: page 2 reaches the remaining days; pages Σ = total", len(d2) == 28 and "Days 50–77 of 77" in r2["kpi"].get("win-heat-page", "") and sum(int(x["g"]) for x in d1 + d2 if x["g"] != "") == wm["heatTotal"] and r2["kpi"].get("win-heat-total") == r["kpi"].get("win-heat-total"), f"{len(d2)} {r2['kpi'].get('win-heat-page')}")
        # dos estaciones y una estación sin RFC en ventanas
        for S, keys in ((["UIT4", "UIT1"], ["2026-W51"]), (["UIL7"], ["2026-W51"]), (ALL, ["2026-W49", "2026-W50", "2026-W51"])):
            await setf(**{"from": keys[0], "to": keys[-1]}, stations=S); r = await read(); wm = D.win_model([k for k in [f"2026-W{n}" for n in range(49, 52)] if k in keys] if len(keys) > 1 else keys, S)
            nd = (r.get("nd") or {}).get("win-rate")
            check("windows: multi-scope totals and rate = model", num(r["kpi"].get("win-gt15")) == wm["tot"]["gt15"] and num(r["kpi"].get("win-exec")) == wm["tot"]["exec"] and nd == [str(wm["ovl"]["gt15"]), str(wm["ovl"]["exec"])], f"{S} {keys}: {r['kpi'].get('win-gt15')}/{r['kpi'].get('win-exec')} {nd} vs {wm['tot']} {wm['ovl']}")
        # límites de año: Todos los años, W47'25–W8'26, red y UIT4
        for S, allsel in ((ALL, True), (["UIT4"], False)):
            await setf(view="goals", year="ALL", **{"from": "2025-W47", "to": "2026-W8"}, stations=S, scMode="range"); keys = [p["key"] for p in periods if 202547 <= p["sk"] <= 202608]
            r = await sc_expect(keys, S, allsel, f"year boundary {S}")
            check("year boundary: title spans both years", "'25" in r["kpi"].get("sc-title", "") and "'26" in r["kpi"].get("sc-title", ""), r["kpi"].get("sc-title"))
        # cabeceras y controles tras cambiar de página
        await setf(view="goals", year=2026, **{"from": "2026-W46", "to": "2026-W50"}, stations=["UIT4", "UIT1"], scMode="range"); h0 = (await read())["kpi"]
        for page in ("windows", "overview", "pip", "goals"):
            await setf(view=page); h = (await read())["kpi"]
            check("page switch keeps global header/controls", h.get("header-range") == h0.get("header-range") and h.get("scope-summary") == h0.get("scope-summary") and h.get("header-stations") == h0.get("header-stations") and h.get("wk-from") == h0.get("wk-from") and h.get("wk-to") == h0.get("wk-to"), f"{page}: {h.get('header-range')} / {h.get('scope-summary')}")
        check("controls: multi-select label + selected stations shown", "UIT4 + UIT1" in h0.get("scope-summary", "") and "UIT4 + UIT1" in h0.get("header-stations", "") and "multi-select" in (await pg.inner_text("body")).lower(), h0.get("scope-summary"))
        # semana parcial W51: etiqueta
        lastK = [p for p in D.periods if p["net"] or p["kpi"]][-1]["key"]
        await setf(view="goals", year=2026, **{"from": lastK, "to": lastK}, stations=ALL, scMode="range"); txt = await pg.inner_text("body"); check("latest KPI week flagged partial iff incomplete", ("partial" in txt.lower()) == is_partial(lastK), f"{lastK} partial={is_partial(lastK)}")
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
    json.dump({"checks": dict(checks), "fails": fails, "known": known}, open(sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith("--") else "regress_result.json", "w"), indent=1)
asyncio.run(main())
