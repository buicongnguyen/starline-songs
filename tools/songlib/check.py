# © 2026 Bui Cong Nguyen · solluxlabs.com
"""index.json against songs/ and recipes/ (CI runs it before a deploy: standard library only).

  files     every listed file is there and carries the song's version; nothing unlisted lies in songs/; the audio's size
            and sha256 match; the version is the hash of the song's files; totalBytes is their sum
  formats   beats v1 (beats + downbeats, rising, inside the song), mouth v2 at 25 fps (open / pucker the same length, about
            as long as the song), lyrics lines with t < e, words in order inside their line, lines inside the song; an
            instrumental without lyrics or mouth
  levels    lufs / truePeakDb present; a Starline song (one with a master preset) at -16 LUFS +-0.5 and under the true-peak
            limit (0.05 dB of measuring slack)
  recipes   every song has recipes/<id>.json of its kind, and the recipe's last published version is the catalog's
  site      the player page: its files are there, so are the manifest's icons, every file in sw.js's SHELL list and every
            local href / src of index.html, and the Pages workflow copies them all (site(), run by main)"""
import hashlib, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def rd(p):
    with open(p, encoding="utf-8") as f: return json.load(f)


def check(root=ROOT):
    idx = rd(os.path.join(root, "index.json")); pipe = rd(os.path.join(root, "tools", "pipeline.json"))
    L = pipe["loudness"]; bad, listed, ids = [], set(), set()
    for e in idx["songs"]:
        sid = e.get("id", "?")
        if sid in ids: bad.append(f"{sid}: listed twice")
        ids.add(sid)
        for k in ("ver", "title", "bpm", "duration", "base", "files", "bytes", "sha256", "lufs", "truePeakDb", "gainDb"):
            if k not in e: bad.append(f"{sid}: no {k}")
        if e.get("base") != f"songs/{sid}/": bad.append(f"{sid}: base {e.get('base')}")
        files = e.get("files", {}); digests = {}; size = 0
        for k, f in files.items():
            p = os.path.join(root, "songs", sid, f); listed.add(os.path.normpath(p))
            if not os.path.exists(p): bad.append(f"{sid}: missing {f}"); continue
            if f.count(".") < 2 or f != f"{sid}.{e.get('ver')}.{f.split('.', 2)[2]}": bad.append(f"{sid}: {f} does not carry version {e.get('ver')}")
            digests[k] = sha(p); size += os.path.getsize(p)
        if "audio" not in files: bad.append(f"{sid}: no audio"); continue
        a = os.path.join(root, "songs", sid, files["audio"])
        if os.path.exists(a) and (os.path.getsize(a) != e.get("bytes") or digests.get("audio") != e.get("sha256")): bad.append(f"{sid}: audio size or sha256 differs")
        if len(digests) == len(files):
            if hashlib.sha256("".join(f"{k}:{digests[k]}" for k in sorted(digests)).encode()).hexdigest()[:8] != e.get("ver"): bad.append(f"{sid}: version is not the hash of its files")
            if e.get("totalBytes") != size: bad.append(f"{sid}: totalBytes {e.get('totalBytes')} is not the files' {size}")
        dur = float(e.get("duration") or 0)
        js = lambda k: rd(os.path.join(root, "songs", sid, files[k])) if k in files and os.path.exists(os.path.join(root, "songs", sid, files[k])) else None
        b, m, l = js("beats"), js("mouth"), js("lyrics")
        if b is not None:
            bt = b.get("beats", [])
            if b.get("version") != 1 or len(bt) < 8 or not b.get("downbeats"): bad.append(f"{sid}: beats.json")
            elif any(y <= x for x, y in zip(bt, bt[1:])) or bt[0] < -0.05 or bt[-1] > dur + 1: bad.append(f"{sid}: beats not rising inside the song")
        if m is not None:
            if m.get("version") != 2 or m.get("fps") != 25 or len(m.get("open", [])) != len(m.get("pucker", [])): bad.append(f"{sid}: mouth.json")
            elif e.get("kind", "song") == "song" and abs(len(m["open"]) / 25 - dur) > 3: bad.append(f"{sid}: mouth.json is {len(m['open']) / 25:.1f} s, the song {dur:.1f} s")
        if l is not None:
            for i, x in enumerate(l.get("lines", [])):
                if not (x["e"] > x["t"]): bad.append(f"{sid}: lyrics line {i} times"); continue
                if x["t"] < 0 or x["e"] > dur + 0.01: bad.append(f"{sid}: lyrics line {i} outside the song")
                W = [w for w in x.get("words") or [] if str(w.get("w", "")).strip()]
                if any(w2["t"] < w1["t"] for w1, w2 in zip(W, W[1:])) or any(w["e"] < w["t"] or w["t"] < x["t"] - 0.06 or w["e"] > x["e"] + 0.06 for w in W):
                    bad.append(f"{sid}: lyrics line {i} words out of order or outside their line")
        if e.get("instrumental") and (l is not None or m is not None): bad.append(f"{sid}: an instrumental with lyrics or mouth")
        if e.get("master") and e.get("kind", "song") == "song":
            if abs(e.get("lufs", 0) - L["targetLufs"]) > 0.5: bad.append(f"{sid}: {e.get('lufs')} LUFS, not {L['targetLufs']}")
            if e.get("truePeakDb", 0) > L["maxTruePeakDb"] + 0.05: bad.append(f"{sid}: true peak {e.get('truePeakDb')} dBTP over {L['maxTruePeakDb']}")
            if e["master"] not in pipe["presets"]: bad.append(f"{sid}: unknown master preset {e['master']}")
        rp = os.path.join(root, "recipes", sid + ".json")
        if not os.path.exists(rp): bad.append(f"{sid}: no recipes/{sid}.json")
        else:
            r = rd(rp); h = r.get("history") or []
            if r.get("id") != sid: bad.append(f"recipes/{sid}.json: id {r.get('id')}")
            if not h or h[-1].get("ver") != e.get("ver"): bad.append(f"{sid}: recipe's last version {h[-1].get('ver') if h else None} is not the catalog's {e.get('ver')}")
            if r.get("kind") == "song" and not (r.get("source") or {}).get("sha256"): bad.append(f"recipes/{sid}.json: no source sha256")
    for d, _, fs in os.walk(os.path.join(root, "songs")):
        for f in fs:
            if os.path.normpath(os.path.join(d, f)) not in listed: bad.append(f"unlisted file songs/{os.path.relpath(os.path.join(d, f), os.path.join(root, 'songs'))}")
    rdir = os.path.join(root, "recipes")
    for f in sorted(os.listdir(rdir)) if os.path.isdir(rdir) else []:
        if f.endswith(".json") and f[:-5] not in ids: bad.append(f"recipes/{f}: no such song in index.json")
    return idx, bad


