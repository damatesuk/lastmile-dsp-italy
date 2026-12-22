# -*- coding: utf-8 -*-
"""Sesión autenticada con la DSP Console (Playwright, perfil persistente) y llamadas a la API con las cookies."""
import json
import logging
import time
from urllib.parse import urlencode

from .config import BASE_URL

log = logging.getLogger("dspc")


class NeedsLogin(Exception):
    """La sesión de Amazon ha caducado o pide un paso interactivo (MFA/captcha)."""


class ApiError(Exception):
    def __init__(self, status, url, body=""):
        super().__init__(f"HTTP {status} {url} {body[:200]}")
        self.status, self.url, self.body = status, url, body


def _looks_like_login(url, body=""):
    u = (url or "").lower()
    return ("/ap/signin" in u or "signin" in u or "/ap/mfa" in u or "/ap/cvf" in u or "amazon.com/ap/" in u
            or "ap/challenge" in u or ("<form" in body.lower() and "ap_email" in body))


class ConsoleSession:
    """Contexto Playwright persistente. Uso: `with ConsoleSession(settings) as s: s.get_json(...)`."""

    def __init__(self, settings, headless=None):
        self.s = settings
        self.headless = settings.headless if headless is None else headless
        self._pw = None
        self.ctx = None
        self.page = None

    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        opts = dict(viewport={"width": 1400, "height": 900}, locale="it-IT", timezone_id="Europe/Rome", accept_downloads=True)
        if self.headless and self.s.state_file.exists():
            # modo headless: contexto efímero con el estado de sesión exportado por `dspc login` (cookies en JSON, portable entre máquinas)
            self._browser = self._pw.chromium.launch(headless=True)
            self.ctx = self._browser.new_context(storage_state=str(self.s.state_file), **opts)
            self._persistent = False
        else:
            # modo interactivo (login): perfil persistente en una ventana visible
            self.s.profile_dir.mkdir(parents=True, exist_ok=True)
            self.ctx = self._pw.chromium.launch_persistent_context(str(self.s.profile_dir), headless=self.headless, args=["--disable-blink-features=AutomationControlled"], **opts)
            self._persistent = True
        self.ctx.set_default_timeout(self.s.timeout_ms)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        return self

    def save_state(self):
        """Exporta cookies/localStorage a state.json (gitignored) para las ejecuciones headless, también desde la VM de Cowork."""
        self.s.state_file.parent.mkdir(parents=True, exist_ok=True)
        self.ctx.storage_state(path=str(self.s.state_file))
        try:
            self.s.state_file.chmod(0o600)
        except OSError:
            pass

    def __exit__(self, *a):
        try:
            if self.ctx:
                try:
                    if self.is_logged_in():
                        self.save_state()      # renueva cookies rotadas
                except Exception:  # noqa: BLE001
                    pass
                self.ctx.close()
            if getattr(self, "_browser", None):
                self._browser.close()
        finally:
            if self._pw:
                self._pw.stop()

    # ── login ──
    def interactive_login(self, wait_minutes=10):
        """Abre la consola en una ventana visible y espera a que el usuario complete login + MFA. Nunca teclea credenciales."""
        self.page.goto(f"{BASE_URL}/dspconsolev2", wait_until="domcontentloaded")
        deadline = time.time() + wait_minutes * 60
        while time.time() < deadline:
            if self.is_logged_in(probe=True):
                self.save_state()
                log.info("Login OK — sesión guardada en %s y %s", self.s.profile_dir, self.s.state_file)
                return True
            time.sleep(3)
        raise NeedsLogin("login no completado en el tiempo previsto")

    def is_logged_in(self, probe=False):
        """Comprueba la sesión con una llamada ligera de la API (sin navegar por la UI)."""
        try:
            r = self.ctx.request.get(f"{BASE_URL}/dspconsolev2/api/getStations", max_redirects=0)
        except Exception as e:  # noqa: BLE001
            log.debug("probe error %s", e)
            return False
        if r.status != 200:
            return False
        try:
            data = r.json()
        except Exception:  # noqa: BLE001
            return False
        return isinstance(data, list)

    def require_login(self):
        if not self.is_logged_in():
            raise NeedsLogin("sesión caducada: ejecute `dspc login`")

    # ── API ──
    def get(self, path, params=None, retries=3, backoff=2.0, ok_empty=True, expect="json"):
        """GET autenticado. Devuelve (status, bytes, headers). Lanza NeedsLogin si redirige al login."""
        url = (path if path.startswith("http") else f"{BASE_URL}{path}") + (("?" + urlencode(params, doseq=True)) if params else "")
        last = None
        for attempt in range(retries):
            try:
                r = self.ctx.request.get(url, max_redirects=0, timeout=self.s.timeout_ms,
                                         headers={"accept": "application/json, text/plain, */*" if expect == "json" else "*/*"})
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(backoff * (attempt + 1))
                continue
            if r.status in (301, 302, 303, 307):
                loc = r.headers.get("location", "")
                if _looks_like_login(loc):
                    raise NeedsLogin(f"redirigido al login desde {path}")
                raise ApiError(r.status, url, loc)
            body = r.body()
            if r.status == 200:
                if expect == "json" and _looks_like_login(url, body[:4000].decode("utf-8", "ignore")):
                    raise NeedsLogin(f"página de login devuelta por {path}")
                return r.status, body, dict(r.headers)
            if r.status in (401, 403):
                raise NeedsLogin(f"HTTP {r.status} en {path}")
            if r.status == 400:
                raise ApiError(400, url, body.decode("utf-8", "ignore"))
            last = ApiError(r.status, url, body.decode("utf-8", "ignore"))
            time.sleep(backoff * (attempt + 1))
        raise last if last else ApiError(0, url, "sin respuesta")

    def get_json(self, path, params=None, **kw):
        status, body, headers = self.get(path, params, **kw)
        text = body.decode("utf-8", "ignore")
        if not text.strip():
            return None, body
        try:
            return json.loads(text), body
        except json.JSONDecodeError as e:
            raise ApiError(status, path, f"JSON inválido: {text[:120]}") from e
