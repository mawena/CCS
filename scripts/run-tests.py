#!/usr/bin/env python3
"""Lance la suite de tests de CCS en parallèle (`make test`).

Chaque module de `tests/` tourne dans son propre processus (`python3 -m unittest
tests.test_x`) ; les modules graphiques, chacun sous son propre Xvfb (`xvfb-run -a`,
jamais le bureau réel). Le test de bout en bout (`tests/ccs_e2e.sh`) tourne à côté.
Les modules les plus longs partent en premier (durées gardées d'un passage à l'autre).

Pas de deuxième passage sur un arbre déjà testé : après une suite complète réussie,
l'empreinte de l'arbre de travail (fichiers suivis et non ignorés, modifications
comprises) est notée dans le tampon `tests-ok` du dossier git commun (partagé par les
worktrees). Si l'arbre n'a pas changé, la suite est sautée.

Variables :
  CCS_TEST_JOBS     nombre de modules lancés à la fois (défaut : moitié des cœurs)
  CCS_FORCE_TESTS=1 relance la suite même si l'arbre a déjà été testé

Arguments : des noms de modules (`test_core`, `tests/test_core.py`) pour n'en lancer
que quelques-uns (sans tampon) ; `--sans-e2e` pour sauter le test de bout en bout."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = ROOT / "tests"
E2E = "ccs_e2e.sh"
TIMEOUT = 900  # secondes par module
GARDER = 30  # empreintes gardées dans le tampon


def git(*args, env=None):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, env=env)
    return r.stdout.strip() if r.returncode == 0 else None


def tree_id():
    """Empreinte de l'arbre de travail tel qu'il est (sans toucher à l'index du dépôt)."""
    if git("rev-parse", "--is-inside-work-tree") != "true":
        return None
    with tempfile.TemporaryDirectory() as d:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(d, "index"))
        if git("add", "-A", ".", env=env) is None:
            return None
        return git("write-tree", env=env)


def state_dir():
    common = git("rev-parse", "--path-format=absolute", "--git-common-dir")
    return Path(common) if common else None


def read_lines(path):
    try:
        return path.read_text().split()
    except OSError:
        return []


def load_durations(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def is_gui(path):
    if path.name.endswith("_gui.py"):
        return True
    text = path.read_text(errors="replace")
    return "gui_ready" in text


def jobs():
    try:
        n = int(os.environ.get("CCS_TEST_JOBS", "0"))
    except ValueError:
        n = 0
    return n if n > 0 else max(1, len(os.sched_getaffinity(0)) // 2)


def command(name, xvfb):
    if name == E2E:
        return ["bash", str(TESTS / E2E)], dict(os.environ)
    env = dict(os.environ)
    # discover : un module sauté en entier (dépendance absente) compte comme sauté, pas comme un échec
    cmd = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", ".", "-p", f"{name}.py"]
    if xvfb and is_gui(TESTS / f"{name}.py"):
        env["CCS_GUI_TESTS"] = "1"
        cmd = [xvfb, "-a", *cmd]
    else:
        env.pop("CCS_GUI_TESTS", None)
    return cmd, env


def run(name, xvfb):
    cmd, env = command(name, xvfb)
    t0 = time.monotonic()
    try:
        r = subprocess.run(cmd, cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace", timeout=TIMEOUT)
        code, out = r.returncode, r.stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ""
        if isinstance(out, bytes):
            out = out.decode(errors="replace")
        code, out = -1, out + f"\nDÉLAI DÉPASSÉ ({TIMEOUT} s)\n"
    dt = time.monotonic() - t0
    m = re.findall(r"^Ran (\d+) tests?", out, re.M)
    skipped = sum(int(s) for s in re.findall(r"skipped=(\d+)", out))
    return name, code, out, dt, int(m[-1]) if m else 0, skipped


def normalize(arg):
    name = Path(arg).name
    return name[:-3] if name.endswith(".py") else name


def main(argv):
    e2e = "--sans-e2e" not in argv
    picked = [normalize(a) for a in argv if not a.startswith("--")]
    full = not picked and e2e
    names = picked or sorted(p.stem for p in TESTS.glob("test_*.py"))
    missing = [n for n in names if n != E2E and not (TESTS / f"{n}.py").exists()]
    if missing:
        print("Modules introuvables : " + ", ".join(missing), file=sys.stderr)
        return 2
    if e2e and not picked:
        names.append(E2E)

    sdir = state_dir()
    stamp = sdir / "tests-ok" if sdir else None
    tree = tree_id() if full else None
    if tree and stamp and os.environ.get("CCS_FORCE_TESTS") != "1" \
            and tree in read_lines(stamp):
        print(f"Tests déjà passés sur cet arbre ({tree[:12]}) : suite sautée "
              "(CCS_FORCE_TESTS=1 pour la relancer).")
        return 0

    xvfb = shutil.which("xvfb-run")
    if not xvfb:
        print("xvfb-run absent : tests graphiques sautés.")
    dpath = sdir / "tests-durees.json" if sdir else None
    durations = load_durations(dpath) if dpath else {}
    # Les plus longs d'abord ; l'e2e et les inconnus (sans durée) en tête aussi.
    names.sort(key=lambda n: -durations.get(n, 60.0))
    n_jobs = jobs()
    print(f"{len(names)} modules, {n_jobs} à la fois…", flush=True)

    t0 = time.monotonic()
    failed, total, skipped, done = [], 0, 0, 0
    with ThreadPoolExecutor(max_workers=n_jobs) as pool:
        futures = [pool.submit(run, n, xvfb) for n in names]
        for fut in as_completed(futures):
            name, code, out, dt, ran, sk = fut.result()
            done += 1
            total += ran
            skipped += sk
            durations[name] = round(dt, 2)
            if code != 0:
                failed.append(name)
                print(f"\n===== ÉCHEC : {name} ({dt:.1f} s) =====\n{out.rstrip()}\n",
                      flush=True)
            elif sys.stdout.isatty():
                print(f"\r{done}/{len(names)}", end="", flush=True)
    if sys.stdout.isatty():
        print("\r", end="")

    if dpath:
        try:
            dpath.write_text(json.dumps(durations, indent=0, sort_keys=True))
        except OSError:
            pass
    dt = time.monotonic() - t0
    bilan = f"{total} tests dans {len(names)} modules en {dt:.0f} s"
    if skipped:
        bilan += f" ({skipped} sautés)"
    if failed:
        print(f"ÉCHEC : {bilan} ; modules en échec : {', '.join(sorted(failed))}")
        return 1
    print(f"OK : {bilan}")
    if tree and stamp:
        # L'arbre a pu changer pendant la suite : ne noter que s'il est toujours le même.
        if tree_id() == tree:
            keep = [t for t in read_lines(stamp) if t != tree][-(GARDER - 1):]
            stamp.write_text("\n".join(keep + [tree]) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