SITE = ("index.html", "manifest.webmanifest", "sw.js", "player/app.js", "player/style.css")


def site(root=ROOT):
    """The player page's files (see the module docstring); [] when all is well."""
    bad, need = [], set(SITE)
    for f in SITE:
        if not os.path.isfile(os.path.join(root, f)): bad.append(f"site: no {f}")
    mp = os.path.join(root, "manifest.webmanifest")
    if os.path.isfile(mp):
        try:
            need |= {i["src"] for i in rd(mp).get("icons", [])}
        except (ValueError, KeyError, TypeError, AttributeError):
            bad.append("site: manifest.webmanifest is not a valid manifest")
    sp = os.path.join(root, "sw.js")
    if os.path.isfile(sp):
        with open(sp, encoding="utf-8") as f: m = re.search(r"const SHELL = \[(.*?)\];", f.read(), re.S)
        if not m: bad.append("site: sw.js has no SHELL list")
        else: need |= {p for p in re.findall(r"'([^']*)'", m.group(1)) if p != "./"}
    hp = os.path.join(root, "index.html")
    if os.path.isfile(hp):
        with open(hp, encoding="utf-8") as f: need |= set(re.findall(r'(?:href|src)="([^"#?:]+)"', f.read()))
    for p in sorted(need - set(SITE)):
        if not os.path.isfile(os.path.join(root, p)): bad.append(f"site: {p} is referenced but missing")
    wp = os.path.join(root, ".github", "workflows", "pages.yml")
    if os.path.isfile(wp):
        with open(wp, encoding="utf-8") as f: m = re.search(r"cp -r (.+?) _site/", f.read())
        copied = set(m.group(1).split()) if m else set()
        for top in sorted({p.split("/")[0] for p in need}):
            if top not in copied: bad.append(f"site: the Pages workflow does not copy {top}")
    return bad


def main():
    idx, bad = check()
    bad += site()
    total = sum(e.get("totalBytes", 0) for e in idx["songs"])
    print(f"{len(idx['songs'])} entries, {total / 1e6:.1f} MB")
    if bad: print("\n".join(bad)); sys.exit(1)
    print("index.json OK, player files OK")
