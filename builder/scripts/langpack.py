""













import json
from pathlib import Path
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))


def find():
    env = os.environ.get("XDU_LANG_PACK")
    if env:
        if not os.path.exists(os.path.join(env, "pack.json")):
            sys.exit(f"XDU_LANG_PACK={env} has no pack.json")
        return os.path.abspath(env)
    d = os.path.dirname(_HERE)
    while True:
        cand = os.path.join(d, "xdu-lang-en")
        if os.path.exists(os.path.join(cand, "pack.json")):
            return cand
        parent = os.path.dirname(d)
        if parent == d:
            sys.exit("language pack xdu-lang-en not found next to native-port: set XDU_LANG_PACK to its folder")
        d = parent


ROOT = find()
STORY = os.path.join(ROOT, "story")
UI_PO = os.path.join(ROOT, "ui", "ui.po")
GLOBAL_PO = os.path.join(ROOT, "ui", "global_1.2.0.po")
CODE_PO = os.path.join(ROOT, "ui", "code_literals.po")
PLACE_TEXTS = os.path.join(ROOT, "ui", "place_texts.tsv")
CREDITS_HEADER = os.path.join(ROOT, "texts", "credits_header.txt")
POPUPS = os.path.join(ROOT, "texts", "popups")

with open(os.path.join(ROOT, "pack.json"), encoding="utf-8-sig") as _f:
    PACK = json.load(_f)
FORM = PACK.get("form")
RELEASE = FORM == "release 1"
if FORM not in (None, "release 1"):
    sys.exit(f"{ROOT}: pack form {FORM!r} is not known here")


def story_scripts():
    ""
    out = []
    for folder in sorted(os.listdir(STORY)):
        d = os.path.join(STORY, folder)
        if os.path.isdir(d):
            out += [(folder, f[:-4]) for f in sorted(os.listdir(d)) if f.endswith(".tsv") and not f.startswith("_")]
    return out


def has_table(folder, script):
    return os.path.exists(os.path.join(STORY, folder, script + ".tsv"))


def owners():
    ""
    out = {}
    for folder, script in story_scripts():
        if RELEASE:
            import lang_release
            for row, (_ja, sid, _en) in lang_release.read_script(Path(STORY, folder, script + ".tsv")).items():
                out[(folder, script, row)] = sid
    if not RELEASE:
        for folder in os.listdir(STORY):
            led = os.path.join(STORY, folder, "_sources.tsv")
            if os.path.exists(led):
                with open(led, encoding="utf-8") as f:
                    for ln in f.read().splitlines()[1:]:
                        script, row, sid = ln.split("\t")[:3]
                        out[(folder, script, int(row))] = sid
    return out


def table_text(folder, script, original):
    ""

    path = os.path.join(STORY, folder, script + ".tsv")
    if not RELEASE:
        with open(path, "rb") as f:
            return f.read().decode("utf-8"), []
    import lang_release
    return lang_release.merge(original, lang_release.read_script(Path(path)))
