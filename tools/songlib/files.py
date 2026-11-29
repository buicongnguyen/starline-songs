# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Hashes and json in the repo's formats. Every json the pipeline writes uses '\\n' line ends on any OS (a publish on
another machine gives the same bytes)."""
import hashlib, json, os

from . import config


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def pcm_sha256(samples):
    """sha256 of float samples as little-endian float32 [frames, channels] (independent of the WAV header)."""
    import numpy as np
    return hashlib.sha256(np.ascontiguousarray(samples, dtype="<f4").tobytes()).hexdigest()


def read_json(path):
    with open(path, encoding="utf-8") as f: return json.load(f)


def write_json(path, data, compact=False):
    """compact: one line, no spaces (the song files); else indent 1 (catalog, recipes, song.json)."""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        if compact: json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        else: json.dump(data, f, ensure_ascii=False, indent=1); f.write("\n")


def ref(path, root_names=True):
    """A file reference {path, sha256} (path written with its root name when it lies under one)."""
    return dict(path=config.unresolve(path) if root_names else path, sha256=sha256(path))


def check_ref(r, what="file"):
    """The absolute path of a reference whose bytes still match its sha256; SystemExit when it is gone or changed."""
    p = config.resolve(r["path"])
    if not p or not os.path.exists(p): raise SystemExit(f"{what}: {r['path']} is not there (resolved: {p})")
    if r.get("sha256") and sha256(p) != r["sha256"]: raise SystemExit(f"{what}: {r['path']} does not match its recorded sha256")
    return p
