"""Archive and page for the ParagliderSim flight-test reports.

Commands (stdlib only):
    python tools/flighttest_portal.py publish <ParagliderSim/out/flighttest/label>   import the lots described by the
                                                               <lot>.manifest.json files the tests wrote (the usual way)
        --descrizione "<testo>"   REQUIRED: what is being tried in this run, in the pilot's words (what changed in the
                                  engine, what it is compared with, what to look at). Shown on the page with the version.
    python tools/flighttest_portal.py descrivi <commit> "<testo>"   set that description on runs already published
    python tools/flighttest_portal.py import <spec.json>      add the runs described by an import spec to archivio/
    python tools/flighttest_portal.py build                    apply retention, rewrite archivio/indice.json
    python tools/flighttest_portal.py tappa <manovra> <versione> "<nome>"   name a version (kept forever)
    python tools/flighttest_portal.py serve [--port 8780]      serve the page on 127.0.0.1

An import spec (see import/*.json) says where the raw CSV + mesh files are, which engine version produced them and,
for every manoeuvre of the catalogue, a regular expression that picks its files and extracts the pass parameters from
the file name. Later the ParagliderSim test harness will write the same information as a manifest next to the CSVs.

What goes into the archive for one pass:
- <pass>.json.gz: the time series at 25 Hz (columns as lists, phases as runs);
- <pass>.mesh.gz: the cloth mesh, format FTM2 (see write_mesh), coordinates quantized to 5 mm, frames delta-coded;
- its metrics (MISURE) in the version's manifest.json, which is kept forever even when the data files are pruned.
"""
import argparse
import csv
import datetime
import glob
import gzip

import json
import math
import os
import re
import shutil
import struct

import sys
from array import array

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARCH = os.path.join(ROOT, "archivio")
HZ = 25.0
MESH_Q_MM = 5
KEEP_LAST = 3
# Size limit of the runs of the whole archive, in MB. Above it the oldest runs are deleted, measures included.
# FLIGHTTEST_ARCHIVIO_MAX_MB overrides it for one command.
MAX_DATA_MB = 400

COLS = ["cmdBrakeL", "cmdBrakeR", "cmdWs", "cmdSb", "rollDeg", "pitchDeg", "headingDeg", "rollRate", "pitchRate", "yawRate",
        "tasKmh", "vz", "loadG", "stallL", "stallR", "collapseMax", "clothCollapseL", "clothCollapseR",
        "brakeL", "brakeR", "handL", "handR", "brakeEngL", "brakeEngR", "instrColL", "instrColR"] + ["span%d" % i for i in range(10)]

# Metric key -> (Italian label, unit). Computed after the trim phase.
MISURE = {
    "pitchSwing": ("Escursione beccheggio (da dietro a davanti)", "°"),
    "pitchMax": ("Vela più arretrata", "°"),
    "pitchMin": ("Vela più avanzata", "°"),
    "gammaMax": ("Direzione di volo max (sale)", "°"),
    "gammaMin": ("Direzione di volo min (picchiata)", "°"),
    "altGain": ("Quota guadagnata max", "m"),
    "tasMin": ("TAS min", "km/h"),
    "tasMax": ("TAS max", "km/h"),
    "vzMin": ("Vz min (caduta)", "m/s"),
    "gMin": ("G min", "G"),
    "gMax": ("G max", "G"),
    "stallMax": ("Stallo max", ""),
    "rollMax": ("Rollio max (assoluto)", "°"),
    "headingAbs": ("Rotta girata (assoluta)", "°"),
    "collapseMax": ("Chiusura max", ""),
}


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) or math.isinf(x) else x


def read_csv(path):
    with open(path, encoding="utf-8") as f:
        first = f.readline()
        desc = first[2:].strip() if first.startswith("#") else ""
        if not first.startswith("#"):
            f.seek(0)
        rows = list(csv.DictReader(f))
    return desc, rows


