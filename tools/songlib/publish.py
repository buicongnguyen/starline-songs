# © 2026 Bui Cong Nguyen · solluxlabs.com
"""The stage -> songs/<id>/<id>.<ver>.*, index.json, the README table and the recipes' history.

Only the staged songs are added or updated; the others in index.json stay. An updated song keeps its id and its place
in the catalog and gets a new version when any of its files changed (new names; the old files leave songs/ and stay in
git history). Everything is checked and prepared first; files are written only when every staged song passed (a bad
song stops the publish before songs/ or index.json change). Publishing the same stage twice changes nothing."""
import datetime, os, shutil

from . import catalog, config, files, lyrics, recipe

EXT, KINDS = catalog.EXT, catalog.KINDS


def _prepare(st, sid, fixes_db):
    """One staged song -> (entry, files to write {kind: src}, report). Writes only into the stage (a fixed lyrics copy)."""
    meta = files.read_json(os.path.join(st, sid + ".song.json"))
    have = {k: os.path.join(st, f"{sid}.{EXT[k]}") for k in KINDS if os.path.exists(os.path.join(st, f"{sid}.{EXT[k]}"))}
    if "audio" not in have: raise SystemExit(f"{sid}: no {sid}.m4a in the stage")
    if "beats" not in have: raise SystemExit(f"{sid}: no beats.json (songs.py beats)")
    if meta.get("instrumental") and ("lyrics" in have or "mouth" in have): raise SystemExit(f"{sid}: an instrumental with lyrics or mouth")
    beats = files.read_json(have["beats"])
    if meta.get("bpm") in (None, "beats"): meta["bpm"] = beats["bpm"]
    if meta.get("offset") in (None, "beats"): meta["offset"] = round(beats["downbeats"][0], 4)
    fixes, check, why = [], None, None
    if "lyrics" in have:
        lj = files.read_json(have["lyrics"])
        fixes, why = lyrics.apply_fixes(sid, lj, fixes_db)
        fixes += lyrics.fix_lines(lj, meta["duration"], sid)
        if fixes:
            fixed = os.path.join(st, f"{sid}.lyrics.fixed.json"); files.write_json(fixed, lj, compact=True); have["lyrics"] = fixed
        if "mouth" in have: check = lyrics.mouth_check(lj, files.read_json(have["mouth"]))
    if meta.get("sha256") and files.sha256(have["audio"]) != meta["sha256"]: raise SystemExit(f"{sid}: audio differs from the studio's sha256")
    digests = {k: files.sha256(p) for k, p in have.items()}
    ver = catalog.version(digests)
    names = {k: f"{sid}.{ver}.{EXT[k]}" for k in have}
    hum = meta.get("kind") == "hum"
    lu, tp = (meta["lufs"], meta["truePeakDb"]) if meta.get("lufs") is not None else _measure(have["audio"])
    e = dict(id=sid, ver=ver, kind=meta.get("kind", "song"), title=meta["title"], lang=meta.get("lang"), instrumental=meta["instrumental"],
             dance=False if hum else meta["bpm"] >= catalog.DANCE_BPM, mood=meta.get("mood"), style=None if hum else catalog.style_hint(meta),
             bpm=meta["bpm"], offset=meta["offset"], key=meta.get("key"), duration=meta["duration"],
             bars=meta.get("bars") or len(beats.get("downbeats") or []) or None,
             bytes=os.path.getsize(have["audio"]), totalBytes=sum(os.path.getsize(p) for p in have.values()),
             sha256=digests["audio"], lufs=round(lu, 2), truePeakDb=round(tp, 2), gainDb=catalog.gain_db(lu, tp),
             base=f"songs/{sid}/", files={k: names[k] for k in KINDS if k in names},
             loopStart=meta.get("loopStart"), loopEnd=meta.get("loopEnd"), variantOf=meta.get("variantOf"), supersedes=meta.get("supersedes"),
             singer=meta.get("singer"),   # whose song it is (Starline: 'night-star' = the Night Star's show sings it)
             description=meta.get("description"), lyricsNote=lyrics.note_with(meta.get("lyricsNote"), why), credit=config.CREDIT,
             licence=meta.get("licence"), source=meta.get("source"), origin=meta["origin"], master=meta.get("master"))
    e = {k: v for k, v in e.items() if v is not None}
    rep = dict(id=sid, ver=ver, lang=meta.get("lang"), bpm=meta["bpm"], mb=round(e["totalBytes"] / 1e6, 2), lufs=e["lufs"], truePeakDb=e["truePeakDb"], master=e.get("master"),
               fixes=fixes, mouthOnWords=check and check[0], lag=check and check[1], firstDownbeat=(beats.get("downbeats") or [None])[0],
               catalogOffset=meta["offset"], beatsBpm=beats.get("bpm"), confidence=beats.get("confidence"))
    return e, {names[k]: p for k, p in have.items()}, rep


def _measure(p):
    from . import audio
    return audio.measure_file(p)


def _history(sid, e, date):
    """The recipe's history gets the published version (once)."""
    if not recipe.exists(sid): return False
    r = recipe.load(sid); h = r.setdefault("history", [])
    if h and h[-1].get("ver") == e["ver"]: return False
    h.append({k: v for k, v in dict(ver=e["ver"], date=date, preset=e.get("master"), sha256=e["sha256"], lufs=e["lufs"], truePeakDb=e["truePeakDb"]).items() if v is not None})
    if e.get("master"): r.setdefault("master", {})["preset"] = e["master"]
    recipe.save(r)
    return True


def publish(stage=config.STAGE, remove=(), date=None):
    st = os.path.abspath(stage); op = os.path.join(st, "order.json")
    order = files.read_json(op) if os.path.exists(op) else sorted(f[:-len(".song.json")] for f in os.listdir(st) if f.endswith(".song.json"))
    both = set(order) & set(remove)
    if both: raise SystemExit(f"staged and removed at once: {sorted(both)}")
    old = catalog.read()
    place = {e["id"]: i for i, e in enumerate(old)}
    place.update({sid: len(old) + i for i, sid in enumerate(order) if sid not in place})
    fixes_db = lyrics.load_fixes()
    prepared = [_prepare(st, sid, fixes_db) for sid in order]   # (phase 1: everything checked; nothing written in the repo yet)
    # phase 2: the files, then the catalog
    for sid in remove:
        d = os.path.join(config.SONGS, sid)
        if os.path.isdir(d): shutil.rmtree(d)
    for e, out, _ in prepared:
        d = os.path.join(config.SONGS, e["id"]); os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):   # an older version's files go (the catalog names only the current one)
            if f not in out: os.remove(os.path.join(d, f))
        for name, src in out.items():
            dst = os.path.join(d, name)
            if not (os.path.exists(dst) and files.sha256(dst) == files.sha256(src)): shutil.copyfile(src, dst)
    staged = {e["id"]: e for e, _, _ in prepared}
    entries = [staged.get(x["id"], x) for x in old if x["id"] not in remove] + [e for e in staged.values() if e["id"] not in place or place[e["id"]] >= len(old)]
    entries = catalog.order(entries, place)
    catalog.write(entries)
    catalog.readme_table(entries)
    date = date or datetime.date.today().isoformat()
    hist = [e["id"] for e, _, _ in prepared if _history(e["id"], e, date)]
    report = [r for _, _, r in prepared]
    files.write_json(os.path.join(st, "publish-report.json"), report)
    return dict(entries=len(entries), mb=round(sum(e["totalBytes"] for e in entries) / 1e6, 1), report=report, historyAdded=hist)
