# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Samples in and out, loudness, true peak and the two finishes (tools/pipeline.json "finishes"):
  legacy     -16 LUFS, then a sample-peak limiter at -3 dBFS: the exact code that made the songs until 2026-11-29 (do not
             change a single operation: those versions rebuild byte for byte from it)
  true-peak  -16 LUFS by linear gain, then a look-ahead limiter on the 4x oversampled peak, only where a peak passes the
             ceiling (a box-smoothed forward minimum: the gain is down before the peak arrives, never a step), with an
             exponential release; the loudness is re-matched after it.
Samples are float32 [frames, channels] at the master's rate."""
import functools, re, subprocess

import numpy as np


@functools.lru_cache(None)
def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


@functools.lru_cache(None)
def ffmpeg_version():
    out = subprocess.run([ffmpeg(), "-hide_banner", "-version"], capture_output=True, text=True).stdout
    m = re.search(r"ffmpeg version (\S+)", out)
    return m.group(1) if m else "?"


def read(path):
    import soundfile as sf
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    return x, sr


def write_float(path, y, sr):
    import soundfile as sf
    sf.write(path, y, sr, subtype="FLOAT")


def lufs(y, sr):
    import pyloudnorm
    return float(pyloudnorm.Meter(sr).integrated_loudness(y))


def peak_env(y, over=4, block=1 << 20, margin=64):
    """Per sample, the largest |value| of the 4x oversampled signal around it (inter-sample peaks), all channels.
    Chunked (a 3-minute song oversampled at once would take about a gigabyte)."""
    from scipy.signal import resample_poly
    n = len(y); out = np.empty(n, np.float64)
    for s in range(0, n, block):
        e = min(n, s + block); a, b = max(0, s - margin), min(n, e + margin)
        seg = y[a:b].astype(np.float64)
        up = np.abs(np.stack([resample_poly(seg[:, c], over, 1) for c in range(seg.shape[1])], 1)).max(axis=1)
        up = up[(s - a) * over:(s - a + e - s) * over].reshape(e - s, over).max(axis=1)
        out[s:e] = np.maximum(up, np.abs(seg[s - a:s - a + e - s]).max(axis=1))
    return out


def true_peak_db(y, over=4):
    return float(20 * np.log10(max(peak_env(y, over).max(), 1e-12)))


def legacy_finish(x, sr, lufs_target=-16.0, ceil_db=-3.0, lookahead_ms=2.0, release_ms=80.0):
    """The finish of tools/build.py norm() until 2026-11-29, operation for operation (byte-exact rebuilds)."""
    import pyloudnorm
    from scipy.ndimage import maximum_filter1d
    y = x
    lu = pyloudnorm.Meter(sr).integrated_loudness(y); y = y * 10 ** ((lufs_target - lu) / 20)
    c = 10 ** (ceil_db / 20); limited = False
    if float(np.abs(y).max()) > c:
        a = np.abs(y).max(axis=1); la = int(lookahead_ms / 1000 * sr)
        need = np.minimum(1.0, c / np.maximum(maximum_filter1d(a, 2 * la + 1), 1e-9))
        g = np.empty_like(need); cur = 1.0; rel = np.exp(-1 / (release_ms / 1000 * sr))
        for i, v in enumerate(need): cur = v if v < cur else v + (cur - v) * rel; g[i] = cur
        y = y * g[:, None]; limited = True
    return y, dict(sourceLufs=round(lu, 2), limited=limited)


def tp_gain(pk, c, sr, lookahead_ms, release_ms):
    """The limiter's gain curve for a peak envelope pk and ceiling c (linear): forward minimum over the look-ahead L, a box
    average over L (so the gain is down before each peak, gain <= c / pk everywhere), then an exponential release of the
    gain reduction (log-domain running max: no per-sample Python loop)."""
    from scipy.ndimage import minimum_filter1d
    need = np.minimum(1.0, c / np.maximum(pk, 1e-12))
    L = max(1, int(round(lookahead_ms / 1000 * sr)))
    m = minimum_filter1d(need, size=L, origin=-(L // 2), mode="nearest")   # m[k] = min(need[k .. k+L-1])
    cs = np.cumsum(np.concatenate([np.full(L, m[0]), m]))                    # (front padded with m[0] <= need[0 .. L-1])
    s = (cs[L:] - cs[:-L]) / L                                               # s[i] = mean(m[i-L+1 .. i])
    red = 1.0 - s
    la = -1.0 / (release_ms / 1000 * sr); j = np.arange(len(red))
    with np.errstate(divide="ignore"):
        u = np.where(red > 0, np.log(np.maximum(red, 1e-300)), -np.inf) - j * la
    r = np.exp(np.maximum.accumulate(u) + j * la)
    g = 1.0 - np.minimum(r, 1.0)
    return np.minimum(g, s)


def tp_finish(x, sr, lufs_target=-16.0, ceil_db=-1.5, lookahead_ms=1.5, release_ms=100.0, oversample=4, **_):
    """Linear gain to lufs_target, then the true-peak limiter where needed; loudness re-matched (up to 3 rounds)."""
    lu0 = lufs(x, sr); gain_db = lufs_target - lu0
    rep = dict(sourceLufs=round(lu0, 2), limited=False, gainReductionDb=0.0)
    for _round in range(3):
        y = (x.astype(np.float64) * 10 ** (gain_db / 20))
        c = 10 ** (ceil_db / 20)
        pk = peak_env(y, oversample)
        if pk.max() <= c: return y.astype(np.float32), dict(rep, gainDb=round(gain_db, 3), limited=False)
        for _ in range(4):   # the limited signal's own true peak, checked (the gain shapes it a little)
            g = tp_gain(pk, c, sr, lookahead_ms, release_ms)
            z = y * g[:, None]; p2 = peak_env(z, oversample).max()
            if p2 <= 10 ** (ceil_db / 20) * 1.0005: break
            c *= 10 ** (ceil_db / 20) / p2
        lz = lufs(z, sr)
        rep.update(limited=True, gainReductionDb=round(float(-20 * np.log10(g.min())), 2), limitedMs=round(float((g < 0.9999).sum()) / sr * 1000, 1))
        if abs(lz - lufs_target) <= 0.05: break
        gain_db += lufs_target - lz
    return z.astype(np.float32), dict(rep, gainDb=round(gain_db, 3))


def measure_file(path):
    """Integrated loudness (LUFS) and true peak (dBTP) of an audio file as ffmpeg ebur128 measures it (decoded)."""
    r = subprocess.run([ffmpeg(), "-hide_banner", "-nostats", "-i", path, "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True).stderr
    i = re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", r); p = re.findall(r"Peak:\s+(-?[\d.]+|-inf) dBFS", r)
    if not i or not p: raise SystemExit(f"ffmpeg could not measure {path}")
    f = lambda v: -120.0 if v == "-inf" else float(v)
    return f(i[-1]), f(p[-1])


def decode(path, sr=None, channels=2):
    """An audio file decoded by ffmpeg (edit lists applied, as browsers play it) -> (float32 [frames, channels], sr)."""
    if sr is None:
        info = subprocess.run([ffmpeg(), "-hide_banner", "-i", path], capture_output=True, text=True).stderr
        m = re.search(r"Audio:.*?(\d+) Hz", info); sr = int(m.group(1)) if m else 44100
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", path, "-f", "f32le", "-ac", str(channels), "-ar", str(sr), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).reshape(-1, channels).copy(), sr
