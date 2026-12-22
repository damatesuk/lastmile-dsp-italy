# -*- coding: utf-8 -*-
"""E2E de la página DSP Console con Supabase Auth simulada: el bundle (build con VITE_SUPABASE_*) habla con un PostgREST local
que aplica el esquema dsp real con RLS; la sesión se inyecta en localStorage con un JWT firmado con el secreto local.
Comprueba: puerta de acceso, perfil ausente, roles (viewer/ops/finance), selector de programa, scorecard W50, diario, facturas, horas, idiomas."""
import asyncio, json, sys, time
from playwright.async_api import async_playwright

URL = "http://127.0.0.1:4174/"
SB = "https://example.supabase.co"
PGRST = "http://127.0.0.1:3001"
REF = "example"
OUT = {"checks": [], "shots": []}


def check(name, ok, detail=""):
    OUT["checks"].append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS " if ok else "FAIL ") + name + (f" — {detail}" if detail and not ok else ""))


async def route_supabase(route, request):
    url = request.url
    if url.startswith(SB + "/rest/v1/"):
        target = PGRST + url[len(SB + "/rest/v1"):]
        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}
        body = request.post_data_buffer if request.method in ("POST", "PATCH", "PUT") else None
        try:
            resp = await route.fetch(url=target, headers=headers, method=request.method, post_data=body)
            await route.fulfill(response=resp)
        except Exception as e:  # noqa: BLE001
            await route.fulfill(status=502, body=str(e))
    elif url.startswith(SB + "/auth/v1/logout"):
        await route.fulfill(status=204, body="")
    elif url.startswith(SB + "/auth/v1/"):
        await route.fulfill(status=200, content_type="application/json", body="{}")
    else:
        await route.continue_()


async def session_for(pg, name):
    tok = open(f"/tmp/pgrst/user_{name}.jwt").read().strip()
    uid = {"viewer": "10000000-0000-0000-0000-000000000001", "finance": "10000000-0000-0000-0000-000000000002", "ops": "10000000-0000-0000-0000-000000000003", "nobody": "10000000-0000-0000-0000-000000000004"}[name]
    sess = {"access_token": tok, "token_type": "bearer", "expires_in": 86400 * 30, "expires_at": int(time.time()) + 86400 * 30, "refresh_token": "r", "user": {"id": uid, "aud": "authenticated", "role": "authenticated", "email": f"{name}@x", "app_metadata": {}, "user_metadata": {}, "created_at": "2026-12-22T00:00:00Z"}}
    await pg.evaluate(f'localStorage.setItem("sb-{REF}-auth-token", {json.dumps(json.dumps(sess))}); localStorage.setItem("dsp_debug", "1")')