def series(rows):
    """Decimate to HZ, return (data dict, metrics dict)."""
    step = 1.0 / HZ
    out = {"t": [], "gammaDeg": []}
    for c in COLS:
        out[c] = []
    phases = []
    last = -1e9
    for r in rows:
        t = num(r.get("t"))
        if t is None or t - last < step - 1e-6:
            continue
        last = t
        out["t"].append(round(t, 3))
        ph = r.get("phase", "")
        if not phases or phases[-1][0] != ph:
            phases.append([ph, len(out["t"]) - 1])
        for c in COLS:
            v = num(r.get(c)) if r.get(c, "") != "" else None
            out[c].append(None if v is None else round(v, 3))
        vz, tas = num(r.get("vz")), num(r.get("tasKmh"))
        out["gammaDeg"].append(round(math.degrees(math.asin(max(-1.0, min(1.0, vz / (tas / 3.6))))), 2)
                               if vz is not None and tas is not None and tas > 3.6 else None)
    for c in list(out):
        if c != "t" and all(v is None for v in out[c]):
            del out[c]
    t0 = out["t"][0]
    for ph, i in phases:
        if ph != "trim":
            t0 = out["t"][i]
            break
    out["phases"] = phases
    out["t0"] = t0
    return out, metrics(rows, t0)


def metrics(rows, t0):
    m = {}
    acc = {k: [] for k in ("pitchDeg", "tasKmh", "vz", "loadG", "rollDeg", "collapseMax", "stall", "gamma")}
    alt, alt_max, last_t = 0.0, 0.0, None
    head, head_prev = 0.0, None
    head_abs = 0.0
    for r in rows:
        t = num(r.get("t"))
        if t is None or t < t0:
            continue
        for k in ("pitchDeg", "tasKmh", "vz", "loadG", "rollDeg", "collapseMax"):
            v = num(r.get(k))
            if v is not None:
                acc[k].append(v)
        s = [num(r.get(k)) for k in ("stallL", "stallR")]
        s = [x for x in s if x is not None]
        if s:
            acc["stall"].append(max(s))
        vz, tas = num(r.get("vz")), num(r.get("tasKmh"))
        if vz is not None and tas is not None and tas > 3.6:
            acc["gamma"].append(math.degrees(math.asin(max(-1.0, min(1.0, vz / (tas / 3.6))))))
        if vz is not None and last_t is not None:
            alt += vz * (t - last_t)
            alt_max = max(alt_max, alt)
        last_t = t
        h = num(r.get("headingDeg"))
        if h is not None:
            if head_prev is not None:
                head += ((h - head_prev + 540) % 360) - 180
                head_abs = max(head_abs, abs(head))
            head_prev = h
    if acc["pitchDeg"]:
        m["pitchMax"], m["pitchMin"] = max(acc["pitchDeg"]), min(acc["pitchDeg"])
        m["pitchSwing"] = m["pitchMax"] - m["pitchMin"]
    if acc["gamma"]:
        m["gammaMax"], m["gammaMin"] = max(acc["gamma"]), min(acc["gamma"])
    m["altGain"] = alt_max
    if acc["tasKmh"]:
        m["tasMin"], m["tasMax"] = min(acc["tasKmh"]), max(acc["tasKmh"])
    if acc["vz"]:
        m["vzMin"] = min(acc["vz"])
    if acc["loadG"]:
        m["gMin"], m["gMax"] = min(acc["loadG"]), max(acc["loadG"])
    if acc["stall"]:
        m["stallMax"] = max(acc["stall"])
    if acc["rollDeg"]:
        m["rollMax"] = max(abs(v) for v in acc["rollDeg"])
    if head_prev is not None:
        m["headingAbs"] = head_abs
    if acc["collapseMax"]:
        m["collapseMax"] = max(acc["collapseMax"])
    return {k: round(v, 3) for k, v in m.items()}


