# © 2026 Bui Cong Nguyen · solluxlabs.com
"""<id>.beats.json for staged songs (the contract read by Starline game/perform/beat-clock.js: beats, downbeats, sections,
energy, onsets), generator "kotone-beats@3": the method that made Golden Rails' beats, the tempo search centred on each
song's own bpm. CPU is fine (DEV=cuda only when the GPU is free).

Input per id: <id>.m4a (the clock of lyrics.json / mouth.json), <id>.song.json (bpm: the take's, or 'beats' -> take.bpm of
the recipe), <id>.lyrics.json (section labels) or, for an instrumental, <id>.stage.json. Demucs htdemucs separates the
drums and the non-vocal sum; a constant-tempo comb over the drums onset envelope (bpm +-3 % of the song's, 0.01 steps,
5 ms phases) gives the grid; the half-beat phase that puts more kicks on the beat wins; a librosa DP tracker replaces the
grid where its beats land more kicks (tempo drifts); each beat then follows the strongest onset within 0.15 beat when that
puts more kicks on the beat. Downbeat phase = the one whose bar lines best meet the section starts, plus kick strength.
Sections = the lyric (or stage) sections snapped to the nearest downbeat within two beats. energy = non-vocal RMS at
10 fps, onsets (50 fps) kick < 150 Hz, snare 1.5-6 kHz of the drums stem. confidence = (comb peak / mean - 1) / 2, 0..1."""
import json, os, subprocess

KIND = {"intro": "intro", "verse": "verse", "pre": "prechorus", "prechorus": "prechorus", "chorus": "chorus", "hook": "chorus", "bridge": "bridge",
        "break": "break", "drop": "drop", "outro": "outro", "ending": "outro", "interlude": "break", "instrumental": "break"}


def kind_of(label):
    k = str(label or "").lower().replace("-", "").replace("_", " ").split(" ")[0].strip("0123456789")
    return KIND.get(k, "prechorus" if k.startswith("pre") else "verse")


