# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Builds the starline-songs repo: songs/<id>/<id>.<ver>.* and index.json.

  python tools/build.py stage   --studio <Avatar Studio public/songs> --game <Starline public/songs/kotone>
                                --master golden-rails-en=<wav> --master golden-rails-vi=<wav> --hum <wav>:<start>:<len>
                                [--out .tools/stage]
  python tools/make_beats.py .tools/stage            (beats.json for every staged song without one: CPU is fine)
  python tools/build.py publish [--stage .tools/stage]   (checks the lyric timing, writes songs/ and index.json)
  python tools/build.py encode  <master.wav> <out.m4a> [--lufs -16]   (a new song: AAC-LC 160 kbps 44.1 kHz from its WAV)

Encode rule (README "Audio"): a song's .m4a is AAC-LC 160 kbps, 44.1 kHz stereo, made ONCE from its WAV master. Songs that
already exist in that format (the Avatar Studio library) are copied byte for byte and checked against their SHA-256.
Every file name carries the song's version (a short hash of all its files): a file is never edited in place.
Needs: numpy, soundfile, pyloudnorm, scipy, imageio_ffmpeg (make_beats.py also torch + demucs + librosa).
"""
import argparse, hashlib, json, os, re, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AUTHOR = "© 2026 Bui Cong Nguyen · solluxlabs.com"
CREDIT = "Songs © 2026 Bui Cong Nguyen (solluxlabs.com). Music made with ACE-Step 1.5."
ENCODE = "AAC-LC 160 kbps, 44.1 kHz stereo (.m4a), made once from the WAV master; Avatar Studio songs copied byte for byte"
KINDS = ("audio", "beats", "lyrics", "mouth", "stage", "ogg")
EXT = {"audio": "m4a", "beats": "beats.json", "lyrics": "lyrics.json", "mouth": "mouth.json", "stage": "stage.json", "ogg": "ogg"}
DANCE_BPM = 90.0


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def loudness(path):
    """Integrated loudness (LUFS) and true peak (dBTP) of an audio file (ffmpeg ebur128)."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1]), float(re.findall(r"Peak:\s+(-?[\d.]+) dBFS", r)[-1])


def norm(y, sr, target=-16.0, ceil_db=-3.0):
    """Loudness to `target` LUFS, then a look-ahead peak limiter at ceil_db (the Golden Rails web-encode rule)."""
    import numpy as np, pyloudnorm
    from scipy.ndimage import maximum_filter1d
    lu = pyloudnorm.Meter(sr).integrated_loudness(y); y = y * 10 ** ((target - lu) / 20)
    c = 10 ** (ceil_db / 20)
    if float(np.abs(y).max()) > c:
        a = np.abs(y).max(axis=1); la = int(0.002 * sr)
        need = np.minimum(1.0, c / np.maximum(maximum_filter1d(a, 2 * la + 1), 1e-9))
        g = np.empty_like(need); cur = 1.0; rel = np.exp(-1 / (0.08 * sr))
        for i, v in enumerate(need): cur = v if v < cur else v + (cur - v) * rel; g[i] = cur
        y = y * g[:, None]
    return y, lu


def aac(y, sr, out, comment):
    """float samples -> AAC-LC 160 kbps 44.1 kHz .m4a (ffmpeg's native AAC encoder, moov first)."""
    import soundfile as sf
    tmp = out + ".tmp.wav"; sf.write(tmp, y, sr, subtype="FLOAT")
    try:
        subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", tmp, "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-ac", "2",
                        "-movflags", "+faststart", "-metadata", f"comment={comment}", "-metadata", f"artist={AUTHOR}", out], check=True)
    finally:
        os.remove(tmp)


def encode(master, out, lufs=-16.0, comment="Music made with ACE-Step 1.5; original lyrics; synthetic voice"):
    import soundfile as sf
    x, sr = sf.read(master, dtype="float32", always_2d=True)
    y, src = norm(x, sr, lufs); aac(y, sr, out, comment)
    return dict(sourceLufs=round(src, 2), duration=round(len(x) / sr, 4))