def write_mesh(src, dst):
    """FTM1 (int16 mm, absolute) -> FTM2: 'FTM2', n, ni, nf, q_mm (int32); tri int32[ni]; times float32[nf];
    then nf frames of int16[n*3]: the first in units of q_mm, the next ones as the difference from the previous frame."""
    b = open(src, "rb").read()
    if b[:4] != b"FTM1":
        raise ValueError("not FTM1: " + src)
    n, ni, nf = struct.unpack("<iii", b[4:16])
    o = 16 + ni * 4
    tri = b[16:o]
    times, out, prev = array("f"), bytearray(), None
    for _ in range(nf):
        times.append(struct.unpack("<f", b[o:o + 4])[0])
        o += 4
        cur = array("h", b[o:o + n * 6])
        o += n * 6
        q = array("h", (int(round(v / MESH_Q_MM)) for v in cur))
        d = q if prev is None else array("h", (a - p for a, p in zip(q, prev)))
        prev = q
        out += d.tobytes()
    with gzip.open(dst, "wb", 9) as f:
        f.write(b"FTM2" + struct.pack("<iiii", n, ni, nf, MESH_Q_MM) + tri + times.tobytes() + bytes(out))


def write_json_gz(obj, path):
    with gzip.open(path, "wb", 9) as f:
        f.write(json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def load_catalog():
    with open(os.path.join(ROOT, "catalogo.json"), encoding="utf-8") as f:
        return json.load(f)


def cmd_import(spec_path):
    with open(spec_path, encoding="utf-8") as f:
        import_spec(json.load(f))


def import_spec(spec):
    """spec: {sorgente, versione, manovre: [{id, parametri, rapporti, and either file (regex with named groups
    on the CSV name) or passate ([{file: CSV name without extension, param: {...}}]), optional lotto}]}."""
    cat = {m["id"]: m for m in load_catalog()["manovre"]}
    src = spec["sorgente"]
    for man in spec["manovre"]:
        ver = dict(man.get("versione") or spec["versione"])
        if man["id"] not in cat:
            sys.exit("manovra non nel catalogo: " + man["id"])
        lot = man.get("lotto")
        if lot and lot != man["id"]:
            ver["lotto"] = lot
        vid = ver["data"] + "_" + ver["commit"] + (("_" + ver["suffisso"]) if ver.get("suffisso") else "") + (("_" + lot) if lot and lot != man["id"] else "")
        vdir = os.path.join(ARCH, man["id"], vid)
        if os.path.isdir(vdir):
            shutil.rmtree(vdir)
        os.makedirs(os.path.join(vdir, "passate"))
        if "passate" in man:
            todo = [(os.path.join(src, p["file"] + ".csv"), p["param"]) for p in man["passate"]]
        else:
            rx = re.compile(man["file"])
            todo = []
            for path in sorted(glob.glob(os.path.join(src, "*.csv"))):
                mm = rx.match(os.path.splitext(os.path.basename(path))[0])
                if mm:
                    todo.append((path, {k: (v or "") for k, v in mm.groupdict().items()}))
        passes, config = [], ""
        for path, params in todo:
            if not os.path.exists(path):
                print("manca " + path)
                continue
            stem = os.path.splitext(os.path.basename(path))[0]
            pid = re.sub(r"[^a-z0-9]+", "-", "_".join(f"{k}-{v}" for k, v in params.items() if v).lower()).strip("-") or "base"
            desc, rows = read_csv(path)
            if not rows:
                continue
            config = config or desc
            data, mets = series(rows)
            write_json_gz(data, os.path.join(vdir, "passate", pid + ".json.gz"))
            p = {"id": pid, "file": stem, "param": params, "misure": mets, "config": desc,
                 "durata": round(data["t"][-1] - data["t0"], 2), "dati": "passate/" + pid + ".json.gz"}
            mesh = os.path.splitext(path)[0] + ".mesh"
            if os.path.exists(mesh):
                write_mesh(mesh, os.path.join(vdir, "passate", pid + ".mesh.gz"))
                p["mesh"] = "passate/" + pid + ".mesh.gz"
            passes.append(p)
        reports = {}
        for name in man.get("rapporti", []):
            with open(os.path.join(src, name), encoding="utf-8") as f:
                reports[os.path.splitext(name)[0]] = f.read()
        manifest = {"manovra": man["id"], "id": vid, "versione": ver, "config": config,
                    "parametri": man["parametri"], "passate": passes, "rapporti": reports, "dati": True,
                    "importato": datetime.datetime.now().isoformat(timespec="seconds")}
        with open(os.path.join(vdir, "manifest.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=1)
        size = sum(os.path.getsize(p) for p in glob.glob(os.path.join(vdir, "**", "*"), recursive=True) if os.path.isfile(p))
        print("%s/%s: %d passate, %.1f MB" % (man["id"], vid, len(passes), size / 1e6))
    cmd_build()


def find_sim_repo(start):
    d = os.path.abspath(start)
    while d and os.path.dirname(d) != d:
        if os.path.exists(os.path.join(d, "data", "flighttest", "catalogo-manovre.json")):
            return d
        d = os.path.dirname(d)
    return None


def cmd_publish(folder, descrizione):
    """Reads the <lot>.manifest.json files written by the ParagliderSim tests in an out/flighttest/<label> folder,
    refreshes the catalogue copy from that ParagliderSim checkout, and imports every lot."""
    folder = os.path.abspath(folder)
    found = sorted(glob.glob(os.path.join(folder, "*.manifest.json")))
    if not found:
        sys.exit("nessun *.manifest.json in " + folder)
    sim = find_sim_repo(folder)
    if sim:
        shutil.copyfile(os.path.join(sim, "data", "flighttest", "catalogo-manovre.json"), os.path.join(ROOT, "catalogo.json"))
        print("catalogo aggiornato da " + sim)
    for path in found:
        with open(path, encoding="utf-8") as f:
            m = json.load(f)
        m["versione"]["descrizione"] = descrizione
        print("== " + os.path.basename(path))
        import_spec({"sorgente": folder, "versione": m["versione"],
                     "manovre": [{"id": m["manovra"], "lotto": m.get("lotto"), "parametri": m["parametri"],
                                  "passate": m["passate"], "rapporti": m.get("rapporti", [])}]})


def manifests():
    for path in sorted(glob.glob(os.path.join(ARCH, "*", "*", "manifest.json"))):
        with open(path, encoding="utf-8") as f:
            yield path, json.load(f)


def run_time(m):
    """Time of day (HH:MM) of the run: written by the test since 2026-12-13; for older lots the import time,
    when the import happened on the day of the run (the publish follows the run closely). None if unknown."""
    v, imp = m["versione"], m.get("importato") or ""
    return v.get("ora") or (imp[11:16] if imp[:10] == v["data"] else None)


def data_bytes(path):
    total = 0
    for base, _, files in os.walk(os.path.join(os.path.dirname(path), "passate")):
        total += sum(os.path.getsize(os.path.join(base, f)) for f in files)
    return total


def drop_data(path, m):
    """Removes the data files of one run and keeps its manifest with the measures."""
    shutil.rmtree(os.path.join(os.path.dirname(path), "passate"), ignore_errors=True)
    m["dati"] = False
    for p in m["passate"]:
        p.pop("dati", None)
        p.pop("mesh", None)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)


def dir_bytes(folder):
    total = 0
    for base, _, files in os.walk(folder):
        total += sum(os.path.getsize(os.path.join(base, f)) for f in files)
    return total


def enforce_size_limit(by_man):
    """Above MAX_DATA_MB the oldest runs of the whole archive are deleted, measures included, oldest first.
    Never deleted: named milestones and the newest engine version of each manoeuvre (every lot of that version)."""
    limit = float(os.environ.get("FLIGHTTEST_ARCHIVIO_MAX_MB") or MAX_DATA_MB) * 1024 * 1024
    order = lambda m: (m["versione"]["data"], run_time(m) or "", m.get("importato") or "", m["id"])
    runs, protected = [], set()
    for man, items in by_man.items():
        if items:
            newest = max(items, key=lambda pm: order(pm[1]))[1]["versione"]["commit"]
            protected |= {pm[0] for pm in items if pm[1]["versione"]["commit"] == newest}
        protected |= {pm[0] for pm in items if pm[1]["versione"].get("tappa")}
        runs += [(order(m), path, m, man) for path, m in items]
    sizes = {path: dir_bytes(os.path.dirname(path)) for _, path, _, _ in runs}
    total = sum(sizes.values())
    for _, path, m, man in sorted(runs, key=lambda r: r[0]):
        if total <= limit:
            break
        if path in protected:
            continue
        shutil.rmtree(os.path.dirname(path), ignore_errors=True)
        total -= sizes[path]
        print("esecuzione eliminata per il limite di %d MB: %s/%s" % (limit / 1048576, man, m["id"]))
    print("archivio: %.0f MB (limite %d MB)" % (total / 1048576, limit / 1048576))
    if total > limit:
        print("ATTENZIONE: sopra il limite anche dopo la pulizia: restano solo le versioni più recenti e le tappe")


def cmd_build():
    by_man = {}
    for path, m in manifests():
        by_man.setdefault(m["manovra"], []).append((path, m))
    # Retention: data files only for the last KEEP_LAST engine versions, named milestones and the first Hybrid version.
    for man, items in by_man.items():
        items.sort(key=lambda pm: (pm[1]["versione"]["data"], run_time(pm[1]) or "", pm[1].get("importato") or "", pm[1]["id"]))
        hybrid = [pm for pm in items if "engine=Hybrid" in (pm[1].get("config") or "")]
        # "Last versions" means engine versions, not runs: one version can publish several lots of the same manoeuvre.
        recent = []
        for pm in reversed(items):
            c = pm[1]["versione"]["commit"]
            if c not in recent:
                recent.append(c)
        recent = set(recent[:KEEP_LAST])
        keep = {pm[0] for pm in items if pm[1]["versione"]["commit"] in recent} | {pm[0] for pm in items if pm[1]["versione"].get("tappa")}
        if hybrid:
            keep.add(hybrid[0][0])
        for path, m in items:
            if path in keep or not m.get("dati"):
                continue
            drop_data(path, m)
            print("dati tolti (restano le misure): %s/%s" % (man, m["id"]))
    enforce_size_limit(by_man)
    index = {"catalogo": load_catalog(), "misure": {k: {"label": l, "unit": u} for k, (l, u) in MISURE.items()},
             "esecuzioni": [], "generato": datetime.datetime.now().isoformat(timespec="seconds")}
    for path, m in manifests():
        rel = os.path.relpath(os.path.dirname(path), ROOT).replace(os.sep, "/")
        m["cartella"] = rel
        if run_time(m):
            m["versione"]["ora"] = run_time(m)
        index["esecuzioni"].append(m)
    with open(os.path.join(ARCH, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
    print("indice: %d esecuzioni" % len(index["esecuzioni"]))


def cmd_descrivi(commit, text):
    n = 0
    for path, m in manifests():
        if m["versione"].get("commit") == commit:
            m["versione"]["descrizione"] = text
            with open(path, "w", encoding="utf-8") as f:
                json.dump(m, f, ensure_ascii=False, indent=1)
            n += 1
    if not n:
        sys.exit("nessuna esecuzione pubblicata con commit " + commit)
    print("descrizione scritta su %d esecuzioni" % n)
    cmd_build()


def cmd_tappa(man, vid, name):
    path = os.path.join(ARCH, man, vid, "manifest.json")
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    m["versione"]["tappa"] = name
    with open(path, "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=1)
    cmd_build()


def cmd_serve(port):
    import functools
    import http.server
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=ROOT)
    print("Pagina su http://127.0.0.1:%d/ (Ctrl+C per fermare)" % port)
    http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("import"); s.add_argument("spec")
    s = sub.add_parser("publish"); s.add_argument("cartella")
    s.add_argument("--descrizione", required=True, help="che cosa si sta provando in questo lancio, in parole da pilota")
    s = sub.add_parser("descrivi"); s.add_argument("commit"); s.add_argument("testo")
    sub.add_parser("build")
    s = sub.add_parser("tappa"); s.add_argument("manovra"); s.add_argument("versione"); s.add_argument("nome")
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8780)
    a = ap.parse_args()
    if a.cmd == "import":
        cmd_import(a.spec)
    elif a.cmd == "publish":
        if len(a.descrizione.strip()) < 20:
            sys.exit("descrizione troppo corta: racconta che cosa si sta provando")
        cmd_publish(a.cartella, a.descrizione.strip())
    elif a.cmd == "descrivi":
        cmd_descrivi(a.commit, a.testo.strip())
    elif a.cmd == "build":
        cmd_build()
    elif a.cmd == "tappa":
        cmd_tappa(a.manovra, a.versione, a.nome)
    else:
        cmd_serve(a.port)


if __name__ == "__main__":
    sys.exit(main())
