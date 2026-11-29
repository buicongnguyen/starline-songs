# © 2026 Bui Cong Nguyen · solluxlabs.com
"""A master preset (tools/pipeline.json "presets": raw / light / warm) applied to a lossless master's samples:
the preset's ffmpeg filter chain (EQ, compression; sample-count preserving filters only), then its finish (audio.py:
loudness and limiter). The result is what encode.py turns into the ONE AAC file."""
import subprocess

import numpy as np

from . import audio, config


def run_chain(x, sr, chain):
    """x through an ffmpeg -af chain, float32 in and out over pipes (no temp files). The filters used keep every sample
    in place (IIR EQ, a compressor without look-ahead): the length must come back the same, or this stops."""
    if not chain: return x
    ch = x.shape[1]
    r = subprocess.run([audio.ffmpeg(), "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "-i", "pipe:0", "-af", ",".join(chain),
                        "-f", "f32le", "-ar", str(sr), "-ac", str(ch), "pipe:1"], input=np.ascontiguousarray(x, "<f4").tobytes(), capture_output=True)
    if r.returncode: raise SystemExit("ffmpeg chain failed: " + r.stderr.decode(errors="replace")[-400:])
    y = np.frombuffer(r.stdout, np.float32).reshape(-1, ch).copy()
    if len(y) != len(x): raise SystemExit(f"the master chain changed the length ({len(x)} -> {len(y)} samples): timing files would no longer match")
    return y


def apply(x, sr, name, ceil_db=None):
    """(samples, report) of preset `name` on x. ceil_db overrides a true-peak finish's ceiling (encode.py steps it down
    when the AAC file's true peak comes out above the limit)."""
    p = config.preset(name); f = p["finish"]
    y = run_chain(x, sr, p["chain"])
    rep = dict(preset=name, chain=p["chain"], finish=f["name"])
    if f["name"] == "legacy":
        z, r = audio.legacy_finish(y, sr, f["lufs"], f["peakCeilingDb"], f["lookaheadMs"], f["releaseMs"])
        rep.update(r, peakCeilingDb=f["peakCeilingDb"])
    elif f["name"] == "true-peak":
        c = f["truePeakCeilingDb"] if ceil_db is None else ceil_db
        z, r = audio.tp_finish(y, sr, f["lufs"], c, f["lookaheadMs"], f["releaseMs"], f["oversample"])
        rep.update(r, truePeakCeilingDb=round(c, 2))
    else:
        raise SystemExit(f"unknown finish {f['name']}")
    if p["chain"]: rep["chainLufs"] = round(audio.lufs(y, sr), 2)
    return z, rep
