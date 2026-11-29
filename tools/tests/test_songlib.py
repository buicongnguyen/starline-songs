# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Unit tests of the song pipeline's logic (tools/songlib).   python -m unittest discover -s tools/tests   (the demucs
venv: numpy / scipy / soundfile / pyloudnorm / imageio-ffmpeg). Temp files under .tools/tmp (ignored). The byte-exact
rebuilds are checked by `songs.py verify --all`, not here."""
import json, os, shutil, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__)); TOOLS = os.path.dirname(HERE); ROOT = os.path.dirname(TOOLS)
sys.path.insert(0, TOOLS)
import numpy as np  # noqa: E402
from songlib import audio, catalog, check, config, files, joins, lyrics, master, publish  # noqa: E402

TMP = os.path.join(ROOT, ".tools", "tmp")


def tmpdir():
    os.makedirs(TMP, exist_ok=True); return tempfile.mkdtemp(dir=TMP)


def old_norm(y, sr, target=-16.0, ceil_db=-3.0):
    """tools/build.py norm() as it was until 2026-11-29 (the legacy finish must stay operation-for-operation equal)."""
    import pyloudnorm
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


def files_bytes(p):
    with open(p, "rb") as f: return f.read()


def song(sr=48000, secs=6.0, seed=1):
    """Noise with a few loud clicks (inter-sample peaks), stereo float32."""
    r = np.random.default_rng(seed); n = int(sr * secs)
    x = (r.standard_normal((n, 2)) * 0.05).astype(np.float32)
    for t in (0.5, 2.0, 4.1):
        i = int(t * sr)
        if i + 3 <= n: x[i:i + 3] = [[0.9, -0.85], [-0.9, 0.88], [0.7, -0.7]]
    return x


class Lyrics(unittest.TestCase):
    def test_note_once(self):
        self.assertEqual(lyrics.note_with("Own note.", "Why."), "Own note. Why.")
        self.assertEqual(lyrics.note_with("Own note. Why.", "Why."), "Own note. Why.")   # re-published: not twice
        self.assertEqual(lyrics.note_with(None, "Why."), "Why.")
        self.assertIsNone(lyrics.note_with(None, None))

    def test_fixes_idempotent_and_matched(self):
        lj = {"lines": [{"t": 1, "e": 2, "text": "a b", "words": [{"w": "a", "t": 1, "e": 1.5}, {"w": "b", "t": 1.5, "e": 2}]}]}
        fx = {"s": {"why": "re-timed", "lines": {"0": [["a", 1.2, 1.6], ["b", 1.6, 2.4]]}}}
        lyrics.apply_fixes("s", lj, fx); once = json.dumps(lj)
        lyrics.apply_fixes("s", lj, fx); self.assertEqual(json.dumps(lj), once)
        self.assertEqual((lj["lines"][0]["t"], lj["lines"][0]["e"]), (1.2, 2.4))
        bad = {"s": {"why": "x", "lines": {"0": [["z", 1, 2]]}}}
        with self.assertRaises(SystemExit): lyrics.apply_fixes("s", lj, bad)

    def test_lines_inside_and_in_order(self):
        w = lambda s, t, e: {"w": s, "t": t, "e": e}
        lj = {"lines": [{"t": 5, "e": 6, "text": "b", "words": [w("b", 5, 6)]}, {"t": 1, "e": 2, "text": "a", "words": [w("a", 1, 2)]},
                        {"t": 9.5, "e": 11, "text": "late", "words": [w("late", 9.5, 11)]}, {"t": 10.5, "e": 11, "text": "after", "words": [w("after", 10.5, 11)]}]}
        fixes = lyrics.fix_lines(lj, 10.0)
        self.assertEqual([l["text"] for l in lj["lines"]], ["a", "b", "late"])   # the line after the song's end went, order fixed
        self.assertEqual(lj["lines"][-1]["e"], 10.0)
        self.assertTrue(all(l["e"] > l["t"] for l in lj["lines"]), fixes)


class Catalog(unittest.TestCase):
    def test_gain(self):
        self.assertEqual(catalog.gain_db(-14.0, -1.9), -2.0)       # louder: always cut
        self.assertEqual(catalog.gain_db(-20.0, -3.0), 2.0)        # quiet: boost only up to the true-peak headroom (-1 dBTP)
        self.assertEqual(catalog.gain_db(-30.0, -20.0), 3.0)       # and never past the range
        self.assertEqual(catalog.gain_db(-16.1, -1.2), 0.1)

    def test_version(self):
        self.assertEqual(catalog.version({"audio": "a", "beats": "b"}), catalog.version({"beats": "b", "audio": "a"}))
        self.assertNotEqual(catalog.version({"audio": "a"}), catalog.version({"audio": "b"}))


class Audio(unittest.TestCase):
    def test_legacy_finish_is_the_old_code(self):
        x = song(); sr = 48000
        a, _ = old_norm(x, sr); b, rep = audio.legacy_finish(x, sr)
        self.assertTrue(rep["limited"]); self.assertEqual(a.dtype, b.dtype); self.assertTrue(np.array_equal(a, b))

    def test_tp_gain_bounded_and_smooth(self):
        sr = 48000; pk = np.full(sr, 0.5); pk[1000] = 2.0; pk[30000:30010] = 1.5; c = 10 ** (-1.5 / 20)
        g = audio.tp_gain(pk, c, sr, 1.5, 100.0)
        need = np.minimum(1.0, c / pk)
        self.assertTrue(np.all(g <= need + 1e-12))               # every peak under the ceiling
        self.assertTrue(np.all(g > 0) and np.all(g <= 1))
        L = int(round(0.0015 * sr)); self.assertLess(float(np.abs(np.diff(g)).max()), 1.0 / L + 1e-9)   # no gain step
        self.assertEqual(g[1000 - L - 1], 1.0); self.assertLess(g[1000 - L + 2], 1.0)   # the ramp starts L samples before the peak
        self.assertGreater(g[5000], g[1001])   # and recovers after it

    def test_tp_finish_meets_ceiling_and_loudness(self):
        x = song(secs=8.0); sr = 48000
        y, rep = audio.tp_finish(x, sr, -16.0, -1.5)
        self.assertTrue(rep["limited"])
        self.assertLessEqual(audio.true_peak_db(y), -1.5 + 0.01)
        self.assertAlmostEqual(audio.lufs(y, sr), -16.0, delta=0.06)
        self.assertEqual(len(y), len(x))

    def test_chain_keeps_length(self):
        x = song(secs=2.0)
        y = master.run_chain(x, 48000, config.preset("warm")["chain"])
        self.assertEqual(y.shape, x.shape)
        self.assertFalse(np.array_equal(x, y))


class Joins(unittest.TestCase):
    def test_prepend_and_overlay(self):
        d = tmpdir()
        try:
            sr = 48000; take = song(secs=12.0); clip = (np.random.default_rng(3).standard_normal((sr * 6, 2)) * 0.1).astype(np.float32)
            p = os.path.join(d, "clip.wav"); audio.write_float(p, clip, sr); ref = files.ref(p, root_names=False)
            bar = 4 * 60 / 120
            out = joins.apply(take, sr, [dict(op="prepend", clip=ref, seconds=2.0, levelRefBars=2, underDb=4.0, fadeInS=0.05, fadeOutS=0.2, bpm=120),
                                         dict(op="overlay-end", clip=ref, bars=2, overlapBars=1, levelRefBars=2, underDb=4.0, fadeInS=0.2, fadeOutS=0.5, bpm=120)])
            self.assertEqual(len(out), int(2.0 * sr) + len(take) + int(round(2 * bar * sr)) - int(round(bar * sr)))
            self.assertTrue(np.array_equal(out[int(2.0 * sr):int(2.0 * sr) + len(take) - int(round(bar * sr))], take[:len(take) - int(round(bar * sr))]))   # the take untouched
        finally:
            shutil.rmtree(d)

    def test_clip_at_another_rate_stops(self):
        d = tmpdir()
        try:
            p = os.path.join(d, "clip44.wav"); audio.write_float(p, np.zeros((44100, 2), np.float32), 44100)
            with self.assertRaises(SystemExit):
                joins.apply(song(secs=3.0), 48000, [dict(op="prepend", clip=files.ref(p, root_names=False), seconds=0.5, levelRefBars=1, underDb=4.0, fadeInS=0.05, fadeOutS=0.1, bpm=120)])
        finally:
            shutil.rmtree(d)


class Publish(unittest.TestCase):
    def setUp(self):
        self.d = tmpdir(); self.saved = {k: getattr(config, k) for k in ("ROOT", "SONGS", "INDEX", "RECIPES")}
        config.ROOT = self.d; config.SONGS = os.path.join(self.d, "songs"); config.INDEX = os.path.join(self.d, "index.json"); config.RECIPES = os.path.join(self.d, "recipes")
        self.st = os.path.join(self.d, "stage"); os.makedirs(self.st)

    def tearDown(self):
        for k, v in self.saved.items(): setattr(config, k, v)
        shutil.rmtree(self.d)

    def stage(self, sid, beats=True):
        with open(os.path.join(self.st, sid + ".m4a"), "wb") as f: f.write(sid.encode() * 100)
        files.write_json(os.path.join(self.st, sid + ".song.json"), dict(id=sid, title=sid, instrumental=True, bpm=100.0, offset=0.1, duration=20.0,
                                                                     origin="starline", lufs=-16.0, truePeakDb=-2.0, master="warm"))
        if beats: files.write_json(os.path.join(self.st, sid + ".beats.json"), dict(version=1, bpm=100.0, beats=[0.6 * i for i in range(30)], downbeats=[0.0, 2.4]), compact=True)

    def test_bad_song_writes_nothing(self):
        self.stage("good"); self.stage("bad", beats=False); files.write_json(os.path.join(self.st, "order.json"), ["good", "bad"])
        with self.assertRaises(SystemExit): publish.publish(self.st)
        self.assertFalse(os.path.exists(config.SONGS)); self.assertFalse(os.path.exists(config.INDEX))

    def test_idempotent_and_history(self):
        self.stage("one"); files.write_json(os.path.join(config.RECIPES, "one.json"), dict(recipe=1, id="one", kind="song", master={"preset": "raw"}))
        publish.publish(self.st, date="2026-11-29")
        first = files_bytes(config.INDEX); listing = sorted(os.listdir(os.path.join(config.SONGS, "one")))
        publish.publish(self.st, date="2026-11-30")
        self.assertEqual(files_bytes(config.INDEX), first); self.assertEqual(sorted(os.listdir(os.path.join(config.SONGS, "one"))), listing)
        r = files.read_json(os.path.join(config.RECIPES, "one.json"))
        self.assertEqual(len(r["history"]), 1); self.assertEqual(r["master"]["preset"], "warm"); self.assertNotIn(b"\r\n", first)


class Check(unittest.TestCase):
    def test_flags_wrong_total_and_missing_recipe(self):
        d = tmpdir()
        try:
            os.makedirs(os.path.join(d, "tools")); shutil.copyfile(os.path.join(TOOLS, "pipeline.json"), os.path.join(d, "tools", "pipeline.json"))
            os.makedirs(os.path.join(d, "songs", "a"))
            with open(os.path.join(d, "songs", "a", "a.v.m4a"), "wb") as f: f.write(b"x" * 10)
            dig = {"audio": check.sha(os.path.join(d, "songs", "a", "a.v.m4a"))}
            ver = catalog.version(dig); os.rename(os.path.join(d, "songs", "a", "a.v.m4a"), os.path.join(d, "songs", "a", f"a.{ver}.m4a"))
            e = dict(id="a", ver=ver, title="A", bpm=100, duration=10, base="songs/a/", files={"audio": f"a.{ver}.m4a"}, bytes=10, totalBytes=11,
                     sha256=dig["audio"], lufs=-16, truePeakDb=-2, gainDb=0)
            files.write_json(os.path.join(d, "index.json"), dict(version=1, songs=[e]))
            _, bad = check.check(d)
            self.assertTrue(any("totalBytes" in b for b in bad), bad); self.assertTrue(any("no recipes/a.json" in b for b in bad), bad)
        finally:
            shutil.rmtree(d)

    def test_site_files(self):
        self.assertEqual(check.site(), [])  # the repo's own player page
        d = tmpdir()
        try:
            for f in check.SITE: os.makedirs(os.path.dirname(os.path.join(d, f)), exist_ok=True)
            for f in ("player/app.js", "player/style.css"): open(os.path.join(d, f), "w").close()
            with open(os.path.join(d, "index.html"), "w") as f: f.write('<link href="player/style.css"><img src="player/gone.png"><a href="https://x.y/">x</a>')
            with open(os.path.join(d, "sw.js"), "w") as f: f.write("const SHELL = [\n  './',\n  'player/app.js',\n  'player/art/missing.jpg',\n];")
            files.write_json(os.path.join(d, "manifest.webmanifest"), {"icons": [{"src": "player/icons/i.png"}]})
            os.makedirs(os.path.join(d, ".github", "workflows"))
            with open(os.path.join(d, ".github", "workflows", "pages.yml"), "w") as f: f.write("cp -r index.html sw.js manifest.webmanifest _site/")
            bad = check.site(d)
            for want in ("player/gone.png", "player/art/missing.jpg", "player/icons/i.png", "does not copy player"):
                self.assertTrue(any(want in b for b in bad), (want, bad))
            self.assertFalse(any("x.y" in b for b in bad), bad)
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
