# © 2026 Bui Cong Nguyen · solluxlabs.com
"""tools/pipeline.json and the repo's paths. A recipe's paths start with a root name ({game}/.tools/..., {studio}/<file>,
{masters}/<file>) so they read the same on any machine: STARLINE_GAME / STARLINE_STUDIO / STARLINE_MASTERS override a root."""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOLS = os.path.join(ROOT, "tools")
SONGS = os.path.join(ROOT, "songs")
RECIPES = os.path.join(ROOT, "recipes")
INDEX = os.path.join(ROOT, "index.json")
STAGE = os.path.join(ROOT, ".tools", "stage")
AUTHOR = "© 2026 Bui Cong Nguyen · solluxlabs.com"
CREDIT = "Songs © 2026 Bui Cong Nguyen (solluxlabs.com). Music made with ACE-Step 1.5."

with open(os.path.join(TOOLS, "pipeline.json"), encoding="utf-8") as _f:
    PIPELINE = json.load(_f)
ENCODE = PIPELINE["encode"]
LOUDNESS = PIPELINE["loudness"]
PRESETS = PIPELINE["presets"]
FINISHES = PIPELINE["finishes"]


def roots():
    """Root name -> absolute folder (environment first, then pipeline.json; a relative one is inside the repo)."""
    out = {}
    for k, v in PIPELINE["roots"].items():
        v = os.environ.get("STARLINE_" + k.upper(), v)
        out[k] = os.path.normpath(v if os.path.isabs(v) else os.path.join(ROOT, v)).replace("\\", "/")
    return out


def resolve(p):
    """'{game}/.tools/x.wav' -> an absolute path; a path without a root (or None) comes back as it is."""
    if not p: return p
    m = re.match(r"^\{(\w+)\}(.*)$", p)
    if not m: return p
    r = roots()
    if m.group(1) not in r: raise KeyError(f"unknown root {{{m.group(1)}}} in {p} (tools/pipeline.json roots)")
    return r[m.group(1)] + m.group(2)


def unresolve(p):
    """An absolute path -> '{root}/...' when it lies under a root (the longest match), else the path with / separators."""
    p = os.path.normpath(os.path.abspath(p)).replace("\\", "/")
    best = None
    for k, v in roots().items():
        if p.lower() == v.lower() or p.lower().startswith(v.lower() + "/"):
            if best is None or len(v) > len(best[1]): best = (k, v)
    return "{%s}%s" % (best[0], p[len(best[1]):]) if best else p


def preset(name):
    """A master preset by name, its finish settings joined in: {name, chain [...], finish {...}, note}."""
    if name not in PRESETS: raise KeyError(f"unknown master preset '{name}' (tools/pipeline.json presets: {', '.join(PRESETS)})")
    p = dict(PRESETS[name]); fin = p["finish"]
    if fin not in FINISHES: raise KeyError(f"preset {name}: unknown finish '{fin}'")
    return dict(p, name=name, finish=dict(FINISHES[fin], name=fin))
