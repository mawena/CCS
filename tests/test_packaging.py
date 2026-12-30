"""Paquets Debian : ccs (cœur), ccs-bureau (interface GTK), ccs-serveur (services du serveur)."""

import ast
import re
import sys
import unittest
from pathlib import Path

DEB = Path(__file__).resolve().parent.parent / "debian"
GUI_DEPS = ("python3-gi-cairo", "gir1.2-gtk-4.0", "gir1.2-adw-1", "gir1.2-vte-3.91", "gir1.2-gtksource-5",
            "gir1.2-gtk-3.0", "gir1.2-ayatanaappindicator3-0.1")


def stanzas():
    out = {}
    for block in (DEB / "control").read_text(encoding="utf-8").split("\n\n"):
        fields, key = {}, None
        for line in block.splitlines():
            if line.startswith((" ", "\t")) and key:
                fields[key] += " " + line.strip()
            elif ":" in line:
                key, _, value = line.partition(":")
                fields[key] = value.strip()
        if "Package" in fields:
            out[fields["Package"]] = fields
    return out


def unit(name):
    text = (DEB / name).read_text(encoding="utf-8")
    return dict(re.findall(r"^([A-Za-z]+)=(.*)$", text, flags=re.M)), text


class PackagingTest(unittest.TestCase):
    def test_control_three_packages(self):
        s = stanzas()
        self.assertEqual(set(s), {"ccs", "ccs-bureau", "ccs-natif", "ccs-serveur", "ccs-desktop", "ccs-all"})
        self.assertIn("ccs-bureau", s["ccs"]["Recommends"])
        self.assertIn("ccs (= ${binary:Version})", s["ccs-bureau"]["Depends"])
        self.assertIn("ccs (<< 0.11.0)", s["ccs-bureau"]["Replaces"])
        self.assertIn("ccs (<< 0.11.0)", s["ccs-bureau"]["Breaks"])
        for dep in ("ccs (= ${binary:Version})", "python3-aiohttp", "python3-pyotp", "python3-qrcode", "libpam0g"):
            self.assertIn(dep, s["ccs-serveur"]["Depends"])
        self.assertIn("python3-urwid", s["ccs"]["Depends"])

    def test_all_metapackage(self):
        s = stanzas()["ccs-all"]
        for pkg in ("ccs", "ccs-bureau", "ccs-serveur"):
            self.assertIn(f"{pkg} (= ${{binary:Version}})", s["Depends"])
        self.assertEqual(s["Section"], "metapackages")
        self.assertIn("ccs-all", (DEB.parent / "scripts" / "build-deb.sh").read_text())

    def test_desktop_metapackage(self):
        s = stanzas()["ccs-desktop"]
        for dep in ("ccs-bureau (= ${binary:Version})", "tailscale", "tailscale-archive-keyring"):
            self.assertIn(dep, s["Depends"])
        text = (DEB / "ccs-desktop.postinst").read_text()
        self.assertIn("tailscale set --operator", text)
        self.assertNotRegex(text, r"hskey|authkey|tailscale up")      # paquet public : aucune clé, aucune liaison d'office
        self.assertIn("ccs-desktop", (DEB.parent / "scripts" / "build-deb.sh").read_text())

    def test_desktop_installs_every_library(self):
        """Tout module Python externe importé par CCS, même tard, vient avec `ccs-desktop`."""
        packages = {"aiohttp": "python3-aiohttp", "certifi": "python3-certifi", "cryptography": "python3-cryptography",
                    "PyQt6": "python3-pyqt6", "gi": "python3-gi", "markdown_it": "python3-markdown-it", "pyotp": "python3-pyotp",
                    "pyte": "python3-pyte", "qrcode": "python3-qrcode", "setproctitle": "python3-setproctitle",
                    "typing_extensions": "python3-typing-extensions", "urwid": "python3-urwid"}
        optional = {"ccs_app", "edge_tts", "faster_whisper", "modal", "numpy", "onnxruntime", "tabulate", "wcwidth"}   # embarqués ou facultatifs
        found = set()
        for f in (DEB.parent / "ccs_app").rglob("*.py"):
            for n in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
                names = ([a.name for a in n.names] if isinstance(n, ast.Import)
                         else [n.module] if isinstance(n, ast.ImportFrom) and not n.level else [])
                found |= {x.split(".")[0] for x in names}
        found -= set(sys.stdlib_module_names) | optional
        self.assertEqual(found - set(packages), set(), "module externe sans paquet Debian connu")
        s = stanzas()
        deps = {d.split()[0] for p in ("ccs", "ccs-bureau", "ccs-natif", "ccs-desktop") for d in s[p]["Depends"].split(",") if d.strip()}
        self.assertEqual({packages[x] for x in found} - deps, set())
        self.assertIn("python3-pyotp", s["ccs"]["Depends"])           # le pont local (`ccs bridge --local`)
        for dep in ("openssh-server", "git", "rsync", "curl"):
            self.assertIn(dep, deps)
        self.assertIn("enable-linger", (DEB / "ccs-desktop.postinst").read_text())

    def test_native_package(self):
        """Application Qt : ni GTK ni moteur web ; chaque module QML importé a son paquet."""
        s = stanzas()["ccs-natif"]
        self.assertIn("ccs (= ${binary:Version})", s["Depends"])
        self.assertNotRegex(s["Depends"], r"gir1\.2|webengine|webkit")
        self.assertIn("python3-onnxruntime", s["Recommends"])         # « Hey Jarvis » : facultatif, installé d'office
        root = DEB.parent
        imports = set()
        for f in (root / "ccs_app" / "natif" / "qml").glob("*.qml"):
            imports |= set(re.findall(r"^import (Qt[\w.]+)", f.read_text(encoding="utf-8"), flags=re.M))
        for name in imports:
            package = "qml6-module-" + name.removesuffix(".Basic").lower().replace(".", "-")
            self.assertIn(package, re.split(r"[,\s]+", s["Depends"]), name)
        install = (DEB / "ccs-natif.install").read_text()
        for path in ("bin/ccs-natif", "ccs_app/natif", "data/io.ccs.Natif.desktop"):
            self.assertIn(path, install)
            self.assertTrue((root / path).exists(), path)
        self.assertIn("Exec=/usr/bin/ccs-natif", (root / "data" / "io.ccs.Natif.desktop").read_text())
        self.assertIn("ccs-natif", (root / "scripts" / "build-deb.sh").read_text())

    def test_native_replaces_bureau(self):
        """ccs-natif suffit à ccs-desktop et ccs-all : l'application GTK peut être retirée."""
        s = stanzas()
        either = "ccs-bureau (= ${binary:Version}) | ccs-natif (= ${binary:Version})"
        for pkg in ("ccs-desktop", "ccs-all"):
            self.assertIn(either, s[pkg]["Depends"])
        self.assertIn("ccs-bureau | ccs-natif", s["ccs"]["Recommends"])
        icon = "data/io.ccs.ClaudeAccounts.svg"          # commune aux deux applications
        self.assertIn(icon, (DEB / "ccs.install").read_text())
        self.assertNotIn(icon, (DEB / "ccs-bureau.install").read_text())
        for field in ("Replaces", "Breaks"):
            self.assertIn("ccs-bureau (<< 3.7.1)", s["ccs"][field])

    def test_gui_deps_only_in_bureau(self):
        s = stanzas()
        for dep in GUI_DEPS[1:]:
            self.assertNotIn(dep, s["ccs"]["Depends"], dep)
            self.assertNotIn(dep, s["ccs-serveur"]["Depends"], dep)
            self.assertIn(dep.split(" ")[0], s["ccs-bureau"]["Depends"], dep)

    def test_install_files_split(self):
        core = (DEB / "ccs.install").read_text()
        gui = (DEB / "ccs-bureau.install").read_text()
        server = (DEB / "ccs-serveur.install").read_text()
        self.assertIn("ccs_app/server", core)
        self.assertNotIn("ccs_app/gui", core)
        self.assertIn("ccs_app/gui", gui)
        self.assertIn("ccs_app/web", server)
        self.assertIn("etc/pam.d", server)
        self.assertFalse((DEB / "install").exists())

    def test_units_hardening(self):
        auth, _ = unit("ccs-serveur.ccs-auth.service")
        self.assertEqual(auth["User"], "root")
        self.assertEqual(auth["ExecStart"], "/usr/bin/claude-accounts auth-serve")
        self.assertEqual(auth["RuntimeDirectory"], "ccs")
        self.assertEqual(auth["StateDirectory"], "ccs")
        self.assertEqual(auth["ProtectSystem"], "strict")
        self.assertIn("/var/lib/ccs", auth["ReadWritePaths"])
        web, _ = unit("ccs-serveur.ccs-web.service")
        self.assertEqual((web["User"], web["Group"]), ("ccs-web", "ccs-web"))
        for key, value in (("NoNewPrivileges", "yes"), ("ProtectSystem", "strict"), ("ProtectHome", "yes"),
                           ("PrivateTmp", "yes")):
            self.assertEqual(web[key], value, key)
        self.assertEqual(web["ExecStart"], "/usr/bin/claude-accounts web-serve")
        bridge, _ = unit("ccs-serveur.ccs-bridge@.service")
        self.assertEqual(bridge["User"], "%i")
        self.assertIn("bridge --socket /run/ccs/bridge/%i/bridge.sock", bridge["ExecStart"])

    def test_pam_file(self):
        text = (DEB / "pam" / "ccs").read_text()
        self.assertIn("@include common-auth", text)
        self.assertIn("@include common-account", text)

    def test_postinst_never_installs_claude_as_root(self):
        text = (DEB / "ccs.postinst").read_text()
        lines = [l for l in text.splitlines() if "install.sh" in l]
        self.assertTrue(lines)
        for l in lines:
            self.assertIn("runuser", l)
        self.assertIn('[ "$U" != root ]', text)
        self.assertIn("#DEBHELPER#", text)

    def test_server_postinst_creates_user_and_group(self):
        text = (DEB / "ccs-serveur.postinst").read_text()
        self.assertIn("addgroup --system ccs", text)
        self.assertIn("adduser --system", text)
        self.assertIn("ccs-web", text)
        self.assertIn("/etc/ccs/web.json", text)

    def test_debhelper_token_once_on_its_own_line(self):
        """debhelper remplace chaque « #DEBHELPER# », même dans un commentaire : un second bloc
        démarrait ccs-auth avant la création du groupe ccs-web (socket resté en root:root)."""
        scripts = [p for p in DEB.iterdir() if p.suffix in (".preinst", ".postinst", ".prerm", ".postrm")]
        self.assertTrue(scripts)
        for p in scripts:
            hits = [l for l in p.read_text(encoding="utf-8").splitlines() if "#DEBHELPER#" in l]
            self.assertEqual(hits, ["#DEBHELPER#"], p.name)

    def test_upgrade_restarts_running_bridges(self):
        """Un pont lancé garde l'ancien code en mémoire : la mise à jour le redémarre."""
        text = (DEB / "ccs-serveur.postinst").read_text(encoding="utf-8")
        # deb-systemd-invoke : respecte policy-rc.d (lintian : maintainer-script-calls-systemctl)
        self.assertIn("deb-systemd-invoke try-restart 'ccs-bridge@*.service'", text)
        # depuis 1.18.0, les ponts se relancent seuls (chats rouverts) : plus de relance forcée
        self.assertIn('dpkg --compare-versions "$2" lt 1.18.0', text)

    def test_bridge_unit_lets_the_bridge_save_its_chats(self):
        """SIGTERM au pont seul : ses processus claude ne meurent pas avant qu'il enregistre."""
        text = (DEB / "ccs-serveur.ccs-bridge@.service").read_text(encoding="utf-8")
        self.assertIn("KillMode=mixed", text)

    def test_server_services_start_after_web_user_exists(self):
        text = (DEB / "ccs-serveur.postinst").read_text(encoding="utf-8")
        self.assertLess(text.index("adduser --system"), text.index("#DEBHELPER#"))


    def test_isolated_bridge_hides_other_users(self):
        text = (DEB / "ccs-serveur.ccs-bridge-isole@.service").read_text(encoding="utf-8")
        for line in ("User=%i", "ProtectProc=invisible", "PrivateTmp=yes", "ProtectHome=tmpfs",
                     "BindPaths=/home/%i", "Conflicts=ccs-bridge@%i.service", "KillMode=mixed",
                     "ExecStart=/usr/bin/claude-accounts bridge --socket /run/ccs/bridge/%i/bridge.sock"):
            self.assertIn(line, text.splitlines())
        self.assertIn("/var/www", text)
        normal = (DEB / "ccs-serveur.ccs-bridge@.service").read_text(encoding="utf-8")
        self.assertIn("Conflicts=ccs-bridge-isole@%i.service", normal.splitlines())
        self.assertIn("--name=ccs-bridge-isole@ --no-enable --no-start", (DEB / "rules").read_text())


if __name__ == "__main__":
    unittest.main()