async def main():
    async with async_playwright() as p:
        br = await p.chromium.launch()
        ctx = await br.new_context(viewport={"width": 1400, "height": 900}, locale="en-GB")
        await ctx.route(SB + "/**", route_supabase)
        pg = await ctx.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        # 1) sin sesión → puerta Supabase (correo), no la contraseña compartida
        await pg.goto(URL); await pg.wait_for_timeout(1200)
        check("gate: email form shown without session", await pg.locator("input[type=email]").count() == 1)
        check("gate: no shared-password field", await pg.locator("input[type=password]").count() == 0)
        await pg.screenshot(path="/home/claude/dit8/shots/gate_email.png"); OUT["shots"].append("gate_email.png")
        # 2) sesión sin perfil → mensaje y salir
        await session_for(pg, "nobody"); await pg.reload(); await pg.wait_for_timeout(1500)
        txt = await pg.inner_text("body")
        check("no profile: access message", "no access profile" in txt and "nobody@x" in txt, txt[:200])
        # 3) viewer: dashboard Lighthouse visible, selector de programa, sin finanzas/horas
        await pg.evaluate("localStorage.clear()"); await session_for(pg, "viewer"); await pg.reload(); await pg.wait_for_timeout(2500)
        check("viewer: dashboard rendered", await pg.locator("[data-kpi=program]").count() == 1)
        check("viewer: sign-out shows role", "viewer" in (await pg.inner_text("[data-kpi=sign-out]")))
        check("viewer: lighthouse tabs present", await pg.locator("[data-tab=goals]").count() == 1 and await pg.locator("[data-tab=windows]").count() == 1)
        await pg.select_option("[data-kpi=program]", "amzl"); await pg.wait_for_timeout(2500)
        check("amzl: console tab shown, lighthouse tabs hidden", await pg.locator("[data-tab=console]").count() == 1 and await pg.locator("[data-tab=goals]").count() == 0)
        check("amzl: station pills hidden", not await pg.locator("[aria-label=Stations]").is_visible())
        check("amzl: station select lists Rome (DIT8) - AMZL from dsp.stations", "Rome (DIT8) - AMZL" in (await pg.inner_text("[data-kpi=console-station]")), await pg.inner_text("[data-kpi=console-station]"))
        check("amzl: lighthouse coverage line hidden", await pg.locator("[data-kpi=coverage]").count() == 0)
        subs = await pg.locator("[data-sub]").all_inner_texts()
        check("viewer: only Station sub-tab", subs == ["Station"], str(subs))
        # rango completo del año → W50 publicada, W51 missing
        await pg.evaluate("window.__dsp && window.__dsp.set({from:'2026-W49', to:'2026-W52'})"); await pg.wait_for_timeout(2500)
        weeks = await pg.locator("[data-kpi=console-weeks] tbody tr").all_inner_texts()
        check("weeks table: W50 published POOR 89.75% / 97.75%", any("2026-W50" in w and "published" in w and "POOR" in w and "89.75%" in w and "97.75%" in w for w in weeks), str(weeks)[:300])
        check("weeks table: W51 marked not published (no zeros)", any("2026-W51" in w and "not published" in w and "0.00%" not in w for w in weeks), str(weeks)[:300])
        check("tile overall 42.84 POOR", "42.84" in (await pg.inner_text("[data-kpi=sc-overall]")) and "POOR" in (await pg.inner_text("[data-kpi=sc-overall]")))
        check("tile DNR DPMO 5,789", "5,789" in (await pg.inner_text("[data-kpi=sc-dnr]")))
        check("tile volume 4,146 / 4,628", "4,146 / 4,628" in (await pg.inner_text("[data-kpi=sc-volume]")))
        check("freshness line present", "Last import" in (await pg.inner_text("[data-kpi=console-freshness]")))
        await pg.screenshot(path="/home/claude/dit8/shots/console_week_viewer.png", full_page=True); OUT["shots"].append("console_week_viewer.png")
        await pg.click("[data-grain=day]"); await pg.wait_for_timeout(2000)
        days = await pg.locator("[data-kpi=console-days] tbody tr").all_inner_texts()
        check("daily: 21/12 841 / 781 / 0 DNR / 17 RTS 2.02% / RTS DPMO 20,214 / 44 (44/44)", any("21/12/2026" in d and "\t841\t781\t0\t0\t17\t2.02%\t20,214\t44\t44 / 44\t" in d for d in days), str(days)[:300])
        check("daily: 20/12 721/700, dnr 6 (8,571 DPMO), rts 21 (29,126), 40 routes, no work summary", any("20/12/2026" in d and "\t721\t700\t6\t8,571\t21\t2.91%\t29,126\t40\t—\t" in d for d in days), str(days)[:300])
        await pg.screenshot(path="/home/claude/dit8/shots/console_day_viewer.png", full_page=True); OUT["shots"].append("console_day_viewer.png")
        # 4) ops: Station + Hours (sin Finanzas)
        await pg.evaluate("localStorage.clear()"); await session_for(pg, "ops"); await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.select_option("[data-kpi=program]", "amzl"); await pg.wait_for_timeout(2000)
        subs = await pg.locator("[data-sub]").all_inner_texts(); check("ops: Station + Hours", subs == ["Station", "Hours"], str(subs))
        await pg.evaluate("window.__dsp && window.__dsp.set({from:'2026-W49', to:'2026-W52'})"); await pg.click("[data-sub=hours]"); await pg.wait_for_timeout(2500)
        hrs = await pg.locator("[data-kpi=console-hours] tbody tr").all_inner_texts()
        check("hours: 21/12 SUBMITTED 2 routes, 1 suppressed, 7.50 / 4.00 / 4.67 h", any("21/12/2026" in h and "SUBMITTED" in h and "7.50" in h and "4.00" in h and "4.67" in h for h in hrs), str(hrs)[:300])
        check("hours: worksheet status 47 submitted", any("47 submitted" in h for h in hrs), str(hrs)[:300])
        check("hours: note says not approved hours", "Not approved hours" in (await pg.inner_text("[data-view=console]")))
        await pg.screenshot(path="/home/claude/dit8/shots/console_hours_ops.png", full_page=True); OUT["shots"].append("console_hours_ops.png")
        # 5) finance: Station + Finance + Hours; libro de facturas
        await pg.evaluate("localStorage.clear()"); await session_for(pg, "finance"); await pg.reload(); await pg.wait_for_timeout(2500)
        await pg.select_option("[data-kpi=program]", "amzl"); await pg.wait_for_timeout(2000)
        subs = await pg.locator("[data-sub]").all_inner_texts(); check("finance: Station + Finance + Hours", subs == ["Station", "Finance", "Hours"], str(subs))
        await pg.click("[data-sub=finance]"); await pg.wait_for_timeout(2500)
        inv = await pg.locator("[data-kpi=console-invoices] tbody tr").all_inner_texts()
        check("ledger: W49 €26,600.98 paid 17/12/2026 Completed", any("W49" in r and "€26,600.98" in r and "17/12/2026" in r and "Completed" in r for r in inv), str(inv)[:400])
        check("ledger: W50 €68,565.24 pending, expected 27/12/2026, no paid date", any("W50" in r and "€68,565.24" in r and "27/12/2026" in r and "Ready for payment" in r for r in inv), str(inv)[:400])
        check("tiles: ready €68,565.24 / completed €26,600.98", "€68,565.24" in (await pg.inner_text("[data-kpi=fin-PR]")) and "€26,600.98" in (await pg.inner_text("[data-kpi=fin-CO]")))
        w49 = pg.locator("[data-kpi=console-invoices] tbody tr[data-batch]").filter(has_text="W49").first
        await w49.click(); await pg.wait_for_timeout(2000)
        lines_txt = await pg.inner_text("[data-kpi=console-invoices]")
        check("lines: summary totals €21,803.69 net / €4,797.29 VAT (Σ lines; PDF prints 4,796.81) / €26,600.98 and 4 Hours block line", "€21,803.69" in lines_txt and "€4,797.29" in lines_txt and "€26,600.98" in lines_txt and "Block of 4 Hours" in lines_txt, lines_txt[-600:])
        rec_txt = await pg.inner_text("[data-kpi=invoice-recon]")
        check("recon line: PDF €26,600.50 vs console €26,600.98, diff €0.48", "€26,600.50" in rec_txt and "€26,600.98" in rec_txt and "€0.48" in rec_txt, rec_txt)
        ws_cells = await pg.locator("[data-kpi=console-invoices] tr[data-line^=detail] [data-ws]").all_inner_texts()
        ws_flags = await pg.locator("[data-kpi=console-invoices] tr[data-line^=detail] [data-ws]").evaluate_all("els => els.map(e => e.dataset.ws)")
        check("worksheet check: 03/12 lines match (21, 9, 9 blocks + 2,008 km), other days n/a", ws_flags.count("match") == 4 and ws_flags.count("mismatch") == 0 and ws_flags.count("na") == 8 and any("2,008" in t for t in ws_cells), f"{ws_flags} {ws_cells}")
        await pg.screenshot(path="/home/claude/dit8/shots/console_finance.png", full_page=True); OUT["shots"].append("console_finance.png")
        await pg.click("[data-sub=hours]"); await pg.wait_for_timeout(2500)
        bbw = await pg.locator("[data-kpi=console-billable-week] tbody tr").all_inner_texts()
        check("billable blocks W49: Sameday 4h 21 / 3h30m 9 / Multi-Use 3h 9 (1 suppressed)", any("2026-W49" in r and "Sameday Parcel" in r and "4h" in r and "\t21\t" in r for r in bbw) and any("Multi-Use" in r and "\t9\t1\t" in r for r in bbw), str(bbw))
        await pg.screenshot(path="/home/claude/dit8/shots/console_hours_finance.png", full_page=True); OUT["shots"].append("console_hours_finance.png")
        # 6) viewer no puede leer facturas aunque pida la URL (RLS) — consulta directa con su JWT
        tok = open("/tmp/pgrst/user_viewer.jwt").read().strip()
        r = await ctx.request.get(PGRST + "/invoices?select=batch_id,amount", headers={"Authorization": f"Bearer {tok}", "Accept-Profile": "dsp"})
        check("RLS: viewer JWT gets 0 invoices from the API", r.status == 200 and (await r.json()) == [], f"{r.status} {await r.text()}"[:200])
        tokf = open("/tmp/pgrst/user_finance.jwt").read().strip()
        r = await ctx.request.get(PGRST + "/da_week_metrics?select=transporter_id", headers={"Authorization": f"Bearer {tokf}", "Accept-Profile": "dsp"})
        check("RLS: finance JWT gets 0 driver-level rows", r.status == 200 and (await r.json()) == [], f"{r.status} {await r.text()}"[:200])
        # 7) idiomas IT / ES en la página console
        for code, exp in (("it", "Scorecard di stazione"), ("es", "Scorecard de estación")):
            await pg.click("[data-sub=station]"); await pg.click(f"button[lang={code}]"); await pg.wait_for_timeout(800)
            check(f"lang {code}: console translated", exp.lower() in (await pg.inner_text("[data-view=console]")).lower())
        await pg.click("button[lang=it]"); await pg.wait_for_timeout(600); await pg.screenshot(path="/home/claude/dit8/shots/console_week_it.png", full_page=True); OUT["shots"].append("console_week_it.png")
        # 8) volver a SSD: pestañas Lighthouse y estaciones de nuevo
        await pg.click("button[lang=en]"); await pg.select_option("[data-kpi=program]", "ssd"); await pg.wait_for_timeout(1500)
        check("back to SSD: lighthouse tabs restored", await pg.locator("[data-tab=goals]").count() == 1 and await pg.locator("[data-tab=console]").count() == 0)
        check("back to SSD: station pills visible", await pg.locator("[aria-label=Stations]").is_visible())
        # 9) salir
        await pg.click("[data-kpi=sign-out]"); await pg.wait_for_timeout(1500)
        check("sign out: back to email gate", await pg.locator("input[type=email]").count() == 1)
        check("no page errors", not errors, "; ".join(errors)[:300])
        await br.close()
    n = len(OUT["checks"]); f = sum(1 for c in OUT["checks"] if not c["ok"])
    print(f"\n{n} checks, {f} failures")
    json.dump(OUT, open("/home/claude/dit8/e2e_console_result.json", "w"), indent=1)
    sys.exit(1 if f else 0)


if __name__ == "__main__":
    asyncio.run(main())