def encode_loop(master, out, start, length, lufs=-16.0, pad=0.25, xf=0.06):
    """The hum: `length` s of the take from `start`, its following 60 ms cross-faded into the head (a seamless loop), loudness
    matched, then 0.25 s of the loop's end before it and of its start after it (codec edge ringing stays outside the loop)."""
    import numpy as np, soundfile as sf
    x, sr = sf.read(master, dtype="float32", always_2d=True)
    L = int(round(length * sr)); s = int(round(start * sr)); n = int(xf * sr)
    seg = x[s:s + L].copy(); tail = x[s + L:s + L + n]; th = np.linspace(0, np.pi / 2, len(tail))[:, None]
    seg[:len(tail)] = seg[:len(tail)] * np.sin(th) + tail * np.cos(th)
    seg, _ = norm(seg, sr, lufs); P = int(pad * sr)
    aac(np.concatenate([seg[-P:], seg, seg[:P]]), sr, out, "Kotone's hum loop; music made with ACE-Step 1.5; synthetic voice")
    return dict(loopStart=round(P / sr, 6), loopEnd=round((P + len(seg)) / sr, 6))


STYLES = ("mix", "kpop", "cute", "hiphop")   # the game's Dance choices a catalog song may start with


def style_hint(meta):
    """The Dance choice a song starts with in the game (Starline content/kotone-club.js DANCE_STYLES): the song.json's own
    `style` when it names one, else a guess from its mood / bpm / language."""
    if meta.get("style") in STYLES: return meta["style"]
    mood = (meta.get("mood") or "").lower()
    if meta.get("instrumental"):
        if re.search(r"r&b|lo-fi|groove|synth|hip", mood): return "hiphop"
        if re.search(r"dance|pop|club|edm", mood): return "kpop"
        if re.search(r"acoustic|light|warm|soft", mood): return "cute"
        return "mix"
    if meta["bpm"] < DANCE_BPM: return "cute"   # slow songs: a gentle sway, still singing into the mic
    return "kpop" if meta.get("lang") == "ko" else "mix"


