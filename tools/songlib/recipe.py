# © 2026 Bui Cong Nguyen · solluxlabs.com
"""recipes/<id>.json: how a song is made, so any version can be made again exactly (README "Recipes").

  id, kind        'song' (made from a lossless master here), 'studio' (an Avatar Studio file copied byte for byte),
                  'hum' (Kotone's loop)
  meta            the catalog fields that are not measured: title, lang, instrumental, mood, style, key, singer, variantOf,
                  description, lyricsNote (the song's own; lyric-fixes.json adds its why), licence, source, origin,
                  bpm / offset ('beats' = from beats.json at publish)
  take            the generation: model, label, seed, plan, caption, bpm, key, duration, log, audio {path, sha256}
  joins           steps from the take to the lossless master (joins.py), each with its input files {path, sha256}
  source          the lossless master the encode starts from: {path, sha256, pcmSha256, sampleRate, frames, format}
                  (= the take itself when there are no joins); its copy in {masters}/<id>/<id>.<sha12>.wav (keep-masters)
  master          {preset}: tools/pipeline.json preset of the current version
  encode          {comment}: the .m4a's comment tag (part of its bytes)
  timing          where lyrics / mouth / beats / stage come from: {"from": "published"} (the current version's files: a
                  re-master keeps the clock) or {"lyrics": {path, sha256}, ...}; made: how they were made
  studio          (kind studio) {file, sha256}: the studio's public/songs file
  loop            (kind hum) {start, length, pad, xf}
  history         every published version: {ver, date, preset, sha256 (audio), lufs, truePeakDb, note}"""
import os

from . import config, files

FIELDS = ("recipe", "id", "kind", "meta", "take", "joins", "source", "master", "encode", "timing", "studio", "loop", "history")


def path(sid):
    return os.path.join(config.RECIPES, sid + ".json")


def exists(sid):
    return os.path.exists(path(sid))


def load(sid):
    if not exists(sid): raise SystemExit(f"{sid}: no recipe (recipes/{sid}.json)")
    r = files.read_json(path(sid))
    if r.get("id") != sid: raise SystemExit(f"recipes/{sid}.json: id is {r.get('id')}")
    return r


def save(r):
    """Written with its fields in the documented order (stable diffs)."""
    out = {k: r[k] for k in FIELDS if r.get(k) is not None}
    out.update({k: v for k, v in r.items() if k not in out and v is not None})
    files.write_json(path(r["id"]), out)


def ids():
    return sorted(f[:-5] for f in os.listdir(config.RECIPES) if f.endswith(".json")) if os.path.isdir(config.RECIPES) else []


def store_path(r):
    s = r.get("source") or {}
    return config.resolve("{masters}/%s/%s.%s.wav" % (r["id"], r["id"], s["sha256"][:12])) if s.get("sha256") else None


def source_file(r):
    """The lossless master's file: its recorded path when it is there and unchanged, else its copy in the masters store;
    None when neither is there (then songs.py build --from-parts makes it from the take and the joins)."""
    s = r.get("source") or {}
    for p in (config.resolve(s.get("path")), store_path(r)):
        if p and os.path.exists(p):
            if files.sha256(p) != s["sha256"]: raise SystemExit(f"{r['id']}: {p} does not match the recipe's source sha256")
            return p
    return None


def lossless(r, from_parts=False):
    """The lossless master's samples -> (x, sr, how). from_parts (or no master file): the take through the joins, checked
    against the recorded pcmSha256."""
    from . import audio, joins
    p = None if from_parts else source_file(r)
    if p:
        x, sr = audio.read(p); return x, sr, "source file"
    take = (r.get("take") or {}).get("audio")
    if not take: raise SystemExit(f"{r['id']}: the master file is gone and the recipe has no take audio to make it from")
    x, sr = audio.read(files.check_ref(take, f"{r['id']} take"))
    x = joins.apply(x, sr, r.get("joins"))
    want = r["source"].get("pcmSha256")
    if want and files.pcm_sha256(x) != want: raise SystemExit(f"{r['id']}: the take + joins do not give the recorded master (pcmSha256 differs)")
    return x, sr, "take + joins" if r.get("joins") else "take"
