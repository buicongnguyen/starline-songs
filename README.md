# Starline Songs

© 2026 Bui Cong Nguyen · solluxlabs.com

The song library of [Starline](https://buicongnguyen.github.io/3D_game_scene/)'s Sing & Play: original songs made with
ACE-Step 1.5, each with its beat grid, lyric timings and mouth curves. GitHub Pages serves it at
**https://buicongnguyen.github.io/starline-songs/**, the game's own origin, so the game reads it like its own files
(Web Audio and video recording take the sound as they do for a built-in song).

The same address is also a **music player** for people: Play all, shuffle, repeat, favourites, lyrics, and it keeps
playing with the phone locked (see [Player](#player)).

Most songs come from the Avatar Studio library (its live `public/songs/`, copied as they are). The repo is meant to be
shared by Avatar Studio later too; the studio itself does not read it yet.

## Layout

```
index.json                           the catalog the game reads (version 1)
songs/<id>/<id>.<ver>.m4a            the song (AAC-LC, see Audio)
songs/<id>/<id>.<ver>.beats.json     beat grid: beats, downbeats, sections, energy, kick/snare onsets (version 1)
songs/<id>/<id>.<ver>.lyrics.json    sung lines with word timings and section labels (version 1; not on instrumentals)
songs/<id>/<id>.<ver>.mouth.json     mouth curves of the vocal stem: open / pucker at 25 fps (version 2; not on instrumentals)
songs/<id>/<id>.<ver>.stage.json     the studio's section plan (Avatar Studio songs)
recipes/<id>.json                    how each song is made: source + hash, take, joins, master preset, encode, history
index.html                           the player page (see Player)
player/app.js, player/style.css      the player (plain JS / CSS, no build step)
player/icons/, player/art/           app icons and lock-screen artwork (made by tools/player_icons.py)
manifest.webmanifest, sw.js          home-screen install and the offline page shell
tools/                               the pipeline (not published): songs.py + songlib/, pipeline.json, lyric-fixes.json
```

Files are immutable: `<ver>` is a short hash of all of a song's files, so a changed file gives the song a new version
and new names, and nothing is ever edited in place. A cached copy is therefore always exact. Only the player page (`index.html`, `player/`,
`manifest.webmanifest`, `sw.js`), `index.json`, `songs/`, `LICENSE` and this README are deployed; `recipes/` and `tools/`
stay in the repo.

### index.json, per song

`id`, `ver`, `kind` (`song`, or `hum` for Kotone's loop), `title`, `lang` (`en` / `vi` / `ko`; none on instrumentals),
`instrumental` (danced only: no mic, no singing mouth, no caption), `dance` (bpm 90 and up), `mood`, `style` (the Dance
choice a song starts with: `mix`, `kpop`, `cute`, `hiphop`; slow songs `cute`), `bpm`, `offset`, `key` (when known),
`duration`, `bars`, `bytes` (audio), `totalBytes` (all its files), `sha256` (audio), `lufs`, `truePeakDb`, `gainDb`
(play-time level to -16 LUFS), `base` (`songs/<id>/`), `files` {`audio`, `beats`, `lyrics`, `mouth`, `stage`},
`variantOf` (another arrangement of that song), `supersedes`, `singer` (whose song it is: `night-star` = the Night Star's
show sings it), `description`, `lyricsNote`, `credit`, `licence`, `source` (how it was generated), `origin`
(`avatar-studio` or `starline`), `master` (a Starline song's mastering preset: `raw`, `light`, `warm`).

## Audio

- **Encode rule:** a song's `.m4a` is **AAC-LC 160 kbps, 44.1 kHz stereo, made once from its lossless master** (ffmpeg's
  AAC encoder, moov first). A song is never re-encoded from another lossy file: a re-master starts again from the WAV.
  ffmpeg writes the encoder's 1024-sample priming as an edit list, so browsers play the master's sample 0 at 0 s and the
  timing files (made on the master's clock) match.
- **Avatar Studio songs** are already in the studio's format (vocal songs AAC-LC 160 kbps, instrumentals 128 kbps,
  44.1 kHz): they are **copied byte for byte** and checked against the studio's SHA-256. No generation loss. Their
  mastering is the studio's (`master` absent in the catalog).
- **Starline songs** are mastered here from their WAV masters with a preset (below), to **-16 LUFS** and at most
  **-1 dBTP** measured on the `.m4a`. `gainDb` in the catalog brings any song to -16 LUFS when it plays (the studio songs
  sit near -14 LUFS); it never boosts a song past its true-peak headroom.

### Master presets

Named in `tools/pipeline.json` (`presets`); a recipe names one, and the catalog's `master` says which a version has.

| preset | chain | finish |
|---|---|---|
| `raw` | none | -16 LUFS, sample-peak limiter at -3 dBFS (`legacy`: how every Starline song was made until 2026-11-29; kept unchanged so those versions rebuild byte for byte) |
| `light` | 30 Hz high-pass, -1 dB at 300 Hz (Q 1), +1 dB shelf above 10 kHz, glue compression 1.8:1 (attack 30 ms, release 200 ms, threshold -20 dBFS) | `true-peak` |
| `warm` | `light` plus a +2.5 dB low shelf below 120 Hz (the owner's pick 2026-11-29; every Starline song since) | `true-peak` |

`true-peak` finish: linear gain to -16 LUFS, then a look-ahead limiter on the 4x oversampled peak at -1.5 dBTP, only
where a peak passes it (gain down before the peak, 100 ms release), loudness re-matched; if the AAC file still comes out
above -1 dBTP the ceiling steps down and the file is made again from the WAV. The chain's filters keep every sample in
place (the build stops if the length changes), so a re-mastered song keeps its lyrics, mouth and beat timings.

A new preset: add it to `pipeline.json` with a note, add a row here. Changing an existing preset changes the sound of
every song re-built with it: make a new name instead.

## Recipes

`recipes/<id>.json` records how a song is made, so any version can be made again exactly (`songs.py verify`):

- `meta`: the catalog fields that are not measured (title, lang, mood, style, key, singer, description, lyricsNote,
  licence, source, origin, bpm / offset).
- `take`: the generation (model, label, seed, plan, caption, bpm, key, duration, steps, generation log) and its WAV
  (`audio`: path + sha256).
- `joins`: the steps from the take to the lossless master (whistle / instrument intros and outros on whole bars, repaint
  splices), each with its input files (path + sha256) and settings (`tools/songlib/joins.py`).
- `source`: **the lossless master the encode starts from** (path, sha256, pcmSha256 of its samples, rate, frames); its
  copy in the masters store is `{masters}/<id>/<id>.<first 12 hex of sha256>.wav`.
- `master` (preset), `encode` (the comment tag, part of the file's bytes), `timing` (where lyrics / mouth / beats come
  from: `{"from": "published"}` keeps the current version's files), `history` (every published version: ver, date,
  preset, audio sha256, LUFS, true peak).

Paths start with a root name: `{game}` (the Starline repo, where the ACE-Step batches live under `.tools/`),
`{studio}` (the Avatar Studio's `public/songs`), `{masters}` (the masters store, `.masters/` in this repo, not in git).
`tools/pipeline.json` sets them; `STARLINE_GAME`, `STARLINE_STUDIO`, `STARLINE_MASTERS` override them.

The batches' WAVs live in ignored scratch folders. `python tools/songs.py keep-masters` copies every song's lossless
master into the store (named by its hash); a build finds it there when the scratch copy is gone.

## Tools

Run with a Python that has `tools/requirements.txt` (the ACE-Step demucs venv has all of them:
`C:\Users\n\ace-step\demucs-venv\Scripts\python.exe`). CPU only. The stage folder (`.tools/stage`, or `--stage`) is
ignored scratch.

```
python tools/songs.py status                       every song: version, kind, preset, whether its source is there
python tools/songs.py build <id ...> [--preset P]  recipe -> stage: master -> preset -> ONE encode, timing files, song.json
python tools/songs.py beats [id ...]               beats.json for staged songs without one (Demucs on CPU, ~1 min a song)
python tools/songs.py publish                      stage -> songs/, index.json, README table, recipe history
python tools/songs.py check                        what CI checks (tools/check.py)
python tools/songs.py verify <id ...|--all>        make the published version again and compare the bytes
python tools/songs.py encode <wav> <out.m4a> --preset warm     one file, e.g. for a listening A/B
python tools/songs.py timing <new.m4a> <old.m4a>   same length and offset?
python -m unittest discover -s tools/tests         the pipeline's unit tests (after changing tools/songlib)
```

`publish` checks everything before it writes anything (a bad song stops it with the repo unchanged) and is idempotent.
Each step is one module in `tools/songlib/` (its docstring says what it does): `config`, `files`, `recipe`, `joins`,
`audio`, `master`, `encode`, `timing`, `lyrics`, `beats`, `stage`, `catalog`, `publish`, `check`.

### Add a song

1. Make the take (song-making skill) and, after the owner's pick, its lyric timings and mouth curves on the take's WAV
   (Avatar Studio lyric-timing + sing-envelope). Intros / outros: join them on whole bars (`joins.py`: `prepend`,
   `overlay-end`, `splice`; `shift_lyrics` / `shift_mouth` / `whistle_pucker` move the timing files to match) and keep
   the joined WAV as the master.
2. Write `recipes/<id>.json` (copy a recipe of the same kind, e.g. `night-star-en.json` or `little-lantern-vi.json`):
   `meta` (with `"bpm": "beats", "offset": "beats"` to take them from the beat grid), `take`, `joins`, `source` (path
   and `sha256`; the build checks it), `"master": {"preset": "warm"}`, `"encode": {"comment": ...}`, and `timing` naming
   the files: `{"lyrics": {"path": ..., "sha256": ...}, "mouth": {...}, "made": "how"}`; no `history` (publish writes it).
3. `songs.py build <id>`, `songs.py beats <id>`, listen to `.tools/stage/<id>.m4a`, then `songs.py publish` and
   `songs.py check`. New songs go to the end of their group (dance, slow, instrumental) in the catalog.
4. Commit `songs/`, `index.json`, `README.md`, `recipes/<id>.json`; push `main` (the Pages workflow deploys it, the game
   lists it at its next start). Then `songs.py keep-masters <id>`.

### Re-master a song (same take, other preset)

`songs.py build <id ...> --preset warm`, listen, `songs.py publish`, `songs.py check`. The build checks that the new file
has the published version's sample count and offset (`timing.py`: decoded length and a cross-correlation at lag 0), so the
timing files stay as they are; publish records the preset in the recipe's `master` and `history`. The song keeps its id
and its catalog place and gets a new version.

### Replace a take

Point the recipe at the new take: `take`, `joins`, `source` (new path + sha256 + pcmSha256), `timing` (the new take's
lyrics / mouth files), and `meta` bpm / offset `"beats"` (the new take's grid). Keep `history`: it is the song's, not the
take's. Then build, beats (`--force`: the old grid belongs to the old take), publish.
A lyric fix in `tools/lyric-fixes.json` written for the old take stops the publish (its words no longer match): remove or
redo it.

### Fix lyric timing

`tools/lyric-fixes.json` holds word times (per song, per line index: `[word, t, e]`) that replace a failed alignment,
and a `why` that the catalog's `lyricsNote` shows. `publish` applies them, then checks every line (words in order inside
their line, inside the song) and reports how well words meet the mouth curve. To fix a published song's timing without a
new audio file: add the fix, `songs.py build <id>` (same preset: same audio), `songs.py publish`.

## Data files

- `beats.json`: `songs.py beats` (Demucs drums stem, a constant-tempo comb within 3 % of the song's bpm, the half-beat
  and drift checks, the downbeat phase that best meets the section starts; generator `kotone-beats@3`).
- `lyrics.json` / `mouth.json`: made on the take's WAV (Avatar Studio formats, as the game reads them).
- `python tools/check.py` (also run by the deploy) checks index.json against `songs/` and `recipes/`: files, versions,
  sizes, formats, line and beat order, levels of the Starline songs, and that every song's recipe names its current
  version.

## Catalog

<!-- catalog -->
| # | id | title | lang | group | master | bpm | length | audio MB | all files MB |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `morning-hands` | Morning Hands | en | dance | studio | 95 | 2:49 | 3.47 | 3.63 |
| 2 | `tung-ngay-nho` | Từng Ngày Nhỏ | vi | dance | studio | 100 | 2:40 | 3.33 | 3.48 |
| 3 | `still-a-good-day` | Still a Good Day | en | dance | studio | 100 | 2:47 | 3.48 | 3.63 |
| 4 | `ngay-nao-cung-vui` | Ngày Nào Cũng Vui | vi | dance | studio | 95 | 2:44 | 3.39 | 3.54 |
| 5 | `wake-up-new-day` | Wake Up, New Day | en | dance | studio | 105 | 2:47 | 3.47 | 3.63 |
| 6 | `chao-ngay-moi` | Chào Ngày Mới | vi | dance | studio | 100 | 2:42 | 3.36 | 3.50 |
| 7 | `sun-is-rising-so-am-i` | Sun Is Rising, So Am I | en | dance | studio | 107 | 3:05 | 3.82 | 3.99 |
| 8 | `byeolkkaji-jarana` | 별까지 자라나 | ko | dance | studio | 97 | 2:59 | 3.71 | 3.87 |
| 9 | `mo-that-xa` | Mơ Thật Xa | vi | dance | studio | 104 | 2:59 | 3.68 | 3.85 |
| 10 | `open-the-window-en` | Open the Window | en | dance | warm | 126 | 2:42 | 3.34 | 3.48 |
| 11 | `open-the-window-vi` | Mở Cửa Ra Đi | vi | dance | warm | 126 | 2:42 | 3.34 | 3.49 |
| 12 | `sunny-little-days-en` | Sunny Little Days | en | dance | warm | 115 | 2:41 | 3.33 | 3.47 |
| 13 | `sunny-little-days-vi` | Ngày Nắng Xinh Xinh | vi | dance | warm | 114 | 2:43 | 3.38 | 3.53 |
| 14 | `breathe-easy-en` | Breathe Easy | en | dance | warm | 97 | 2:40 | 3.33 | 3.47 |
| 15 | `breathe-easy-vi` | Thở Nhẹ Thôi | vi | dance | warm | 95 | 2:40 | 3.32 | 3.47 |
| 16 | `night-star-en` | Night Star | en | dance | warm | 102 | 2:40 | 3.28 | 3.42 |
| 17 | `night-star-vi` | Ngôi Sao Đêm | vi | dance | warm | 105 | 2:40 | 3.29 | 3.44 |
| 18 | `little-lantern-en` | Little Lantern | en | dance | warm | 104 | 2:17 | 2.80 | 2.92 |
| 19 | `little-lantern-vi` | Chiếc Đèn Nhỏ | vi | dance | warm | 102 | 2:22 | 2.89 | 3.02 |
| 20 | `open-the-window-slow-en` | Open the Window (slow) (another arrangement of open-the-window-en) | en | dance | warm | 100 | 2:45 | 3.39 | 3.54 |
| 21 | `golden-rails-en` | Golden Rails | en | slow | warm | 87 | 1:28 | 1.81 | 1.89 |
| 22 | `golden-rails-vi` | Đường Ray Vàng | vi | slow | warm | 85 | 1:28 | 1.82 | 1.90 |
| 23 | `slow-light` | Slow Light | en | slow | studio | 74 | 2:59 | 3.68 | 3.85 |
| 24 | `small-steps` | Small Steps | en | slow | studio | 82 | 2:41 | 3.34 | 3.49 |
| 25 | `nhip-cham` | Nhịp Chậm | vi | slow | studio | 72 | 2:28 | 3.05 | 3.18 |
| 26 | `hold-the-evening` | Hold the Evening | en | slow | studio | 74 | 2:47 | 3.43 | 3.59 |
| 27 | `softly-brave` | Softly Brave | en | slow | studio | 84 | 2:37 | 3.25 | 3.39 |
| 28 | `tay-trong-tay` | Tay Trong Tay | vi | slow | studio | 68 | 2:26 | 3.00 | 3.13 |
| 29 | `loi-chua-noi` | Lời Chưa Nói | vi | slow | studio | 66 | 3:19 | 4.09 | 4.27 |
| 30 | `giai-thuong-cua-minh` | Giải Thưởng Của Mình | vi | slow | studio | 68 | 3:18 | 4.07 | 4.25 |
| 31 | `me-van-cho-o-cong` | Mẹ Vẫn Chờ Ở Cổng | vi | slow | studio | 80 | 3:15 | 4.04 | 4.22 |
| 32 | `light-left-on` | Light Left On | en | slow | studio | 64 | 3:41 | 4.55 | 4.75 |
| 33 | `same-road-home` | Same Road Home | en | slow | studio | 68 | 2:46 | 3.41 | 3.56 |
| 34 | `minh-ve-chung-duong` | Mình Về Chung Đường | vi | slow | studio | 69 | 2:35 | 3.18 | 3.32 |
| 35 | `across-the-mountains` | Across the Mountains | en | slow | studio | 76 | 3:29 | 4.28 | 4.47 |
| 36 | `soft-rain-afternoon` | Soft Rain Afternoon | en | slow | studio | 70 | 2:44 | 3.41 | 3.56 |
| 37 | `same-old-bench` | Same Old Bench | en | slow | studio | 85 | 2:40 | 3.31 | 3.46 |
| 38 | `tach-tra-chieu` | Tách Trà Chiều | vi | slow | studio | 70 | 2:44 | 3.36 | 3.50 |
| 39 | `noeulbit-maeum` | 노을빛 마음 | ko | slow | studio | 74 | 2:48 | 3.47 | 3.62 |
| 40 | `golmok-kkeut-chingu` | 골목 끝 친구 | ko | slow | studio | 82 | 2:44 | 3.39 | 3.54 |
| 41 | `achim-haetsal-han-jan` | 아침 햇살 한 잔 | ko | slow | studio | 68 | 2:47 | 3.47 | 3.62 |
| 42 | `trong-ba-lo-co-me` | Trong Ba Lô Có Mẹ | vi | slow | studio | 69 | 3:46 | 4.66 | 4.87 |
| 43 | `loi-cha-it-lam` | Lời Cha Ít Lắm | vi | slow | studio | 72 | 3:39 | 4.50 | 4.70 |
| 44 | `mot-chut-nay-mot-chut-kia` | Một Chút Này, Một Chút Kia | vi | slow | studio | 84 | 3:54 | 4.83 | 5.05 |
| 45 | `dingdong-hello` | 딩동 Hello | ko | slow | studio | 73 | 2:46 | 3.53 | 3.68 |
| 46 | `tach-tra-chieu-piano` | Tách Trà Chiều (Piano) (another arrangement of tach-tra-chieu) | vi | slow | studio | 70 | 2:49 | 3.47 | 3.63 |
| 47 | `delight` | Delight | - | instrumental | studio | 108 | 1:33 | 1.58 | 1.64 |
| 48 | `inspire` | Inspire | - | instrumental | studio | 116 | 1:35 | 1.60 | 1.67 |
| 49 | `smooth` | Smooth | - | instrumental | studio | 85 | 1:36 | 1.61 | 1.67 |
| 50 | `glow` | Glow | - | instrumental | studio | 124 | 1:29 | 1.56 | 1.62 |
| 51 | `breeze` | Breeze | - | instrumental | studio | 95 | 1:36 | 1.66 | 1.72 |
| 52 | `night-drive` | Night Drive | - | instrumental | studio | 100 | 1:31 | 1.56 | 1.62 |
| 53 | `kotone-hum` | Kotone Hum | - | loop | raw | 84 | 0:23 | 0.49 | 0.71 |

53 entries, 177.5 MB in all.
<!-- /catalog -->

## GitHub Pages

Push to `main` runs `.github/workflows/pages.yml` (check the catalog and the player's files, then deploy the player page,
`index.json`, `songs/`). A new file the page needs must sit in a folder the workflow's `cp` line copies (`check.py` says
so when it does not).
Pages must be set to the Actions source once:

```
gh api -X POST repos/buicongnguyen/starline-songs/pages -f build_type=workflow
```

(if Pages already exists: `gh api -X PUT repos/buicongnguyen/starline-songs/pages -f build_type=workflow`).

## Player

`index.html` + `player/app.js` + `player/style.css`: plain HTML / CSS / JS, no build step. Open
https://buicongnguyen.github.io/starline-songs/ on a phone and use it as a playlist.

- **Play all** plays the current tab in order (or shuffled); tap a song to play the tab from there (tap the playing one to
  pause). **Shuffle** deals the tab again in a new order (never the same song twice in a row at the wrap); **Repeat**
  cycles all / one / off (off stops after the last song). Prev (restarts the song after 3 s), Play / Pause, Next, a seek
  bar with times; volume on mouse devices (phones use their own buttons).
- **Tabs**: All · English · Tiếng Việt · 한국어 · Instrumental · Favourites, each with its count. ♥ on a song adds it to
  Favourites.
- **Catalog**: the list is read from `index.json` at every open, so a new song shows up by itself. Only entries of kind
  `song` are listed (Kotone's hum loop and any other kind stay out), instrumentals included, in catalog order. Each song
  plays at its `gainDb` (all at -16 LUFS; not on iPhone, where a page cannot set the volume).
- **Lock screen / background**: one `<audio>` element plays the songs one after another, so playback goes on with the
  screen locked or the browser in the background. The Media Session API gives the lock screen the title, the artist
  "Starline · Bui Cong Nguyen", artwork (`player/art/<all|en|vi|ko|inst>-512.jpg`, one colour per language) and
  play / pause / previous / next / seek. There are deliberately no 10-second skip handlers: with them iOS shows skips
  instead of previous / next.
- **Next song**: about 25 s before the end the next song's file starts loading (a second, silent audio element), so the
  change is quick; not gapless.
- **Lyrics**: the Lyrics button opens the song's `lyrics.json` with the current line highlighted and its words lit as
  they are sung; tap a line to jump there. Instrumentals say so.
- **Per device** (`localStorage`, keys `starline-player:*`; the player still works when storage is blocked):
  favourites, the last song + position + its queue (shown paused at the next open; Play goes on from there), shuffle,
  repeat, volume, tab, lyrics on / off.
- **Install**: `manifest.webmanifest` + icons (Add to Home Screen on iPhone, Install app on Android / desktop Chrome).
  `sw.js` caches only the page shell (the page, the player, the icons and artwork, `index.json`) network first, so the
  player opens offline and an update shows at the next open. **Songs are not cached for offline**: their requests go
  straight to the network (no "Save offline" button; caching ranged audio requests in a service worker is fragile,
  above all on iPhone).
- Light / dark follows the system. Keyboard (desktop): Space or K play / pause, ← / → seek 5 s, N / P next / previous.
- `window.starlinePlayer.state()` shows the player's state (queue, current song, preload) for tests and the console.
- Icons and artwork: `python tools/player_icons.py` (Pillow) draws them again; the files are committed.
- Checks: `tools/check.py` also checks the player's files (every file in `sw.js`'s `SHELL`, the manifest's icons,
  `index.html`'s local links, and that the workflow copies them). The player was tested in Chrome (phone 390 x 844 and
  360 x 740, desktop 1280 x 800) and WebKit (layout) against a local server with byte ranges, as GitHub Pages has
  (`python -m http.server` has none, and Chrome cannot seek audio without them).

## Licence

Copyright (c) 2026 Bui Cong Nguyen (solluxlabs.com). All rights reserved. Music made with ACE-Step 1.5. See `LICENSE`.
