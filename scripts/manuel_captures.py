#!/usr/bin/env python3
"""Captures d'écran du manuel : lance une instance CCS de démonstration (faux comptes,
faux mot de passe, aucune donnée réelle) et photographie la version web avec Chromium.
Usage : python3 scripts/manuel_captures.py [dossier_sortie]"""
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest import mock

os.environ.setdefault("PLAYWRIGHT_BROWSERS_PATH", str(Path.home() / ".cache" / "ms-playwright"))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "manuel" / "img")
PORT = 8421
ORIGIN = f"http://127.0.0.1:{PORT}"


async def demo_server(tmp):
    from aiohttp import web as aweb
    from ccs_app.server import auth, bridge, paths, rpc, web
    from ccs_app.server.tokens import TokenStore
    from tests.helpers import make_home
    home = make_home(tmp)
    os.environ.update({"CCS_SERVER_ROOT": tmp, "HOME": str(home)})
    loop = asyncio.get_running_loop()
    bridges = []

    async def start_bridge(user):
        b = bridge.build(user, paths.bridge_key(user).read_bytes(), start_daemon=False, install_claude=False)
        await b.start(paths.bridge_socket(user))
        bridges.append(b)

    svc = auth.AuthService(TokenStore(paths.sessions_file()),
                           pam_check=lambda u, p: (u, p) == ("demo", "demo-mdp"), allowed=lambda u: u == "demo",
                           spawn_bridge=lambda u: asyncio.run_coroutine_threadsafe(start_bridge(u), loop).result(5),
                           refuse_delay=0, chown=lambda *_: None)
    srv = rpc.RpcServer(svc.handlers())
    await srv.start_unix(paths.auth_socket(), 0o600)
    app = web.make_app(web.AuthClient(), web.BridgeConnector(), {"listen": f"127.0.0.1:{PORT}", "origin": ORIGIN})
    runner = aweb.AppRunner(app)
    await runner.setup()
    await aweb.TCPSite(runner, "127.0.0.1", PORT).start()
    return runner


def slug(t):
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-") or "page"


SECRET = []


def shoot(tmp):
    import pyotp
    from playwright.sync_api import sync_playwright
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        for nom, vp, mobile in (("pc", {"width": 1280, "height": 800}, False), ("tel", {"width": 390, "height": 844}, True)):
            ctx = b.new_context(viewport=vp, is_mobile=mobile, device_scale_factor=2 if mobile else 1,
                                color_scheme="light", locale="fr-FR")
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)))
            pg.goto(ORIGIN)
            pg.wait_for_selector("#login-form", state="visible")
            pg.screenshot(path=str(OUT / f"{nom}-01-connexion.png"))
            pg.fill("input[name=user]", "demo")
            pg.fill("input[name=password]", "demo-mdp")
            pg.click("#login-submit")
            if not SECRET:
                pg.wait_for_selector("#login-secret", state="visible")
                pg.wait_for_timeout(500)
                SECRET.append(pg.inner_text("#login-secret").strip())
                pg.screenshot(path=str(OUT / f"{nom}-02-double-authentification.png"))
            else:
                pg.wait_for_selector("input[name=code]", state="visible")
            pg.fill("input[name=code]", pyotp.TOTP(SECRET[0]).now())
            pg.click("#login-submit")
            pg.wait_for_selector("#shell", state="visible")
            pg.wait_for_timeout(2500)
            n = 3
            pg.evaluate("document.querySelectorAll('*').forEach(e=>{if(e.scrollTop)e.scrollTop=0})")
            pg.screenshot(path=str(OUT / f"{nom}-{n:02d}-accueil.png"))
            if mobile:
                for sel in ("#side-toggle", "#menu-toggle", "button[aria-label=Menu]"):
                    pass
            labels = pg.eval_on_selector_all("#nav button, #nav a", "els=>els.map(e=>e.innerText.trim()||e.title||e.getAttribute('aria-label')||'')")
            print(nom, "nav:", labels, errs[:2])
            for i, lab in enumerate(labels):
                if not lab or lab.lower().startswith("accueil"):
                    continue
                try:
                    pg.locator("#nav button, #nav a").nth(i).click(timeout=3000)
                    pg.wait_for_timeout(1800)
                    n += 1
                    pg.screenshot(path=str(OUT / f"{nom}-{n:02d}-{slug(lab)}.png"))
                    if mobile and lab == "Plus":
                        for sub in ("Jarvis", "Analyse", "Coffre", "Réglages"):
                            try:
                                pg.get_by_role("button", name=sub, exact=True).last.click(timeout=3000)
                                pg.wait_for_timeout(1800)
                                n += 1
                                pg.screenshot(path=str(OUT / f"{nom}-{n:02d}-{slug(sub)}.png"))
                                pg.locator("#nav button, #nav a").nth(i).click(timeout=3000)
                                pg.wait_for_timeout(800)
                            except Exception as e:
                                print("  saut", sub, str(e)[:80])
                except Exception as e:
                    print("  saut", lab, str(e)[:80])
            ctx.close()
        b.close()


async def main():
    tmp = tempfile.mkdtemp(prefix="ccs-manuel-")
    runner = await demo_server(tmp)
    try:
        await asyncio.get_running_loop().run_in_executor(None, shoot, tmp)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
