# © 2026 Bui Cong Nguyen · solluxlabs.com
"""The starline-songs pipeline, one module per step (the command line is tools/songs.py; README "Tools" has the how-to).

  config    tools/pipeline.json: roots ({game}, {studio}, {masters}), encode settings, loudness, master presets
  files     sha256 of files and samples, json read / write in the repo's formats, file references {path, sha256}
  recipe    recipes/<id>.json: how a song is made (source WAV + hash, take, joins, master preset, encode, timing files)
  joins     whole-bar intros / outros (a whistle or instrument render before or over the take), repaint splices, and
            the lyric / mouth shifts that go with them
  audio     WAV in / out, loudness, true peak, the limiters (legacy sample-peak; true-peak)
  master    a preset applied to a lossless master (ffmpeg chain + finish): the samples to encode
  encode    the ONE AAC encode, the encoded file's measures, the hum loop
  timing    a new encode against the published one: same length and offset (lyrics / mouth / beats still match)
  lyrics    tools/lyric-fixes.json, lyric line checks and the word / mouth agreement
  beats     beats.json from the audio (Demucs drums + a constant-tempo comb; heavy deps load only here)
  stage     a recipe -> the stage folder (audio, timing files, song.json); Avatar Studio songs copied byte for byte
  catalog   index.json entries, order, style hint, gain, the README table
  publish   the stage -> songs/<id>/<id>.<ver>.*, index.json, README table, the recipes' history
  check     index.json against songs/ and recipes/ (standard library only: CI runs it)

Nothing here imports numpy at import time except audio / master / encode / joins / beats / timing (check stays
stdlib-only)."""
