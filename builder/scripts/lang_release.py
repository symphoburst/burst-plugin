""










import hashlib
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import utage_file

HERE = Path(__file__).resolve().parent.parent
UTAGE = HERE / "extracted/cdn/resource.sgxd-kingpawn.jp/Common/Asset/Utage"
FORM = "release 1"


def check_value(cells, en):
    ""
    c = cells[:en] + cells[en + 1:]
    while c and c[-1] == "":
        c.pop()
    return hashlib.sha1("\t".join(c).encode("utf-8")).hexdigest()[:12]


def split_line(line):
    cr = line.endswith("\r")
    return (line[:-1] if cr else line).split("\t"), cr


def read_script(path):
    ""
    out = {}
    lines = path.read_text(encoding="utf-8").split("\n")
    for ln in lines[1:]:
        if not ln:
            continue
        row, ja, sid, english = ln.split("\t", 3)
        out[int(row)] = (ja, sid, english)
    return out


def merge(original, rows):
    ""

    lines = original.split("\n")
    head, _ = split_line(lines[0].lstrip("\ufeff"))
    if "English" not in head:
        return original, ["the original has no English column"]
    en = head.index("English")
    probs = []
    for i, (ja, _sid, english) in rows.items():
        if i <= 0 or i >= len(lines):
            probs.append(f"row {i} not in the original ({len(lines) - 1} rows)")
            continue
        cells, cr = split_line(lines[i])
        if check_value(cells, en) != ja:
            probs.append(f"row {i}: the original differs (another game version?)")
            continue
        cells += [""] * (en + 1 - len(cells))
        cells[en] = english
        lines[i] = "\t".join(cells) + ("\r" if cr else "")
    return "\n".join(lines), probs


def verify(release, utage, story):
    same = differ = missing = refused = 0
    for f in sorted((release / "story").glob("*/*.tsv")):
        folder, script = f.parent.name, f.stem
        orig = utage / folder / "Scenario" / f"{script}.tsv.utage"
        if not orig.exists():
            missing += 1
            print(f"{folder}/{script}: no original")
            continue
        text, probs = merge(utage_file.decode_tsv(orig.read_bytes()).decode("utf-8"), read_script(f))
        if probs:
            refused += 1
            print(f"{folder}/{script}: " + "; ".join(probs[:3]))
        want = (story / folder / f"{script}.tsv").read_bytes()
        if text.encode("utf-8") == want:
            same += 1
        else:
            differ += 1
            a, b = text.encode("utf-8").split(b"\n"), want.split(b"\n")
            k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            print(f"{folder}/{script}: differs from the committed table at line {k} ({len(a)} vs {len(b)} lines)")
    print(f"verify: {same} scripts identical, {differ} differ, {refused} with refused rows, {missing} without original")
    return 1 if differ or refused or missing else 0


def main(argv):
    if len(argv) < 2 or argv[1] != "verify" or "--release" not in argv:
        print(__doc__)
        return 2
    release = Path(argv[argv.index("--release") + 1])
    utage = Path(argv[argv.index("--utage") + 1]) if "--utage" in argv else UTAGE
    import json
    form = json.loads((release / "pack.json").read_text(encoding="utf-8")).get("form")
    if form != FORM:
        sys.exit(f"{release}: form {form!r}, this reads {FORM!r}")
    import langpack
    return verify(release, utage, Path(langpack.STORY))


if __name__ == "__main__":
    sys.exit(main(sys.argv))
