# © 2026 Bui Cong Nguyen · solluxlabs.com
"""index.json, the catalog the game reads (version 1): one entry per song, in the game's order (dance songs, slow songs,
instrumentals, the hum; catalog order inside a group). README "index.json, per song" lists the fields."""
import os

from . import config, files

KINDS = ("audio", "beats", "lyrics", "mouth", "stage", "ogg")
EXT = {"audio": "m4a", "beats": "beats.json", "lyrics": "lyrics.json", "mouth": "mouth.json", "stage": "stage.json", "ogg": "ogg"}
DANCE_BPM = 90.0
STYLES = ("mix", "kpop", "cute", "hiphop")   # the game's Dance choices a catalog song may start with (Starline content/kotone-club.js)
ENCODE_NOTE = "AAC-LC 160 kbps, 44.1 kHz stereo (.m4a), made once from the WAV master; Avatar Studio songs copied byte for byte"
NOTE = ("Immutable files: every name carries the song's version (a hash of its files). Read this catalog, then songs/<id>/<file>. Times in seconds; "
        "bpm/offset = the beat grid when beats.json is missing; dance = bpm >= 90; style = the Dance choice a song starts with (mix, kpop, cute, hiphop); "
        "gainDb = play-time level to -16 LUFS; master = the mastering preset of a Starline song (raw, light, warm).")


def read():
    return files.read_json(config.INDEX)["songs"] if os.path.exists(config.INDEX) else []


def write(entries):
    idx = dict(version=1, name="Starline songs", author=config.AUTHOR, credit=config.CREDIT, encode=ENCODE_NOTE, licence="All rights reserved; see LICENSE.",
               note=NOTE, songs=entries)
    files.write_json(config.INDEX, idx)


def version(digests):
    """A song's version: the first 8 hex of sha256 over its files' digests by kind."""
    import hashlib
    return hashlib.sha256("".join(f"{k}:{digests[k]}" for k in sorted(digests)).encode()).hexdigest()[:8]


def style_hint(meta):
    """The Dance choice a song starts with: the song's own `style` when it names one, else a guess from mood / bpm / language."""
    import re
    if meta.get("style") in STYLES: return meta["style"]
    mood = (meta.get("mood") or "").lower()
    if meta.get("instrumental"):
        if re.search(r"r&b|lo-fi|groove|synth|hip", mood): return "hiphop"
        if re.search(r"dance|pop|club|edm", mood): return "kpop"
        if re.search(r"acoustic|light|warm|soft", mood): return "cute"
        return "mix"
    if meta["bpm"] < DANCE_BPM: return "cute"   # slow songs: a gentle sway, still singing into the mic
    return "kpop" if meta.get("lang") == "ko" else "mix"


def gain_db(lufs, true_peak):
    """Play-time gain to the target loudness: clamped to loudness.gainDb, and a boost never past the true-peak headroom
    (a quiet song with high peaks is raised only as far as maxTruePeakDb)."""
    L = config.LOUDNESS; lo, hi = L["gainDb"]
    g = max(lo, min(hi, L["targetLufs"] - lufs))
    if g > 0: g = min(g, max(0.0, L["maxTruePeakDb"] - true_peak))
    return round(g, 2)


def group(e):
    return "loop" if e["kind"] != "song" else "instrumental" if e["instrumental"] else "dance" if e["dance"] else "slow"


def order(entries, place):
    rank = lambda e: (2 if e["kind"] != "song" else 1 if e["instrumental"] else 0 if e["dance"] else 0.5)
    return sorted(entries, key=lambda e: (rank(e), place.get(e["id"], len(place))))


def readme_table(entries):
    """The catalog table in README.md (between its <!-- catalog --> markers)."""
    p = os.path.join(config.ROOT, "README.md")
    if not os.path.exists(p): return
    with open(p, encoding="utf-8") as f: s = f.read()
    a, b = s.find("<!-- catalog -->"), s.find("<!-- /catalog -->")
    if a < 0 or b < 0: return
    rows = ["| # | id | title | lang | group | master | bpm | length | audio MB | all files MB |", "|---|---|---|---|---|---|---|---|---|---|"]
    for i, e in enumerate(entries, 1):
        note = f" (another arrangement of {e['variantOf']})" if e.get("variantOf") else ""
        rows.append(f"| {i} | `{e['id']}` | {e['title']}{note} | {e.get('lang') or '-'} | {group(e)} | {e.get('master') or 'studio'} | {e['bpm']:.0f} | "
                    f"{int(e['duration'] // 60)}:{int(e['duration'] % 60):02d} | {e['bytes'] / 1e6:.2f} | {e['totalBytes'] / 1e6:.2f} |")
    total = sum(e["totalBytes"] for e in entries)
    rows.append(f"\n{len(entries)} entries, {total / 1e6:.1f} MB in all.")
    s = s[:a] + "<!-- catalog -->\n" + "\n".join(rows) + "\n" + s[b:]
    with open(p, "w", encoding="utf-8", newline="\n") as f: f.write(s)
