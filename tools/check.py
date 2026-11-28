# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Checks index.json against songs/ before a deploy (CI runs it): every listed file is there, the audio's size and SHA-256
match, each version is the hash of its files, nothing unlisted lies in songs/, and the json files read as the game reads
them (beats v1 with beats + downbeats, mouth v2 at 25 fps, lyrics lines with t < e).   python tools/check.py"""
import hashlib, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


idx = json.load(open(os.path.join(ROOT, "index.json"), encoding="utf-8"))
bad, listed, ids = [], set(), set()
for e in idx["songs"]:
    sid = e["id"]
    if sid in ids: bad.append(f"{sid}: listed twice")
    ids.add(sid)
    for k in ("ver", "title", "bpm", "duration", "base", "files", "bytes", "sha256"):
        if k not in e: bad.append(f"{sid}: no {k}")
    if e.get("base") != f"songs/{sid}/": bad.append(f"{sid}: base {e.get('base')}")
    files = e.get("files", {}); digests = {}
    for k, f in files.items():
        p = os.path.join(ROOT, "songs", sid, f); listed.add(os.path.normpath(p))
        if not os.path.exists(p): bad.append(f"{sid}: missing {f}"); continue
        if f != f"{sid}.{e['ver']}.{f.split('.', 2)[2]}": bad.append(f"{sid}: {f} does not carry version {e['ver']}")
        digests[k] = sha(p)
    if "audio" not in files: bad.append(f"{sid}: no audio"); continue
    a = os.path.join(ROOT, "songs", sid, files["audio"])
    if os.path.exists(a) and (os.path.getsize(a) != e["bytes"] or digests.get("audio") != e["sha256"]): bad.append(f"{sid}: audio size or sha256 differs")
    if len(digests) == len(files) and hashlib.sha256("".join(f"{k}:{digests[k]}" for k in sorted(digests)).encode()).hexdigest()[:8] != e["ver"]: bad.append(f"{sid}: version is not the hash of its files")
    rd = lambda k: json.load(open(os.path.join(ROOT, "songs", sid, files[k]), encoding="utf-8")) if k in files and os.path.exists(os.path.join(ROOT, "songs", sid, files[k])) else None
    b, m, l = rd("beats"), rd("mouth"), rd("lyrics")
    if b is not None and (b.get("version") != 1 or len(b.get("beats", [])) < 8 or not b.get("downbeats")): bad.append(f"{sid}: beats.json")
    if m is not None and (m.get("version") != 2 or m.get("fps") != 25 or len(m.get("open", [])) != len(m.get("pucker", []))): bad.append(f"{sid}: mouth.json")
    if l is not None and any(not (x["e"] > x["t"]) for x in l.get("lines", [])): bad.append(f"{sid}: lyrics.json line times")
    if e.get("instrumental") and (l is not None or m is not None): bad.append(f"{sid}: an instrumental with lyrics or mouth")
for d, _, fs in os.walk(os.path.join(ROOT, "songs")):
    for f in fs:
        if os.path.normpath(os.path.join(d, f)) not in listed: bad.append(f"unlisted file songs/{os.path.relpath(os.path.join(d, f), os.path.join(ROOT, 'songs'))}")
total = sum(e.get("totalBytes", 0) for e in idx["songs"])
print(f"{len(idx['songs'])} entries, {total / 1e6:.1f} MB")
if bad: print("\n".join(bad)); sys.exit(1)
print("index.json OK")
