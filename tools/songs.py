# © 2026 Bui Cong Nguyen · solluxlabs.com
"""The song pipeline's command line (README "Tools"; the steps live in tools/songlib/). Run it with a Python that has
tools/requirements.txt (the ACE-Step demucs venv has them all):

  python tools/songs.py status [id ...]                    recipes, versions, presets, whether each source is there
  python tools/songs.py build <id ...> [--preset warm] [--stage DIR] [--from-parts] [--allow-timing-change]
                                                           recipe -> stage: lossless master -> preset -> ONE AAC encode,
                                                           timing files, song.json (a re-master is checked to keep the clock)
  python tools/songs.py beats [id ...] [--stage DIR] [--force]   beats.json for staged songs without one (CPU is fine)
  python tools/songs.py publish [--stage DIR] [--remove id]      stage -> songs/, index.json, README table, recipe history
  python tools/songs.py check                              index.json against songs/ and recipes/ (CI: tools/check.py)
  python tools/songs.py verify <id ...|--all> [--from-parts]     make the published version again; same bytes?
  python tools/songs.py keep-masters [id ...]              copy each song's lossless master into {masters} (not in git)
  python tools/songs.py encode <master.wav> <out.m4a> [--preset raw]   one file (an A/B or a listening copy)
  python tools/songs.py timing <new.m4a> <old.m4a>         same length and offset?"""
import argparse, json, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from songlib import catalog, config, files, recipe  # noqa: E402


def pr(x): print(json.dumps(x, ensure_ascii=False), flush=True)


def cmd_status(a):
    cat = {e["id"]: e for e in catalog.read()}
    for sid in a.ids or [e for e in cat] or recipe.ids():
        e = cat.get(sid)
        if not recipe.exists(sid): print(f"{sid:28s} {e and e['ver']}  NO RECIPE"); continue
        r = recipe.load(sid); src = "-"
        if r.get("kind", "song") == "song" or r.get("kind") == "hum":
            try: src = "source ok" if recipe.source_file(r) else ("parts" if (r.get("take") or {}).get("audio") else "SOURCE GONE")
            except SystemExit as x: src = f"SOURCE CHANGED ({x})"
        print(f"{sid:28s} {e and e['ver']}  {r.get('kind', 'song'):6s} {(r.get('master') or {}).get('preset', 'studio'):6s} {src}")


def cmd_build(a):
    from songlib import stage
    ids = a.ids
    for sid in ids:
        rep = stage.build(sid, a.stage, a.preset, a.from_parts, a.allow_timing_change)
        pr({k: rep.get(k) for k in ("id", "preset", "lossless", "sourceLufs", "gainDb", "limited", "gainReductionDb", "lufs", "truePeakDb", "duration", "samePublishedAudio", "timingFiles")}
           | ({"timing": {k: rep["timing"][k] for k in ("ok", "framesNew", "framesOld", "lagSamples")}} if rep.get("timing") else {}))


def cmd_beats(a):
    from songlib import beats
    def hint(sid):
        return (recipe.load(sid).get("take") or {}).get("bpm")
    beats.make(a.stage, a.ids or None, a.force, bpm_hint=hint)


def cmd_publish(a):
    from songlib import publish
    r = publish.publish(a.stage, a.remove)
    print(f"index.json: {r['entries']} entries, {r['mb']} MB; recipe history added: {r['historyAdded']}")
    for x in r["report"]: pr(x)


def cmd_check(a):
    from songlib import check
    check.main()


def cmd_verify(a):
    """Make each song's published version again (its recipe's last preset) in .tools/verify and compare the audio bytes."""
    from songlib import stage
    out = os.path.join(config.ROOT, ".tools", "verify"); bad = 0
    ids = recipe.ids() if a.all else a.ids
    for sid in ids:
        r = recipe.load(sid); h = (r.get("history") or [{}])[-1]
        if os.path.isdir(out): shutil.rmtree(out)
        rep = stage.build(sid, out, h.get("preset") if r.get("kind", "song") == "song" else None, a.from_parts, True)
        same = rep["sha256"] == h.get("sha256"); bad += not same
        print(f"{sid:28s} {'SAME BYTES' if same else 'DIFFERS'}  ver {h.get('ver')}  preset {h.get('preset')}  {rep.get('lossless') or rep.get('copied') or ''}", flush=True)
    if os.path.isdir(out): shutil.rmtree(out)
    if bad: sys.exit(f"{bad} song(s) differ")


def cmd_keep_masters(a):
    for sid in a.ids or recipe.ids():
        r = recipe.load(sid)
        if r.get("kind", "song") not in ("song", "hum"): continue
        dst = recipe.store_path(r); src = config.resolve(r["source"]["path"])
        if os.path.exists(dst): print(sid, "kept already", config.unresolve(dst)); continue
        if not os.path.exists(src): print(sid, "SOURCE GONE", r["source"]["path"]); continue
        os.makedirs(os.path.dirname(dst), exist_ok=True); shutil.copyfile(src, dst)
        if files.sha256(dst) != r["source"]["sha256"]: os.remove(dst); sys.exit(f"{sid}: copy differs")
        print(sid, "->", config.unresolve(dst))   # (named by its hash: recipe.store_path finds it, the recipe stays as it is)


def cmd_encode(a):
    from songlib import audio, encode
    x, sr = audio.read(a.master)
    pr(encode.encode(x, sr, a.out, a.preset))


def cmd_timing(a):
    from songlib import timing
    pr(timing.compare(a.new, a.old))


def main():
    for s in (sys.stdout, sys.stderr): s.reconfigure(encoding="utf-8", errors="replace")   # (titles and lyric notes in any script on any console)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("status"); s.add_argument("ids", nargs="*"); s.set_defaults(fn=cmd_status)
    s = sub.add_parser("build"); s.add_argument("ids", nargs="+"); s.add_argument("--preset"); s.add_argument("--stage", default=config.STAGE)
    s.add_argument("--from-parts", action="store_true"); s.add_argument("--allow-timing-change", action="store_true"); s.set_defaults(fn=cmd_build)
    s = sub.add_parser("beats"); s.add_argument("ids", nargs="*"); s.add_argument("--stage", default=config.STAGE); s.add_argument("--force", action="store_true"); s.set_defaults(fn=cmd_beats)
    s = sub.add_parser("publish"); s.add_argument("--stage", default=config.STAGE); s.add_argument("--remove", action="append", default=[]); s.set_defaults(fn=cmd_publish)
    s = sub.add_parser("check"); s.set_defaults(fn=cmd_check)
    s = sub.add_parser("verify"); s.add_argument("ids", nargs="*"); s.add_argument("--all", action="store_true"); s.add_argument("--from-parts", action="store_true"); s.set_defaults(fn=cmd_verify)
    s = sub.add_parser("keep-masters"); s.add_argument("ids", nargs="*"); s.set_defaults(fn=cmd_keep_masters)
    s = sub.add_parser("encode"); s.add_argument("master"); s.add_argument("out"); s.add_argument("--preset", default="raw"); s.set_defaults(fn=cmd_encode)
    s = sub.add_parser("timing"); s.add_argument("new"); s.add_argument("old"); s.set_defaults(fn=cmd_timing)
    a = ap.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
