# Starline Songs

© 2026 Bui Cong Nguyen · solluxlabs.com

The song library of [Starline](https://buicongnguyen.github.io/3D_game_scene/)'s Sing & Play: original songs made with
ACE-Step 1.5, each with its beat grid, lyric timings and mouth curves. GitHub Pages serves it at
**https://buicongnguyen.github.io/starline-songs/**, the game's own origin, so the game reads it like its own files
(Web Audio and video recording take the sound as they do for a built-in song).

Most songs come from the Avatar Studio library (its live `public/songs/`, copied as they are). The repo is meant to be
shared by Avatar Studio later too; the studio itself does not read it yet.

## Layout

```
index.json                       the catalog the game reads (version 1)
songs/<id>/<id>.<ver>.m4a        the song (AAC-LC, see Audio)
songs/<id>/<id>.<ver>.beats.json     beat grid: beats, downbeats, sections, energy, kick/snare onsets (version 1)
songs/<id>/<id>.<ver>.lyrics.json    sung lines with word timings and section labels (version 1; not on instrumentals)
songs/<id>/<id>.<ver>.mouth.json     mouth curves of the vocal stem: open / pucker at 25 fps (version 2; not on instrumentals)
songs/<id>/<id>.<ver>.stage.json     the studio's section plan (Avatar Studio songs)
index.html                       a page that lists the songs with players
tools/                           build, beat and check scripts (not published)
```

Files are immutable: `<ver>` is a short hash of all of a song's files, so a changed file gives the song a new version
and new names, and nothing is ever edited in place. A cached copy is therefore always exact.

### index.json, per song

`id`, `ver`, `kind` (`song`, or `hum` for Kotone's loop), `title`, `lang` (`en` / `vi` / `ko`; none on instrumentals),
`instrumental` (danced only: no mic, no singing mouth, no caption), `dance` (bpm 90 and up), `mood`, `style` (the Dance
choice a song starts with: `mix`, `kpop`, `cute`, `hiphop`; slow songs `cute`), `bpm`, `offset`, `key` (when known),
`duration`, `bars`, `bytes` (audio), `totalBytes` (all its files), `sha256` (audio), `lufs`, `truePeakDb`, `gainDb`
(play-time level to -16 LUFS), `base` (`songs/<id>/`), `files` {`audio`, `beats`, `lyrics`, `mouth`, `stage`},
`variantOf` (another arrangement of that song), `supersedes`, `singer` (whose song it is: `night-star` = the Night Star's show sings it), `description`, `credit`, `licence`, `source`
(how it was generated), `origin` (`avatar-studio` or `starline`).

## Audio

- **Encode rule:** a song's `.m4a` is **AAC-LC 160 kbps, 44.1 kHz stereo, made once from its WAV master** (ffmpeg's AAC
  encoder, moov first). A song is never re-encoded from another lossy file.
- The Avatar Studio songs are already in the studio's format (vocal songs AAC-LC 160 kbps, instrumentals AAC-LC
  128 kbps, 44.1 kHz): they are **copied byte for byte** and checked against the studio's SHA-256. No generation loss.
- Golden Rails (EN / VI) and Kotone's hum were encoded from their ACE-Step WAV masters at 160 kbps, loudness matched to
  -16 LUFS (the hum: its 8-bar loop with a 0.25 s pad each side, loopStart / loopEnd in the catalog).
- Levels are not changed in the files; `gainDb` in the catalog brings each song to -16 LUFS when it plays.

## Data files

- `beats.json`: `python tools/make_beats.py .tools/stage` (Demucs drums stem, a constant-tempo comb within 3 % of the
  song's measured bpm, the half-beat and drift checks, the downbeat phase that best meets the section starts). The
  method that made Golden Rails' beats; CPU is fine.
- `lyrics.json` / `mouth.json`: carried from the Avatar Studio (same formats as the game reads). `tools/build.py publish`
  checks every lyric line (words in order inside their line, inside the song) and how well the words meet the mouth
  curve, and fixes a line whose times do not match its words.
- `python tools/check.py` (also run by the deploy) checks index.json against `songs/`.

## Adding a song

1. Put its files in `.tools/stage/` (ignored): `<id>.m4a` encoded with
   `python tools/build.py encode <master.wav> .tools/stage/<id>.m4a` (or copied from the studio as it is), `<id>.lyrics.json`,
   `<id>.mouth.json`, and `<id>.song.json` (`id`, `title`, `lang`, `instrumental`, `mood`, `bpm`, `offset`, `duration`,
   `licence`, `source`, `origin`). Only the staged songs are added or updated; the others in index.json stay (`--remove <id>` takes one out). An updated
   song keeps its id and its place in the catalog and gets a new version (new file names; the old files leave `songs/` and stay in
   git history).
2. `python tools/make_beats.py .tools/stage <id>`
3. `python tools/build.py publish` (writes `songs/<id>/`, `index.json` and the table below), then `python tools/check.py`.
4. Commit and push `main`: the Pages workflow deploys it, and the game lists it at its next start.

## Catalog

<!-- catalog -->
| # | id | title | lang | group | bpm | length | audio MB | all files MB |
|---|---|---|---|---|---|---|---|---|
| 1 | `morning-hands` | Morning Hands | en | dance | 95 | 2:49 | 3.47 | 3.63 |
| 2 | `tung-ngay-nho` | Từng Ngày Nhỏ | vi | dance | 100 | 2:40 | 3.33 | 3.48 |
| 3 | `still-a-good-day` | Still a Good Day | en | dance | 100 | 2:47 | 3.48 | 3.63 |
| 4 | `ngay-nao-cung-vui` | Ngày Nào Cũng Vui | vi | dance | 95 | 2:44 | 3.39 | 3.54 |
| 5 | `wake-up-new-day` | Wake Up, New Day | en | dance | 105 | 2:47 | 3.47 | 3.63 |
| 6 | `chao-ngay-moi` | Chào Ngày Mới | vi | dance | 100 | 2:42 | 3.36 | 3.50 |
| 7 | `sun-is-rising-so-am-i` | Sun Is Rising, So Am I | en | dance | 107 | 3:05 | 3.82 | 3.99 |
| 8 | `byeolkkaji-jarana` | 별까지 자라나 | ko | dance | 97 | 2:59 | 3.71 | 3.87 |
| 9 | `mo-that-xa` | Mơ Thật Xa | vi | dance | 104 | 2:59 | 3.68 | 3.85 |
| 10 | `open-the-window-en` | Open the Window | en | dance | 126 | 2:42 | 3.33 | 3.48 |
| 11 | `open-the-window-vi` | Mở Cửa Ra Đi | vi | dance | 126 | 2:42 | 3.33 | 3.48 |
| 12 | `sunny-little-days-en` | Sunny Little Days | en | dance | 115 | 2:41 | 3.33 | 3.48 |
| 13 | `sunny-little-days-vi` | Ngày Nắng Xinh Xinh | vi | dance | 114 | 2:43 | 3.38 | 3.53 |
| 14 | `breathe-easy-en` | Breathe Easy | en | dance | 97 | 2:40 | 3.33 | 3.47 |
| 15 | `breathe-easy-vi` | Thở Nhẹ Thôi | vi | dance | 95 | 2:40 | 3.32 | 3.46 |
| 16 | `night-star-en` | Night Star | en | dance | 102 | 2:40 | 3.27 | 3.42 |
| 17 | `night-star-vi` | Ngôi Sao Đêm | vi | dance | 105 | 2:40 | 3.29 | 3.44 |
| 18 | `little-lantern-en` | Little Lantern | en | dance | 104 | 2:17 | 2.80 | 2.91 |
| 19 | `little-lantern-vi` | Chiếc Đèn Nhỏ | vi | dance | 102 | 2:22 | 2.90 | 3.02 |
| 20 | `open-the-window-slow-en` | Open the Window (slow) (another arrangement of open-the-window-en) | en | dance | 100 | 2:45 | 3.40 | 3.54 |
| 21 | `golden-rails-en` | Golden Rails | en | slow | 87 | 1:28 | 1.81 | 1.89 |
| 22 | `golden-rails-vi` | Đường Ray Vàng | vi | slow | 85 | 1:28 | 1.82 | 1.90 |
| 23 | `slow-light` | Slow Light | en | slow | 74 | 2:59 | 3.68 | 3.85 |
| 24 | `small-steps` | Small Steps | en | slow | 82 | 2:41 | 3.34 | 3.49 |
| 25 | `nhip-cham` | Nhịp Chậm | vi | slow | 72 | 2:28 | 3.05 | 3.18 |
| 26 | `hold-the-evening` | Hold the Evening | en | slow | 74 | 2:47 | 3.43 | 3.59 |
| 27 | `softly-brave` | Softly Brave | en | slow | 84 | 2:37 | 3.25 | 3.39 |
| 28 | `tay-trong-tay` | Tay Trong Tay | vi | slow | 68 | 2:26 | 3.00 | 3.13 |
| 29 | `loi-chua-noi` | Lời Chưa Nói | vi | slow | 66 | 3:19 | 4.09 | 4.27 |
| 30 | `giai-thuong-cua-minh` | Giải Thưởng Của Mình | vi | slow | 68 | 3:18 | 4.07 | 4.25 |
| 31 | `me-van-cho-o-cong` | Mẹ Vẫn Chờ Ở Cổng | vi | slow | 80 | 3:15 | 4.04 | 4.22 |
| 32 | `light-left-on` | Light Left On | en | slow | 64 | 3:41 | 4.55 | 4.75 |
| 33 | `same-road-home` | Same Road Home | en | slow | 68 | 2:46 | 3.41 | 3.56 |
| 34 | `minh-ve-chung-duong` | Mình Về Chung Đường | vi | slow | 69 | 2:35 | 3.18 | 3.32 |
| 35 | `across-the-mountains` | Across the Mountains | en | slow | 76 | 3:29 | 4.28 | 4.47 |
| 36 | `soft-rain-afternoon` | Soft Rain Afternoon | en | slow | 70 | 2:44 | 3.41 | 3.56 |
| 37 | `same-old-bench` | Same Old Bench | en | slow | 85 | 2:40 | 3.31 | 3.46 |
| 38 | `tach-tra-chieu` | Tách Trà Chiều | vi | slow | 70 | 2:44 | 3.36 | 3.50 |
| 39 | `noeulbit-maeum` | 노을빛 마음 | ko | slow | 74 | 2:48 | 3.47 | 3.62 |
| 40 | `golmok-kkeut-chingu` | 골목 끝 친구 | ko | slow | 82 | 2:44 | 3.39 | 3.54 |
| 41 | `achim-haetsal-han-jan` | 아침 햇살 한 잔 | ko | slow | 68 | 2:47 | 3.47 | 3.62 |
| 42 | `trong-ba-lo-co-me` | Trong Ba Lô Có Mẹ | vi | slow | 69 | 3:46 | 4.66 | 4.87 |
| 43 | `loi-cha-it-lam` | Lời Cha Ít Lắm | vi | slow | 72 | 3:39 | 4.50 | 4.70 |
| 44 | `mot-chut-nay-mot-chut-kia` | Một Chút Này, Một Chút Kia | vi | slow | 84 | 3:54 | 4.83 | 5.05 |
| 45 | `dingdong-hello` | 딩동 Hello | ko | slow | 73 | 2:46 | 3.53 | 3.68 |
| 46 | `tach-tra-chieu-piano` | Tách Trà Chiều (Piano) (another arrangement of tach-tra-chieu) | vi | slow | 70 | 2:49 | 3.47 | 3.63 |
| 47 | `delight` | Delight | - | instrumental | 108 | 1:33 | 1.58 | 1.64 |
| 48 | `inspire` | Inspire | - | instrumental | 116 | 1:35 | 1.60 | 1.67 |
| 49 | `smooth` | Smooth | - | instrumental | 85 | 1:36 | 1.61 | 1.67 |
| 50 | `glow` | Glow | - | instrumental | 124 | 1:29 | 1.56 | 1.62 |
| 51 | `breeze` | Breeze | - | instrumental | 95 | 1:36 | 1.66 | 1.72 |
| 52 | `night-drive` | Night Drive | - | instrumental | 100 | 1:31 | 1.56 | 1.62 |
| 53 | `kotone-hum` | Kotone Hum | - | loop | 84 | 0:23 | 0.49 | 0.71 |

53 entries, 177.5 MB in all.
<!-- /catalog -->

## GitHub Pages

Push to `main` runs `.github/workflows/pages.yml` (check the catalog, then deploy `index.html`, `index.json`, `songs/`).
Pages must be set to the Actions source once:

```
gh api -X POST repos/buicongnguyen/starline-songs/pages -f build_type=workflow
```

(if Pages already exists: `gh api -X PUT repos/buicongnguyen/starline-songs/pages -f build_type=workflow`).

## Licence

Copyright (c) 2026 Bui Cong Nguyen (solluxlabs.com). All rights reserved. Music made with ACE-Step 1.5. See `LICENSE`.
