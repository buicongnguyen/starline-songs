# © 2026 Bui Cong Nguyen · solluxlabs.com
"""The ONE lossy step: a lossless master's samples -> AAC-LC 160 kbps 44.1 kHz stereo .m4a (tools/pipeline.json "encode";
ffmpeg's native AAC encoder, moov first). A song's .m4a is never made from another lossy file. ffmpeg writes the encoder's
1024-sample priming as an edit list, so a decoder that honours it (browsers, ffmpeg) plays sample 0 of the master at 0 s.
A true-peak preset whose AAC file comes out above loudness.maxTruePeakDb is made again from the samples with a lower
limiter ceiling (still one encode generation: every attempt starts from the lossless master)."""
import os, subprocess

import numpy as np

from . import audio, config, master

COMMENT = "Music made with ACE-Step 1.5; original lyrics; synthetic voice"


def aac(y, sr, out, comment=COMMENT):
    """float samples -> the .m4a (the exact ffmpeg call the library has always used: same input, same bytes)."""
    e = config.ENCODE
    tmp = out + ".tmp.wav"; audio.write_float(tmp, y, sr)
    try:
        subprocess.run([audio.ffmpeg(), "-y", "-loglevel", "error", "-i", tmp, "-c:a", e["codec"], "-b:a", e["bitrate"], "-ar", str(e["sampleRate"]), "-ac", str(e["channels"]),
                        "-movflags", "+faststart", "-metadata", f"comment={comment}", "-metadata", f"artist={config.AUTHOR}", out], check=True)
    finally:
        if os.path.exists(tmp): os.remove(tmp)


def encode(x, sr, out, preset="raw", comment=COMMENT):
    """Master samples x (the lossless master, joins done) -> out.m4a with preset. -> report (what was done, measured)."""
    max_tp = config.LOUDNESS["maxTruePeakDb"]; ceil = None; tries = []
    for _ in range(4):
        y, rep = master.apply(x, sr, preset, ceil)
        aac(y, sr, out, comment)
        lu, tp = audio.measure_file(out)
        tries.append(dict(ceilingDb=rep.get("truePeakCeilingDb"), lufs=lu, truePeakDb=tp))
        if rep["finish"] != "true-peak" or tp <= max_tp: break
        ceil = rep["truePeakCeilingDb"] - (tp - max_tp) - 0.1   # (the AAC overshoot over the limiter's ceiling, plus a margin)
    else:
        raise SystemExit(f"{out}: true peak {tp} dBTP stays above {max_tp} after {len(tries)} tries")
    rep.update(duration=round(len(x) / sr, 4), frames=len(x), sampleRate=sr, lufs=lu, truePeakDb=tp, tries=tries if len(tries) > 1 else None,
               ffmpeg=audio.ffmpeg_version(), codec=f"{config.ENCODE['codec']} {config.ENCODE['bitrate']} {config.ENCODE['sampleRate']} Hz {config.ENCODE['channels']} ch")
    if rep["ffmpeg"] != config.ENCODE["ffmpeg"]: rep["ffmpegNote"] = f"ffmpeg {rep['ffmpeg']} is not the pinned {config.ENCODE['ffmpeg']}: valid file, other bytes"
    return {k: v for k, v in rep.items() if v is not None}


def encode_loop(x, sr, out, start, length, lufs=-16.0, pad=0.25, xf=0.06, comment="Kotone's hum loop; music made with ACE-Step 1.5; synthetic voice"):
    """Kotone's hum: `length` s of the take from `start`, the following 60 ms cross-faded into the head (a seamless loop),
    loudness matched (legacy finish), then `pad` s of the loop's end before it and of its start after it (codec edge
    ringing stays outside the loop). -> {loopStart, loopEnd}"""
    L = int(round(length * sr)); s = int(round(start * sr)); n = int(xf * sr)
    seg = x[s:s + L].copy(); tail = x[s + L:s + L + n]; th = np.linspace(0, np.pi / 2, len(tail))[:, None]
    seg[:len(tail)] = seg[:len(tail)] * np.sin(th) + tail * np.cos(th)
    f = config.FINISHES["legacy"]
    seg, _ = audio.legacy_finish(seg, sr, lufs, f["peakCeilingDb"], f["lookaheadMs"], f["releaseMs"]); P = int(pad * sr)
    aac(np.concatenate([seg[-P:], seg, seg[:P]]), sr, out, comment)
    return dict(loopStart=round(P / sr, 6), loopEnd=round((P + len(seg)) / sr, 6))
