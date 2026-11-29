# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Lyric timing (the game's caption reads each word's t / e): tools/lyric-fixes.json (hand / Whisper word times that
replace a failed alignment, per song and line), the line checks publish runs on every lyrics.json, and how well the words
meet the mouth curve. Times are seconds on the song's own clock (the published audio, edit list applied)."""
import json, os

from . import config

FIXES_PATH = os.path.join(config.TOOLS, "lyric-fixes.json")


def load_fixes():
    if not os.path.exists(FIXES_PATH): return {}
    with open(FIXES_PATH, encoding="utf-8") as f: return {k: v for k, v in json.load(f).items() if k != "note"}


def apply_fixes(sid, lj, fixes=None):
    """The song's entry of lyric-fixes.json into lj (in place). -> (list of fix notes, the entry's 'why' or None).
    Idempotent: applying it to an already fixed file changes nothing. Stops when a fix's words differ from its line's (the
    fix was written for another take or version)."""
    fx = (load_fixes() if fixes is None else fixes).get(sid)
    if not fx: return [], None
    for i, words in fx["lines"].items():
        i = int(i)
        if i >= len(lj["lines"]): raise SystemExit(f"{sid}: lyric fix for line {i}: the song has {len(lj['lines'])} lines")
        l = lj["lines"][i]
        if [w["w"] for w in l["words"]] != [w[0] for w in words]: raise SystemExit(f"{sid}: lyric fix for line {i} does not match its words")
        l["words"] = [dict(w=w, t=t, e=e) for w, t, e in words]; l["t"], l["e"] = words[0][1], words[-1][2]
    return [f"re-timed lines {', '.join(fx['lines'])}: {fx['why']}"], fx["why"]


def note_with(own, why):
    """The catalog's lyricsNote: the song's own note, then the fix's why (once: re-publishing does not repeat it)."""
    parts = [n for n in (own,) if n]
    if why and not any(why in p for p in parts): parts.append(why)
    return " ".join(parts) or None


def fix_lines(lj, duration, sid=""):
    """Words in time order inside their line, each word t <= e, lines in order and inside the song (a line that starts
    after the song's end is dropped). -> list of fixes made. Stops on a line with (almost) no time: it needs a fix in
    lyric-fixes.json."""
    fixes = []
    lines = lj.get("lines") or []
    for i, l in enumerate(lines):
        W = [w for w in (l.get("words") or []) if str(w.get("w", "")).strip()]
        for w in W:
            if w["e"] < w["t"]: fixes.append(f"line {i} word '{w['w']}' end before start"); w["e"] = w["t"]
        if W and max(w["e"] for w in W) - min(w["t"] for w in W) < 0.1 * len(W):
            raise SystemExit(f"{sid}: line {i} '{l.get('text', '')}' has (almost) no time: add a fix to tools/lyric-fixes.json")
        for a, b in zip(W, W[1:]):
            if b["t"] < a["t"]: fixes.append(f"line {i} word '{b['w']}' before '{a['w']}'"); b["t"] = a["t"]; b["e"] = max(b["e"], b["t"])
        if W:
            t0, t1 = min(w["t"] for w in W), max(w["e"] for w in W)
            if abs(l["t"] - t0) > 0.05 or abs(l["e"] - t1) > 0.05: fixes.append(f"line {i} '{l.get('text', '')[:24]}' {l['t']}-{l['e']} -> words {t0}-{t1}"); l["t"], l["e"] = t0, t1
        if l["e"] > duration: fixes.append(f"line {i} ends after the song"); l["e"] = duration
    late = [i for i, l in enumerate(lines) if l["t"] >= duration]
    if late:
        fixes.append(f"lines {late} start after the song: dropped"); lines[:] = [l for l in lines if l["t"] < duration]
    if any(lines[i]["t"] < lines[i - 1]["t"] for i in range(1, len(lines))):
        fixes.append("lines out of order: sorted"); lines.sort(key=lambda l: l["t"])
    return fixes


def mouth_check(lj, mj):
    """How well the word timings and the mouth curve (vocal stem) agree: share of word time with the mouth open, and the lag
    (s, within 1 s) that lines them up best (positive: the voice comes later than the words)."""
    import numpy as np
    fps, op = mj["fps"], np.asarray(mj["open"], float) / max(1, mj.get("scale", 99))
    act = np.zeros(len(op))
    for l in lj.get("lines") or []:
        for w in l.get("words") or []: act[int(w["t"] * fps):int(w["e"] * fps) + 1] = 1
    on = float((op[act > 0] > 0.1).mean()) if act.any() else 0.0
    F = int(fps); a0, o0 = act - act.mean(), op - op.mean(); best = (0, -1e9)
    for lag in range(-F, F + 1):   # (shifted without wrapping round the song's ends)
        sc = float(np.dot(a0[:len(a0) - lag], o0[lag:])) if lag >= 0 else float(np.dot(a0[-lag:], o0[:len(o0) + lag]))
        if sc > best[1]: best = (lag, sc)
    return round(on, 3), round(best[0] / fps, 2)
