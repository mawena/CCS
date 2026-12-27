"""Relais des bureaux (server/bureaux.py) devant un faux portail GNOME-WEB."""

import asyncio
import json
import unittest

from aiohttp import WSMsgType, web as aioweb
from aiohttp.test_utils import AioHTTPTestCase, TestServer

from ccs_app.server import bureaux, web
from tests.test_server_web import ORIGIN, FakeAuth, FakeBridges

JETON = "j" * 43
B = "/bureau/pc-maison"


class CandidatsTest(unittest.TestCase):
    def test_seulement_les_pc_linux_en_ligne_du_reseau_maille(self):
        etat = {"self": {"name": "vps", "os": "linux", "online": True, "ips": ["100.64.0.1"]},
                "peers": [{"name": "pc", "os": "linux", "online": True, "ips": ["100.64.0.9", "fd7a::9"]},
                          {"name": "eteint", "os": "linux", "online": False, "ips": ["100.64.0.10"]},
                          {"name": "pixel", "os": "android", "online": True, "ips": ["100.64.0.3"]},
                          {"name": "../x", "os": "linux", "online": True, "ips": ["100.64.0.4"]},
                          {"name": "hors", "os": "linux", "online": True, "ips": ["192.168.0.4", "169.254.169.254"]}]}
        self.assertEqual(bureaux.candidats(etat), {"vps": ["127.0.0.1", "100.64.0.1"], "pc": ["100.64.0.9"]})

    def test_origine_sans_le_port_443(self):
        """Le portail compare Origin à Host : aiohttp omet « :443 » dans Host, l'origine aussi."""
        self.assertEqual(bureaux.adresse("100.64.0.10", 443), "https://100.64.0.10")
        self.assertEqual(bureaux.adresse("100.64.0.10", 8443), "https://100.64.0.10:8443")

    def test_fiche(self):
        self.assertIsNone(bureaux.fiche({"machine": "x"}))
        self.assertIsNone(bureaux.fiche([]))
        self.assertEqual(bureaux.fiche({"machine": "x", "systeme": "U", "version": "1", "ecran_reel": True}),
                         {"systeme": "U", "version": "1", "ecran_reel": True})