def stage(a):
    out = os.path.abspath(a.out); os.makedirs(out, exist_ok=True)
    studio = json.load(open(os.path.join(a.studio, "songs.json"), encoding="utf-8"))
    rows = []
    for e in studio["songs"]:
        sid = e["id"]; src = os.path.join(a.studio, e["file"]); dst = os.path.join(out, sid + ".m4a")
        if sha(src) != e["sha256"]: sys.exit(f"{sid}: {e['file']} does not match songs.json sha256")
        shutil.copyfile(src, dst)
        if sha(dst) != e["sha256"]: sys.exit(f"{sid}: copy differs")
        for k in ("lyrics", "mouth", "stage", "beats"):
            p = os.path.join(a.studio, f"{sid}.{k}.json")
            if k != "beats" and os.path.exists(p): shutil.copyfile(p, os.path.join(out, f"{sid}.{k}.json"))
        inst = bool(e.get("instrumental"))
        meta = dict(id=sid, title=e.get("title") or sid, lang=None if inst else e.get("language"), instrumental=inst, mood=e.get("mood"),
                    bpm=round(float(e["bpm"]), 4), offset=round(float(e.get("offset") or 0), 4), duration=round(float(e["duration"]), 4), bars=e.get("bars"),
                    description=e.get("description"), lufs=e.get("lufs"), truePeakDb=e.get("truePeakDb"), sha256=e["sha256"],
                    codec=e.get("codec"), sampleRate=e.get("sampleRate"), licence=e.get("licence"), source=e.get("source"), origin="avatar-studio",
                    supersedes=e.get("supersedes"), duet=bool(e.get("duet")), wer=e.get("wer"), cer=e.get("cer"))
        if sid.endswith("-piano"): meta["variantOf"] = sid[: -len("-piano")]
        rows.append(meta)
    # Starline's own song "Golden Rails" (EN-C / VI-B takes) and Kotone's hum: from their WAV masters, the game's json carried over
    gl = dict(licence="Generated locally with ACE-Step 1.5 (XL sft; MIT licence, generated music may be used commercially). Original lyrics; synthetic singing voice from text only (no voice cloning, no reference audio).",
              origin="starline", key="D major")
    game = {"golden-rails-en": dict(title="Golden Rails", lang="en", bpm=86.7, offset=0.475, take="EN-C", seed=1127004),
            "golden-rails-vi": dict(title="Đường Ray Vàng", lang="vi", bpm=85.0, offset=0.095, take="VI-B", seed=1127011)}
    for m in a.master:
        sid, wav = m.split("=", 1); g = game[sid]
        r = encode(wav, os.path.join(out, sid + ".m4a"))
        for k in ("beats", "lyrics", "mouth"): shutil.copyfile(os.path.join(a.game, f"{sid}.{k}.json"), os.path.join(out, f"{sid}.{k}.json"))
        rows.insert(len([x for x in rows if x["origin"] == "starline"]), dict(id=sid, title=g["title"], lang=g["lang"], instrumental=False, mood="uplifting", bpm=g["bpm"], offset=g["offset"],
                    duration=r["duration"], description="Kotone's song in Starline: cheerful light acoustic walking song, warm young female vocal.", sourceLufs=r["sourceLufs"],
                    source=f"ACE-Step 1.5 XL sft (acestep-v15-xl-sft + acestep-5Hz-lm-1.7B), take {g['take']}, seed {g['seed']}", **gl))
    if a.hum:
        wav, st, ln = a.hum.rsplit(":", 2)
        r = encode_loop(wav, os.path.join(out, "kotone-hum.m4a"), float(st), float(ln))
        for f in ("kotone-hum.beats.json", "kotone-hum.mouth.json", "kotone-hum.ogg"): shutil.copyfile(os.path.join(a.game, f), os.path.join(out, f))
        rows.append(dict(id="kotone-hum", kind="hum", title="Kotone Hum", lang=None, instrumental=False, mood="calm", bpm=84.0, offset=0.25, duration=r["loopEnd"] + 0.25,
                         loopStart=r["loopStart"], loopEnd=r["loopEnd"], description="A wordless 8-bar hum loop (loops between loopStart and loopEnd; .ogg where the browser plays Vorbis).",
                         source="ACE-Step 1.5 XL sft, take HUM-A, seed 1127023", **gl))
    for meta in rows:
        meta = {k: v for k, v in meta.items() if v is not None}
        json.dump(meta, open(os.path.join(out, meta["id"] + ".song.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump([r["id"] for r in rows], open(os.path.join(out, "order.json"), "w"), indent=1)
    print(f"staged {len(rows)} songs in {out}")


# ---------------------------------------------------------------- lyric timing (the caption reads the words' t / e)
def fix_lyrics(lj, duration, sid=""):
    """Words in time order inside their line, each word t <= e, lines in order and inside the song. -> list of fixes made."""
    fixes = []
    lines = lj.get("lines") or []
    for i, l in enumerate(lines):
        W = [w for w in (l.get("words") or []) if str(w.get("w", "")).strip()]
        for w in W:
            if w["e"] < w["t"]: fixes.append(f"line {i} word '{w['w']}' end before start"); w["e"] = w["t"]
        if W and max(w["e"] for w in W) - min(w["t"] for w in W) < 0.1 * len(W): sys.exit(f"{sid}: line {i} '{l.get('text', '')}' has (almost) no time: add a fix to tools/lyric-fixes.json")
        for a, b in zip(W, W[1:]):
            if b["t"] < a["t"]: fixes.append(f"line {i} word '{b['w']}' before '{a['w']}'"); b["t"] = a["t"]; b["e"] = max(b["e"], b["t"])
        if W:
            t0, t1 = min(w["t"] for w in W), max(w["e"] for w in W)
            if abs(l["t"] - t0) > 0.05 or abs(l["e"] - t1) > 0.05: fixes.append(f"line {i} '{l.get('text', '')[:24]}' {l['t']}-{l['e']} -> words {t0}-{t1}"); l["t"], l["e"] = t0, t1
        if l["e"] > duration: fixes.append(f"line {i} ends after the song"); l["e"] = duration
    for i in range(1, len(lines)):
        if lines[i]["t"] < lines[i - 1]["t"]: fixes.append(f"line {i} before line {i - 1}")
    if any(f.startswith(f"line {i} before") for i in range(len(lines)) for f in fixes): lines.sort(key=lambda l: l["t"])
    return fixes


def mouth_check(lj, mj):
    """How well the word timings and the mouth curve (vocal stem) agree: share of word time with the mouth open, and the lag
    (s) that lines them up best (positive: the voice comes later than the words)."""
    import numpy as np
    fps, op = mj["fps"], np.asarray(mj["open"], float) / max(1, mj.get("scale", 99))
    act = np.zeros(len(op))
    for l in lj.get("lines") or []:
        for w in l.get("words") or []: act[int(w["t"] * fps):int(w["e"] * fps) + 1] = 1
    on = float((op[act > 0] > 0.1).mean()) if act.any() else 0.0
    best = (0, -1e9)
    for lag in range(-int(fps), int(fps) + 1):
        a = np.roll(act, lag); sc = float(np.dot(a - a.mean(), op - op.mean()))
        if sc > best[1]: best = (lag, sc)
    return round(on, 3), round(best[0] / fps, 2)


LYRIC_FIXES = {k: v for k, v in json.load(open(os.path.join(ROOT, "tools", "lyric-fixes.json"), encoding="utf-8")).items() if k != "note"} if os.path.exists(os.path.join(ROOT, "tools", "lyric-fixes.json")) else {}


def publish(a):
    """Adds or updates the staged songs (order.json, else every <id>.song.json in the stage); the other songs already in
    index.json stay as they are. An updated song (a new version of an id already listed) keeps its place in the catalog; new
    songs go to the end of their group. --remove <id> takes a song out."""
    st = os.path.abspath(a.stage); op = os.path.join(st, "order.json")
    order = json.load(open(op)) if os.path.exists(op) else sorted(f[:-len(".song.json")] for f in os.listdir(st) if f.endswith(".song.json"))
    songs_dir = os.path.join(ROOT, "songs"); os.makedirs(songs_dir, exist_ok=True)
    ip = os.path.join(ROOT, "index.json")
    old = json.load(open(ip, encoding="utf-8"))["songs"] if os.path.exists(ip) else []
    place = {e["id"]: i for i, e in enumerate(old)}
    place.update({sid: len(old) + i for i, sid in enumerate(order) if sid not in place})
    entries = [e for e in old if e["id"] not in order and e["id"] not in a.remove]
    for sid in a.remove:
        if os.path.isdir(os.path.join(songs_dir, sid)): shutil.rmtree(os.path.join(songs_dir, sid))
    report = []
    for sid in order:
        meta = json.load(open(os.path.join(st, sid + ".song.json"), encoding="utf-8"))
        have = {k: os.path.join(st, f"{sid}.{EXT[k]}") for k in KINDS if os.path.exists(os.path.join(st, f"{sid}.{EXT[k]}"))}
        if "beats" not in have: sys.exit(f"{sid}: no beats.json (run tools/make_beats.py)")
        fixes, check = [], None
        if "lyrics" in have:
            lj = json.load(open(have["lyrics"], encoding="utf-8")); fixes = []
            fx = LYRIC_FIXES.get(sid)
            if fx:   # word times that replace a failed alignment (tools/lyric-fixes.json)
                for i, words in fx["lines"].items():
                    l = lj["lines"][int(i)]
                    if [w["w"] for w in l["words"]] != [w[0] for w in words]: sys.exit(f"{sid}: lyric fix for line {i} does not match its words")
                    l["words"] = [dict(w=w, t=t, e=e) for w, t, e in words]; l["t"], l["e"] = words[0][1], words[-1][2]
                fixes.append(f"re-timed lines {', '.join(fx['lines'])}: {fx['why']}")
                meta["lyricsNote"] = " ".join(n for n in (meta.get("lyricsNote"), fx["why"]) if n)   # the song's own note first
            fixes += fix_lyrics(lj, meta["duration"], sid)
            if fixes:
                fixed = os.path.join(st, f"{sid}.lyrics.fixed.json"); json.dump(lj, open(fixed, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":")); have["lyrics"] = fixed
            if "mouth" in have: check = mouth_check(lj, json.load(open(have["mouth"], encoding="utf-8")))
        if meta.get("sha256") and sha(have["audio"]) != meta["sha256"]: sys.exit(f"{sid}: audio differs from the studio's sha256")
        digests = {k: sha(p) for k, p in have.items()}
        ver = hashlib.sha256("".join(f"{k}:{digests[k]}" for k in sorted(digests)).encode()).hexdigest()[:8]
        d = os.path.join(songs_dir, sid); os.makedirs(d, exist_ok=True)
        names = {k: f"{sid}.{ver}.{EXT[k]}" for k in have}
        for f in os.listdir(d):   # an older version's files go (the catalog names only the current one)
            if f not in names.values(): os.remove(os.path.join(d, f))
        for k, p in have.items(): shutil.copyfile(p, os.path.join(d, names[k]))
        beats = json.load(open(have["beats"], encoding="utf-8"))
        hum = meta.get("kind") == "hum"
        dance = False if hum else meta["bpm"] >= DANCE_BPM
        e = dict(id=sid, ver=ver, kind=meta.get("kind", "song"), title=meta["title"], lang=meta.get("lang"), instrumental=meta["instrumental"],
                 dance=dance, mood=meta.get("mood"), style=None if hum else style_hint(meta), bpm=meta["bpm"], offset=meta["offset"],
                 key=meta.get("key"), duration=meta["duration"], bars=meta.get("bars") or len(beats.get("downbeats") or []) or None,
                 bytes=os.path.getsize(have["audio"]), totalBytes=sum(os.path.getsize(p) for p in have.values()),
                 sha256=digests["audio"], lufs=None, truePeakDb=None, gainDb=None,
                 base=f"songs/{sid}/", files={k: names[k] for k in KINDS if k in names},
                 loopStart=meta.get("loopStart"), loopEnd=meta.get("loopEnd"), variantOf=meta.get("variantOf"), supersedes=meta.get("supersedes"),
                 singer=meta.get("singer"),   # whose song it is (Starline: 'night-star' = the Night Star's show sings it)
                 description=meta.get("description"), lyricsNote=meta.get("lyricsNote"), credit=CREDIT, licence=meta.get("licence"), source=meta.get("source"), origin=meta["origin"])
        lu, tp = (meta["lufs"], meta["truePeakDb"]) if meta.get("lufs") is not None else loudness(have["audio"])
        e.update(lufs=round(lu, 2), truePeakDb=round(tp, 2), gainDb=round(max(-6.0, min(0.5, -16.0 - lu)), 2))   # play-time level to -16 LUFS
        entries.append({k: v for k, v in e.items() if v is not None})
        report.append(dict(id=sid, lang=meta.get("lang"), bpm=meta["bpm"], mb=round(e["totalBytes"] / 1e6, 2), fixes=fixes, mouthOnWords=check and check[0], lag=check and check[1],
                           firstDownbeat=(beats.get("downbeats") or [None])[0], catalogOffset=meta["offset"], beatsBpm=beats.get("bpm"), confidence=beats.get("confidence")))
    kind_rank = lambda e: (2 if e["kind"] != "song" else 1 if e["instrumental"] else 0 if e["dance"] else 0.5)
    entries.sort(key=lambda e: (kind_rank(e), place.get(e["id"], len(place))))   # dance songs, slow songs, instrumentals, the hum; catalog order inside a group
    idx = dict(version=1, name="Starline songs", author=AUTHOR, credit=CREDIT, encode=ENCODE, licence="All rights reserved; see LICENSE.",
               note="Immutable files: every name carries the song's version (a hash of its files). Read this catalog, then songs/<id>/<file>. Times in seconds; bpm/offset = the beat grid when beats.json is missing; dance = bpm >= 90; style = the Dance choice a song starts with (mix, kpop, cute, hiphop); gainDb = play-time level to -16 LUFS.",
               songs=entries)
    json.dump(idx, open(os.path.join(ROOT, "index.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(report, open(os.path.join(st, "publish-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    total = sum(e["totalBytes"] for e in entries)
    readme(entries, total)
    print(f"index.json: {len(entries)} entries, {total / 1e6:.1f} MB")
    for r in report: print(json.dumps(r, ensure_ascii=False))


def readme(entries, total):
    """The catalog table in README.md (between its <!-- catalog --> markers)."""
    p = os.path.join(ROOT, "README.md")
    if not os.path.exists(p): return
    s = open(p, encoding="utf-8").read(); a, b = s.find("<!-- catalog -->"), s.find("<!-- /catalog -->")
    if a < 0 or b < 0: return
    group = lambda e: "loop" if e["kind"] != "song" else "instrumental" if e["instrumental"] else "dance" if e["dance"] else "slow"
    rows = ["| # | id | title | lang | group | bpm | length | audio MB | all files MB |", "|---|---|---|---|---|---|---|---|---|"]
    for i, e in enumerate(entries, 1):
        note = f" (another arrangement of {e['variantOf']})" if e.get("variantOf") else ""
        rows.append(f"| {i} | `{e['id']}` | {e['title']}{note} | {e.get('lang') or '-'} | {group(e)} | {e['bpm']:.0f} | {int(e['duration'] // 60)}:{int(e['duration'] % 60):02d} | {e['bytes'] / 1e6:.2f} | {e['totalBytes'] / 1e6:.2f} |")
    rows.append(f"\n{len(entries)} entries, {total / 1e6:.1f} MB in all.")
    s = s[:a] + "<!-- catalog -->\n" + "\n".join(rows) + "\n" + s[b:]
    open(p, "w", encoding="utf-8", newline="\n").write(s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("stage"); s.add_argument("--studio", required=True); s.add_argument("--game", required=True)
    s.add_argument("--master", action="append", default=[]); s.add_argument("--hum"); s.add_argument("--out", default=os.path.join(ROOT, ".tools", "stage"))
    p = sub.add_parser("publish"); p.add_argument("--stage", default=os.path.join(ROOT, ".tools", "stage")); p.add_argument("--remove", action="append", default=[])
    c = sub.add_parser("encode"); c.add_argument("master"); c.add_argument("out"); c.add_argument("--lufs", type=float, default=-16.0)
    a = ap.parse_args()
    if a.cmd == "stage": stage(a)
    elif a.cmd == "publish": publish(a)
    else: print(json.dumps(encode(a.master, a.out, a.lufs)))
