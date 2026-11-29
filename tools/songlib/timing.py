# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Does a new encode keep the published version's clock? Both files decoded by ffmpeg (edit lists applied, as a browser
plays them): the same number of samples, and the cross-correlation of the two (mono, 4 s windows across the song) peaks
at lag 0. Then the song's lyrics.json / mouth.json / beats.json (all on that clock) still match the new audio."""
import numpy as np

from . import audio


def compare(new, old, windows=7, win_s=4.0, max_lag_s=0.1):
    a, sr = audio.decode(new); b, sr2 = audio.decode(old, sr)
    rep = dict(sampleRate=sr, framesNew=len(a), framesOld=len(b), sameLength=len(a) == len(b))
    am, bm = a.mean(1).astype(np.float64), b.mean(1).astype(np.float64)
    n = min(len(am), len(bm)); W = int(win_s * sr); M = int(max_lag_s * sr); lags, cors = [], []
    for c in np.linspace(0.08, 0.92, windows):
        s = int(c * (n - W - 2 * M)) + M
        x = am[s:s + W]; y = bm[s - M:s + W + M]
        if np.std(x) < 1e-5: continue
        N = 1 << int(np.ceil(np.log2(len(x) + len(y))))
        cc = np.fft.irfft(np.fft.rfft(y, N) * np.conj(np.fft.rfft(x, N)), N)[:2 * M + 1]   # cc[k]: x against y shifted by k - M
        k = int(np.argmax(cc)); lags.append(k - M)
        cors.append(float(cc[k] / (np.linalg.norm(x) * np.linalg.norm(y[k:k + W]) + 1e-12)))
    rep.update(lagSamples=lags, correlation=[round(c, 3) for c in cors], sameOffset=bool(lags) and all(abs(l) <= 1 for l in lags))
    rep["ok"] = rep["sameLength"] and rep["sameOffset"]
    return rep