class RelaisTest(AioHTTPTestCase):
    async def get_application(self):
        self.recus = []
        portail = aioweb.Application()

        async def info(_):
            return aioweb.json_response({"machine": "pc", "systeme": "Ubuntu", "version": "0.4.0"})

        async def connexion(r):
            self.recus.append((r.headers.get("Origin"), dict(r.cookies), await r.json()))
            rep = aioweb.json_response({"ok": True})
            rep.set_cookie("gnome_web", JETON, max_age=43200, path="/", secure=True, httponly=True)
            return rep

        async def moi(r):
            if r.cookies.get("gnome_web") != JETON:
                return aioweb.Response(status=401, text="<script>alert(1)</script>", content_type="text/html")
            return aioweb.json_response({"utilisateur": "alice"})

        async def envoi(r):
            self.recus.append((r.query_string, len(await r.read())))
            return aioweb.json_response({"nom": "a"})

        async def contenu(_):
            return aioweb.Response(body=b"<script>x</script>", content_type="text/html",
                                   headers={"Content-Disposition": "inline; filename=x.html"})

        async def ws(r):
            c = aioweb.WebSocketResponse()
            await c.prepare(r)
            self.recus.append((r.headers.get("Origin"), dict(r.cookies)))
            async for m in c:
                if m.data == b"fin":
                    await c.close(code=4003)
                    break
                await c.send_bytes(m.data * 2)
            return c

        async def deconnexion(_):
            rep = aioweb.json_response({"ok": True})
            rep.del_cookie("gnome_web")
            return rep
        for m, p, h in (("GET", "/api/info", info), ("POST", "/api/connexion", connexion), ("GET", "/api/moi", moi),
                        ("POST", "/api/fichiers", envoi), ("GET", "/api/fichiers/contenu", contenu),
                        ("GET", "/ws", ws), ("POST", "/api/deconnexion", deconnexion)):
            portail.router.add_route(m, p, h)
        self.portail = TestServer(portail)
        await self.portail.start_server()
        self.addAsyncCleanup(self.portail.close)
        self.auth = FakeAuth()
        self.auth.admin = True
        app = web.make_app(self.auth, FakeBridges(), {"listen": "127.0.0.1:8420", "origin": ORIGIN})
        # le relais parle https aux machines ; le faux portail répond en http
        self.relais = next(r.handler.__self__ for r in app.router.routes()
                           if isinstance(getattr(r.handler, "__self__", None), bureaux.Bureaux))
        vrai = self.relais.client()
        for nom in ("get", "request", "ws_connect"):
            f = getattr(vrai, nom)
            i = 1 if nom == "request" else 0

            def http(*a, _f=f, _i=i, **k):
                a = list(a)
                a[_i] = a[_i].replace("https://", "http://")
                return _f(*a, **k)
            setattr(vrai, nom, http)
        self.relais.ports = (self.portail.port,)

        async def reseau(_r, _q):
            return {"self": {}, "peers": [{"name": "pc-maison", "os": "linux", "online": True, "ips": ["100.64.0.9"]}]}
        self.relais.reseau = reseau
        self.relais.sonder_ip = self.relais.sonder

        async def sonder(_adresses):
            return await self.relais.sonder_ip(["127.0.0.1"])
        self.relais.sonder = sonder
        return app

    def session(self):
        self.client.session.cookie_jar.update_cookies({"ccs_session": "SESSION-1"})

    def jeton(self):
        self.client.session.cookie_jar.update_cookies({bureaux.cookie("pc-maison"): JETON})

    async def test_reserve_aux_super_administrateurs(self):
        for chemin in ("/api/bureaux", B + "/api/moi", B + "/ws", B + "/son", B + "/api/fichiers/contenu?chemin=a"):
            r = await self.client.get(chemin, headers={"Origin": ORIGIN})
            self.assertEqual(r.status, 401, chemin)
        self.session()
        self.auth.admin = False
        for chemin in ("/api/bureaux", B + "/api/moi", B + "/ws", B + "/api/fichiers/contenu?chemin=a"):
            r = await self.client.get(chemin, headers={"Origin": ORIGIN})
            self.assertEqual(r.status, 403, chemin)
        self.assertEqual(self.recus, [])

    async def test_liste(self):
        self.session()
        r = await self.client.get("/api/bureaux")
        self.assertEqual(await r.json(), {"bureaux": {"pc-maison": {"systeme": "Ubuntu", "version": "0.4.0", "ecran_reel": False}}})

    async def test_connexion_cookie_limite_a_la_machine(self):
        self.session()
        corps = {"utilisateur": "alice", "mot_de_passe": "x"}
        r = await self.client.post(B + "/api/connexion", json=corps, headers={"Origin": "https://ailleurs.example"})
        self.assertEqual(r.status, 403)
        r = await self.client.post(B + "/api/connexion", json=corps, headers={"Origin": ORIGIN})
        self.assertEqual(await r.json(), {"ok": True})
        self.assertEqual(self.recus[0][1], {})                       # les cookies de CCS restent ici
        self.assertTrue(self.recus[0][0].endswith(str(self.portail.port)))
        pose = next(c for c in r.headers.getall("Set-Cookie") if c.startswith("ccs_bureau_")).lower()
        for m in ("httponly", "secure", "samesite=strict", "path=/bureau/pc-maison/"):
            self.assertIn(m, pose)

    async def test_deconnexion_retire_le_cookie(self):
        self.session()
        r = await self.client.post(B + "/api/deconnexion", headers={"Origin": ORIGIN})
        self.assertIn("ccs_bureau_", r.headers["Set-Cookie"])
        self.assertIn("Max-Age=0", r.headers["Set-Cookie"])

    async def test_rien_de_la_machine_ne_s_execute_dans_ccs(self):
        self.session()
        r = await self.client.get(B + "/api/moi")
        self.assertEqual((r.status, r.content_type), (401, "application/json"))
        self.assertNotIn("script", await r.text())
        r = await self.client.get(B + "/api/fichiers/contenu?chemin=a")
        self.assertEqual(r.content_type, "application/octet-stream")
        self.assertTrue(r.headers["Content-Disposition"].startswith("attachment;"))
        self.assertIn("sandbox", r.headers["Content-Security-Policy"])
        self.assertEqual(await r.read(), b"<script>x</script>")

    async def test_chemins_fermes(self):
        self.session()
        for chemin in ("/api/autre", "/api/info/x", "/novnc/..%2f..%2fapp.js", "/statique/..%2f..%2f..%2fapp.js", "/xyz"):
            self.assertEqual((await self.client.get(B + chemin)).status, 404, chemin)
        self.assertEqual((await self.client.get("/bureau/inconnue/api/moi")).status, 404)
        self.assertEqual((await self.client.get("/bureau/PC%20x/")).status, 404)

    async def test_interface_servie_par_ccs(self):
        for chemin, texte in (("/", "formulaire"), ("/bureau", "voile"), ("/statique/bureau.js", "RFB"),
                              ("/novnc/core/rfb.js", "export default"), ("/novnc/vendor/pako/lib/zlib/inflate.js", "inflate")):
            r = await self.client.get(B + chemin)
            self.assertEqual(r.status, 200, chemin)
            self.assertIn(texte, await r.text())
            self.assertIn("frame-ancestors 'self'", r.headers["Content-Security-Policy"])
        r = await self.client.get("/")
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        r = await self.client.get(B, allow_redirects=False)
        self.assertEqual(r.headers["Location"], B + "/")

    async def test_deja_connecte_va_au_bureau(self):
        self.session()
        self.assertEqual((await self.client.get(B + "/", allow_redirects=False)).status, 200)
        self.jeton()
        r = await self.client.get(B + "/", allow_redirects=False)
        self.assertEqual((r.status, r.headers.get("Location")), (302, "bureau"))

    async def test_envoi_de_fichier(self):
        self.session()
        r = await self.client.post(B + "/api/fichiers?chemin=@&nom=" + "a%26b.txt&autre=1", data=b"z" * 300000,
                                   headers={"Origin": ORIGIN})
        self.assertEqual(r.status, 200)
        self.assertEqual(self.recus[-1], ("chemin=@&nom=a%26b.txt", 300000))

    async def test_machine_injoignable(self):
        self.session()
        await self.client.get("/api/bureaux")
        await self.portail.close()
        r = await self.client.get(B + "/api/moi")
        self.assertEqual(r.status, 502)
        self.assertIn("ne répond pas", (await r.json())["erreur"])

    async def test_canal(self):
        self.session()
        ws = await self.client.ws_connect(B + "/ws", origin=ORIGIN)
        self.assertEqual((await ws.receive()).type, WSMsgType.CLOSE)
        self.assertEqual(ws.close_code, 4001)                         # pas connecté à cette machine
        self.jeton()
        ws = await self.client.ws_connect(B + "/ws", origin=ORIGIN)
        await ws.send_bytes(b"ab")
        self.assertEqual(await ws.receive_bytes(), b"abab")
        self.assertEqual(self.recus[-1][1], {"gnome_web": JETON})
        await ws.send_bytes(b"fin")
        await ws.receive()
        self.assertEqual(ws.close_code, 4003)                         # la raison donnée par la machine

    async def test_deconnexion_de_ccs_ferme_le_canal(self):
        self.session()
        self.jeton()
        ws = await self.client.ws_connect(B + "/ws", origin=ORIGIN)
        await ws.send_bytes(b"ab")
        await ws.receive_bytes()
        await self.client.post("/api/logout", headers={"Origin": ORIGIN})
        await asyncio.wait_for(ws.receive(), 5)
        self.assertEqual(ws.close_code, 4001)

    async def test_corps_trop_gros(self):
        self.session()
        r = await self.client.post(B + "/api/connexion", data=json.dumps({"x": "y" * 20000}), headers={"Origin": ORIGIN})
        self.assertEqual(r.status, 413)


if __name__ == "__main__":
    unittest.main()