def make(stage, ids=None, force=False, dev=None, threads=None, bpm_hint=None):
    """beats.json for every id in the stage that has none (force: all). bpm_hint(id) -> bpm when song.json has 'beats'."""
    import numpy as np, librosa, torch
    from demucs.pretrained import get_model
    from demucs.apply import apply_model
    from scipy.ndimage import uniform_filter1d, median_filter
    from . import audio
    FF = audio.ffmpeg(); DEV = dev or os.environ.get("DEV", "cpu"); torch.set_num_threads(int(threads or os.environ.get("THREADS", "12")))
    ids = ids or json.load(open(os.path.join(stage, "order.json")))
    todo = []
    for lab in ids:
        meta = json.load(open(os.path.join(stage, lab + ".song.json"), encoding="utf-8"))
        if meta.get("kind") == "hum" or (os.path.exists(os.path.join(stage, lab + ".beats.json")) and not force): print(lab, "kept", flush=True); continue
        todo.append((lab, meta))
    if not todo: return
    model = get_model("htdemucs").eval().to(DEV); SR = model.samplerate

    def decode(p):
        raw = subprocess.run([FF, "-v", "error", "-i", p, "-f", "f32le", "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
        return np.frombuffer(raw, np.float32).reshape(-1, 2).T.copy()

    def flux(x, sr, lo, hi, fps=50):
        hop = sr // fps; S_ = np.abs(librosa.stft(x, n_fft=2048, hop_length=hop)); f = librosa.fft_frequencies(sr=sr, n_fft=2048)
        b = np.log1p(S_[(f >= lo) & (f < hi)]); d = np.maximum(0, np.diff(b, axis=1, prepend=b[:, :1])).sum(0)
        return np.clip(d / (np.percentile(d, 99) + 1e-9), 0, 1)

    for lab, meta in todo:
        out_path = os.path.join(stage, lab + ".beats.json")
        BPM0 = float(meta["bpm"] if meta.get("bpm") not in (None, "beats") else bpm_hint(lab))
        x = decode(os.path.join(stage, lab + ".m4a")); dur = x.shape[1] / SR
        wav = torch.tensor(x); ref = wav.mean(0); m, s = ref.mean(), ref.std() + 1e-8
        with torch.no_grad():
            src = apply_model(model, ((wav - m) / s)[None].to(DEV), shifts=1, split=True, overlap=0.25, progress=False)[0].cpu() * s + m
        st = {n: src[i].mean(0).numpy() for i, n in enumerate(model.sources)}
        inst = sum(st[n] for n in model.sources if n != "vocals"); drums = st["drums"]
        hop = 256; env = librosa.onset.onset_strength(y=drums, sr=SR, hop_length=hop); fr = SR / hop; tt = np.arange(len(env)) / fr
        envi = lambda t: np.interp(t, tt, env)
        bestg = None
        for bpm in np.arange(BPM0 * 0.97, BPM0 * 1.03, 0.01):
            P = 60 / bpm; n = int(dur / P)
            phs = np.arange(0, P, 0.005); sc = envi(phs[:, None] + P * np.arange(n)[None, :]).mean(1); k = int(np.argmax(sc))
            if bestg is None or sc[k] > bestg[0]: bestg = (float(sc[k]), P, float(phs[k]))
        _, period, phase0 = bestg; period = float(period)
        beats = np.arange(phase0, dur, period)
        conf_ratio = float(bestg[0] / (env.mean() + 1e-9))
        pk = librosa.util.peak_pick(env, pre_max=3, post_max=3, pre_avg=10, post_avg=10, delta=np.percentile(env, 90) * 0.3, wait=int(0.15 * fr)) / fr
        conf = float(np.clip((conf_ratio - 1) / 2, 0, 1))
        kick = flux(drums, SR, 20, 150); snare = flux(drums, SR, 1500, 6000)
        kp_ = librosa.util.peak_pick(kick, pre_max=3, post_max=3, pre_avg=10, post_avg=10, delta=0.2, wait=10) / 50.0
        kick_share = lambda bb: float(np.mean([np.min(np.abs(bb - p)) < 0.04 for p in kp_])) if len(kp_) else 0.0
        half = beats + period / 2; half = half[half < dur]
        half_shift = kick_share(half) > kick_share(beats) + 0.1
        if half_shift: beats = half
        _, dp = librosa.beat.beat_track(y=drums, sr=SR, hop_length=hop, start_bpm=60 / period, units="time", tightness=100)
        use_dp = len(dp) > 16 and kick_share(dp) > kick_share(beats) + 0.1
        if use_dp:
            beats = np.asarray(dp, float); pm = float(np.median(np.diff(beats[:9]))); pe = float(np.median(np.diff(beats[-9:])))
            head = beats[0] - pm * np.arange(int(beats[0] / pm), 0, -1); tail = beats[-1] + pe * np.arange(1, int((dur - beats[-1]) / pe) + 1)
            beats = np.concatenate([head, beats, tail])
        w = 0.15 * period; offs = np.full(len(beats), np.nan)
        for i, b in enumerate(beats):
            a_, b_ = int((b - w) * fr), int((b + w) * fr) + 1
            if a_ < 0 or b_ > len(env): continue
            seg = env[a_:b_]; j = int(np.argmax(seg))
            if seg[j] > np.percentile(env, 75): offs[i] = (a_ + j) / fr - b
        ok_ = np.isfinite(offs); drift = False
        if ok_.sum() > 8:
            offs = np.interp(np.arange(len(beats)), np.where(ok_)[0], offs[ok_]); offs = median_filter(offs, size=9, mode="nearest")
            follow = beats + offs
            if np.all(np.diff(follow) > 0.5 * period) and kick_share(follow) > kick_share(beats) + 0.05: beats = follow; drift = True
        eighth = np.sort(np.concatenate([beats, (beats[:-1] + beats[1:]) / 2])); e8 = np.array([np.min(np.abs(eighth - p)) for p in pk]) if len(pk) else np.array([1.0])
        ke = np.array([np.min(np.abs(beats - p)) for p in kp_]) if len(kp_) else np.array([1.0])
        starts = []
        lp = os.path.join(stage, lab + ".lyrics.json"); sp = os.path.join(stage, lab + ".stage.json")
        if os.path.exists(lp): starts = [(l["t"], kind_of(l["section"])) for l in json.load(open(lp, encoding="utf-8"))["lines"] if l.get("section")]
        if not starts and os.path.exists(sp): starts = [(float(s_["t"]), kind_of(s_.get("kind") or s_.get("name"))) for s_ in json.load(open(sp, encoding="utf-8")).get("sections", []) if s_.get("t") is not None]
        best = None
        for ph in range(4):
            db = beats[ph::4]
            err = np.median([min(abs(t - d) for d in db) / period for t, _ in starts if t > 0.5] or [0])
            kk = np.mean([kick[min(len(kick) - 1, int(d * 50))] for d in db])
            sc = err - 0.5 * kk
            if best is None or sc < best[0]: best = (sc, ph)
        downs = beats[best[1]::4]
        secs = []
        for t, kind in starts:
            d = downs[np.argmin(np.abs(downs - t))]
            if abs(d - t) <= 2 * period: t = float(d)
            if secs and secs[-1]["kind"] == kind: continue
            secs.append(dict(t=round(t, 3), kind=kind))
        if secs and secs[0]["kind"] != "intro" and secs[0]["t"] > 2: secs.insert(0, dict(t=0.0, kind="intro"))
        if secs: secs[0]["t"] = 0.0
        for i, sct in enumerate(secs): sct["e"] = secs[i + 1]["t"] if i + 1 < len(secs) else round(dur, 3)
        h10 = SR // 10; n = len(inst) // h10
        rms = np.sqrt(np.mean(inst[:n * h10].reshape(n, h10) ** 2, axis=1)); rms = uniform_filter1d(rms, 5); rms = rms / (rms.max() + 1e-9)
        method = "comb on Demucs drums onset envelope (bpm +-3 % of the catalog's)" + (", beats follow onsets (drift)" if drift else ", constant tempo") + (", half-beat phase moved onto the kick" if half_shift else "") + (", librosa DP beats (tempo varies)" if use_dp else "")
        out = dict(version=1, id=lab, duration=round(dur, 4), bpm=round(60 / float(np.median(np.diff(beats))), 4), beats=[round(float(b), 4) for b in beats],
                   downbeats=[round(float(d), 4) for d in downs], meter=4, sections=[dict(t=s_["t"], e=s_["e"], kind=s_["kind"]) for s_ in secs],
                   energy=dict(fps=10, values=[round(float(v), 3) for v in rms]),
                   onsets=dict(fps=50, kick=[round(float(v), 3) for v in kick], snare=[round(float(v), 3) for v in snare]),
                   confidence=round(conf, 3), fit=dict(method=method, comb_peak_over_mean=round(conf_ratio, 2), onset_peaks=int(len(pk)), onset_peaks_on_eighth_grid_40ms=round(float((e8 < 0.04).mean()), 3),
                                                       median_onset_err_to_eighths_ms=round(float(np.median(e8)) * 1000, 1), kick_peaks=int(len(kp_)), kick_peaks_on_beat_40ms=round(float((ke < 0.04).mean()), 3),
                                                       median_kick_err_ms=round(float(np.median(ke)) * 1000, 1), catalog_bpm=BPM0), generator="kotone-beats@3")
        with open(out_path, "w", encoding="utf-8", newline="\n") as f: json.dump(out, f, separators=(",", ":"))
        print(lab, "bpm", out["bpm"], "(song", BPM0, ") first downbeat", out["downbeats"][0], "conf", out["confidence"],
              "kick on beat", out["fit"]["kick_peaks_on_beat_40ms"], method, "sections", [(s_["kind"], s_["t"]) for s_ in secs], flush=True)
