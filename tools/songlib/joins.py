# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Joins: how a song's lossless master is put together from its parts, each step recorded in the recipe ("joins") with
its input files (path + sha256) so it can be made again exactly (songs.py verify --from-parts).

Steps (applied in order to the take's samples; every length on whole bars or on the 25 fps mouth grid):
  splice       a repaint render's new head (ACE-Step repaint outpainting before the take: a whistle intro on whole bars)
               up to joinSample (+ the render's pad), then `base` from joinSample on (the take, or the take with its
               intro vocals muted); with crossfadeTo, a short cross-fade from the render into that file instead.
  prepend      a solo render (a whistle / instrument adapter) before the take: `seconds` long (whole mouth frames), its
               level `underDb` under the take's first levelRefBars bars, fade in / out.
  overlay-end  a solo render over the take's end: `bars` long, starting overlapBars before the take's last sample, its
               level under the take's last levelRefBars bars, fade in / out.
The float operations are those of the scripts that made the published masters (kotone-songs2 intro assemble.py,
kotone-new1 lantern_final.py), so the result is bit-identical to the recorded master.

Timing files that go with a join (a new take; a re-master keeps the published ones): shift_lyrics, shift_mouth,
whistle_pucker."""
import numpy as np

from . import audio, files

B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def _env(n, sr, fin, fout):
    e = np.ones(n, np.float32); a, b = int(fin * sr), int(fout * sr)
    if a: e[:a] = np.sin(np.linspace(0, np.pi / 2, a)) ** 2
    if b: e[-b:] = np.cos(np.linspace(0, np.pi / 2, b)) ** 2
    return e[:, None]


def _level(seg, ref, under):
    return seg * (np.sqrt(np.mean(ref ** 2)) * 10 ** (-under / 20) / (np.sqrt(np.mean(seg ** 2)) + 1e-9))


def _read(r, what, sr=None):
    """A join input's samples (path + sha256 checked); with sr: stops when its rate differs (a clip at another rate would
    play at the wrong speed and pitch)."""
    x, s = audio.read(files.check_ref(r, what))
    if sr is not None and s != sr: raise SystemExit(f"{what}: {r['path']} is {s} Hz, the take {sr} Hz (resample the render first)")
    return x, s


def splice(cur, sr, step):
    head, _ = _read(step["head"], "splice head", sr)
    base = cur if step.get("base") in (None, "take") else _read(step["base"], "splice base", sr)[0]
    J, p = int(step["joinSample"]), int(step["padSamples"])
    if float(np.abs(head[p + J:p + J + int(2 * sr)] - base[J:J + int(2 * sr)]).max()) != 0.0:   # (ACE's own splice back to its source)
        raise SystemExit("splice: the render does not equal the base after the join point (wrong padSamples?)")
    if step.get("crossfadeTo"):
        to, _ = _read(step["crossfadeTo"], "splice crossfade target", sr); X = int(step["crossfadeTo"]["seconds"] * sr)
        r = np.linspace(0, 1, X, dtype=np.float32)[:, None]
        return np.concatenate([head[:p + J], head[p + J:p + J + X] * (1 - r) + to[J:J + X] * r, to[J + X:]]).astype(np.float32)
    return np.concatenate([head[:p + J], base[J:]]).astype(np.float32)


def prepend(cur, sr, step):
    clip, _ = _read(step["clip"], "prepend clip", sr); bar = 4 * 60 / step["bpm"]
    w = clip[: int(step["seconds"] * sr)]
    w = _level(w, cur[: int(step["levelRefBars"] * bar * sr)], step["underDb"]) * _env(len(w), sr, step["fadeInS"], step["fadeOutS"])
    return np.concatenate([w, cur]).astype(np.float32)


def overlay_end(cur, sr, step):
    clip, _ = _read(step["clip"], "overlay clip", sr); bar = 4 * 60 / step["bpm"]
    wt = clip[: int(round(step["bars"] * bar * sr))]
    wt = _level(wt, cur[-int(step["levelRefBars"] * bar * sr):], step["underDb"]) * _env(len(wt), sr, step["fadeInS"], step["fadeOutS"])
    ov = int(round(step["overlapBars"] * bar * sr))
    out = np.zeros((len(cur) + len(wt) - ov, cur.shape[1]), np.float32)
    out[:len(cur)] = cur; out[len(cur) - ov:] += wt
    return out


OPS = {"splice": splice, "prepend": prepend, "overlay-end": overlay_end}


def apply(x, sr, steps):
    """The take's samples through the recipe's join steps -> the lossless master's samples."""
    for st in steps or []:
        if st["op"] not in OPS: raise SystemExit(f"unknown join step {st['op']} (joins.py OPS: {', '.join(OPS)})")
        x = OPS[st["op"]](x, sr, st)
    return x


