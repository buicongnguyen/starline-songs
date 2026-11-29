# © 2026 Bui Cong Nguyen · solluxlabs.com
"""A recipe -> the stage folder (default .tools/stage, ignored): <id>.m4a, its timing files, <id>.song.json (the catalog
fields publish needs), <id>.build.json (what was done and measured) and order.json (the ids staged, in order).

  song    the lossless master (recipe source, or the take + joins) -> the preset -> ONE AAC encode; the timing files
          from the recipe (or the published version's: a re-master keeps the clock, checked by timing.compare)
  studio  the Avatar Studio's file copied byte for byte (sha256 checked), its timing files from the published version
  hum     Kotone's loop encoded from its take (loop settings in the recipe), its .ogg / beats / mouth from the published
          version"""
import os, shutil

from . import catalog, config, files, recipe

EXT = catalog.EXT


def published(sid):
    """The catalog entry of a song and its files' paths in songs/ ({} when it is not published)."""
    e = next((x for x in catalog.read() if x["id"] == sid), None)
    if not e: return None, {}
    return e, {k: os.path.join(config.SONGS, sid, f) for k, f in e["files"].items()}


def _timing(r, stage, sid, pub_files, kinds=("beats", "lyrics", "mouth", "stage", "ogg")):
    t = r.get("timing") or {"from": "published"}; got = []
    for k in kinds:
        dst = os.path.join(stage, f"{sid}.{EXT[k]}")
        if os.path.exists(dst): os.remove(dst)   # (nothing stale from an earlier build in this stage)
        if t.get("from") == "published":
            if k in pub_files: shutil.copyfile(pub_files[k], dst); got.append(k)
        elif t.get(k):
            src = files.check_ref(t[k], f"{sid} {k}")
            if k in ("lyrics", "mouth"):   # (the id fields name this song: a take's files carry its label)
                d = files.read_json(src); d["id" if k == "lyrics" else "song"] = sid; files.write_json(dst, d, compact=True)
            else: shutil.copyfile(src, dst)
            got.append(k)
    if t.get("from") == "published" and not pub_files: raise SystemExit(f"{sid}: timing 'from published' but the song is not published yet")
    return got


def _order(stage, sid):
    p = os.path.join(stage, "order.json"); o = files.read_json(p) if os.path.exists(p) else []
    if sid not in o: o.append(sid)
    files.write_json(p, o)


def build(sid, stage=config.STAGE, preset=None, from_parts=False, allow_timing_change=False):
    """Stage one song from its recipe. preset: another tools/pipeline.json preset than the recipe's (an A/B or a
    re-master; publish then records it in the recipe). -> the build report."""
    from . import audio, encode, timing
    r = recipe.load(sid); os.makedirs(stage, exist_ok=True)
    m4a = os.path.join(stage, f"{sid}.m4a"); kind = r.get("kind", "song")
    entry, pub = published(sid)
    meta = dict(r.get("meta") or {}, id=sid)
    rep = dict(id=sid, kind=kind)
    if kind == "studio":
        src = config.resolve("{studio}/" + r["studio"]["file"])
        if not os.path.exists(src) and "audio" in pub and files.sha256(pub["audio"]) == r["studio"]["sha256"]: src = pub["audio"]   # (the same bytes)
        if files.sha256(src) != r["studio"]["sha256"]: raise SystemExit(f"{sid}: {src} does not match the studio's sha256")
        shutil.copyfile(src, m4a); meta["sha256"] = r["studio"]["sha256"]; rep["copied"] = config.unresolve(src)
    elif kind == "hum":
        lp = r["loop"]; x, sr, how = recipe.lossless(r)
        rep.update(encode.encode_loop(x, sr, m4a, lp["start"], lp["length"], pad=lp.get("pad", 0.25), xf=lp.get("xf", 0.06), comment=r["encode"]["comment"]))
        meta.update(loopStart=rep["loopStart"], loopEnd=rep["loopEnd"], duration=round(rep["loopEnd"] + lp.get("pad", 0.25), 6), master="raw")
    else:
        x, sr, how = recipe.lossless(r, from_parts)
        p = preset or r["master"]["preset"]
        rep.update(encode.encode(x, sr, m4a, p, comment=(r.get("encode") or {}).get("comment", encode.COMMENT)), lossless=how)
        meta.update(duration=rep["duration"], sourceLufs=rep["sourceLufs"], master=p)
    rep["timingFiles"] = _timing(r, stage, sid, pub, ("beats", "lyrics", "mouth", "stage") + (("ogg",) if kind == "hum" else ()))
    rep["sha256"] = files.sha256(m4a)
    if entry and rep["sha256"] != entry["sha256"] and (r.get("timing") or {}).get("from", "published") == "published":
        tc = timing.compare(m4a, pub["audio"]); rep["timing"] = tc
        if not tc["ok"] and not allow_timing_change:
            raise SystemExit(f"{sid}: the new audio does not keep the published clock ({tc}); its timing files would not match")
    if entry: rep["samePublishedAudio"] = rep["sha256"] == entry["sha256"]
    files.write_json(os.path.join(stage, f"{sid}.song.json"), {k: v for k, v in meta.items() if v is not None})
    files.write_json(os.path.join(stage, f"{sid}.build.json"), rep)
    _order(stage, sid)
    return rep