# ---------------------------------------------------------------- timing files that go with a join (new takes)
def shift_lyrics(lj, dt, drop_first=None):
    """lyrics.json with every time dt s later; drop_first: the text the first line must start with (a replaced intro call:
    that line goes)."""
    import json
    lj = json.loads(json.dumps(lj))
    if drop_first is not None:
        if not lj["lines"][0]["text"].startswith(drop_first): raise SystemExit(f"first line is not '{drop_first}'")
        lj["lines"] = lj["lines"][1:]
    for l in lj["lines"]:
        l["t"] = round(l["t"] + dt, 3); l["e"] = round(l["e"] + dt, 3)
        for w in l.get("words") or []: w["t"] = round(w["t"] + dt, 3); w["e"] = round(w["e"] + dt, 3)
    return lj


def unpack(sv, n, step=1):
    q = np.array([B64.index(ch) for ch in sv], float) / 63
    if step == 1: return q[:n]
    i = np.arange(n) / step; j = np.minimum(np.floor(i).astype(int), len(q) - 1); j1 = np.minimum(j + 1, len(q) - 1)
    return q[j] + (q[j1] - q[j]) * (i - np.floor(i))


def pack(v, step=1):
    return "".join(B64[k] for k in np.clip(np.round(np.asarray(v)[::step] * 63), 0, 63).astype(int))


def shift_mouth(mj, pre, post):
    """mouth.json (v2, 25 fps) with `pre` closed frames before and `post` after (pre a multiple of the smile step)."""
    m = dict(mj); m["open"] = [0] * pre + m["open"] + [0] * post; m["pucker"] = [0] * pre + m["pucker"] + [0] * post
    pk = dict(m["packed"]); st = pk.get("smileStep", 2)
    if pre % st: raise SystemExit("pad must be a multiple of smileStep")
    for k in ("spread", "press"): pk[k] = "A" * pre + pk[k] + "A" * post
    total = m["frames"] + pre + post; pk["smile"] = "A" * (pre // st) + pk["smile"]; pk["smile"] += "A" * (-(-total // st) - len(pk["smile"]))
    m["packed"] = pk; m["frames"] = total; return m


def whistle_frames(x, sr, region_s, fps=25):
    """Frames of the first region_s s where a whistle sounds: the strongest 600-4000 Hz peak holds > 35 % of that band and
    the frame is within 30 dB of the region's loudest."""
    m = x[:int(region_s * sr)].mean(1); hop = sr // fps; nfft = 4096; w = np.hanning(nfft)
    F = np.fft.rfftfreq(nfft, 1 / sr); band = (F >= 600) & (F <= 4000); n = int(region_s * fps); out = np.zeros(n, bool); lv = np.zeros(n)
    for i in range(n):
        a = i * hop + hop // 2 - nfft // 2; seg = m[max(0, a):a + nfft]
        if len(seg) < nfft: seg = np.pad(seg, (nfft - len(seg), 0))
        S = np.abs(np.fft.rfft(seg * w)) ** 2; Sb = S[band]; j = int(Sb.argmax())
        out[i] = Sb[max(0, j - 3):j + 4].sum() / (Sb.sum() + 1e-12) > 0.35; lv[i] = 10 * np.log10(S.sum() + 1e-12)
    return out & (lv > lv.max() - 30)


def whistle_pucker(mj, x, sr, region_s, mute_frames=0):
    """mouth.json with every channel closed for the first mute_frames and a pucker (the face's mouthO) on the whistle's
    notes in the first region_s s."""
    n0 = len(mj["open"]); pk = mj["packed"]; step = pk.get("smileStep", 1)
    ch = {"open": np.array(mj["open"], float) / 99, "pucker": np.array(mj["pucker"], float) / 99,
          "spread": unpack(pk["spread"], n0), "press": unpack(pk["press"], n0), "smile": unpack(pk["smile"], n0, step)}
    for v in ch.values(): v[:mute_frames] = 0.0
    wf = whistle_frames(x, sr, region_s); pu = np.convolve(wf.astype(float), np.ones(3) / 3, mode="same")
    ch["pucker"][:len(pu)] = np.maximum(ch["pucker"][:len(pu)], 0.6 * pu); ch["open"][:len(pu)] = np.maximum(ch["open"][:len(pu)], 0.06 * pu)
    out = dict(mj, open=[int(round(v * 99)) for v in ch["open"]], pucker=[int(round(v * 99)) for v in ch["pucker"]],
               packed=dict(bits=63, spread=pack(ch["spread"]), press=pack(ch["press"]), smile=pack(ch["smile"], step), smileStep=step))
    return out
