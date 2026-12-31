""















import collections
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import utage_file

HERE = Path(__file__).resolve().parent.parent
UTAGE = HERE / "extracted/cdn/resource.sgxd-kingpawn.jp/Common/Asset/Utage"
import langpack
STORY = Path(langpack.STORY)
OUT_ROOT = Path(os.environ.get("SGXD_LANG_OUT") or HERE / "extracted/work/lang/en")
OUT = OUT_ROOT / "Common/Asset/Utage"


def utage_roots():
    ""
    env = os.environ.get("SGXD_ASSET_FOLDERS")
    if not env:
        return [UTAGE]
    roots = []
    for a in (x for x in env.split(";") if x.strip()):
        for rel in ("", "resource.sgxd-kingpawn.jp", "cdn/resource.sgxd-kingpawn.jp", "jp.co.pokelabo.sgxd/files", "files"):
            d = Path(a) / rel / "Common" / "Asset" / "Utage"
            if d.is_dir():
                roots.append(d)
                break
    if not roots:
        sys.exit(f"no Common/Asset/Utage in the asset folders: {env}")
    return roots


ROOTS = utage_roots()


def utage(*parts):
    ""
    for r in ROOTS:
        p = r.joinpath(*parts)
        if p.exists():
            return p
    return ROOTS[0].joinpath(*parts)


_tables = {}


def full_table(folder, script):
    ""

    key = (folder, script)
    if key not in _tables:
        orig = utage(folder, "Scenario", f"{script}.tsv.utage")
        otext = utage_file.decode_tsv(orig.read_bytes()).decode("utf-8") if orig.exists() else None
        _tables[key] = None if (otext is None and langpack.RELEASE) else langpack.table_text(folder, script, otext)
    return _tables[key]


def rows(text):
    return text.split("\r\n" if "\r\n" in text else "\n")


def check(table_text, orig_text):
    ""
    t, o = rows(table_text), rows(orig_text)
    if len(t) != len(o):
        return [f"{len(t)} rows, original has {len(o)}"]
    head = o[0].split("\t")
    en = head.index("English")
    probs = []
    for i, (a, b) in enumerate(zip(t, o)):
        A, B = a.split("\t"), b.split("\t")
        A2 = A[:en] + A[en + 1:]
        B2 = B[:en] + B[en + 1:]

        while A2 and A2[-1] == "" and len(A2) > len(B2):
            A2.pop()
        if A2 != B2:
            probs.append(f"row {i} differs outside the English column")
    return probs


CARD_COMMANDS = ("SceneTitle", "DivaEffect")





CARD_SPLIT = {"DivaEffect": 60}
LINE_STEP = 40


def wrap(text, width):
    ""
    if len(text) <= width:
        return [text]
    lines, cur = [], ""
    for word in text.split(" "):
        if cur and len(cur) + 1 + len(word) > width:
            lines.append(cur)
            cur = word
        else:
            cur = f"{cur} {word}" if cur else word
    lines.append(cur)
    return lines










CREDIT_ARGS = ("0", "300", "1", "5", "1")
_title_images = None


def title_images():
    ""
    global _title_images
    if _title_images is None:
        _title_images, name = {}, None
        macro = utage("Diva", "Scenario", "Macro.tsv.utage")
        for ln in utage_file.decode_tsv(macro.read_bytes()).decode("utf-8").replace("\r", "").split("\n"):
            c = ln.split("\t")
            if c[0].startswith("*"):
                name = c[0][1:]
            elif c[0] == "DivaEffectStart" and name and name not in _title_images:
                _title_images[name] = c[1]
            elif c[0] == "EndMacro":
                name = None
    return _title_images




CLEAR_CARD = "Sample/Texture/BG/burst_credit_clear.png"
CARD_SIZE = (1334, 750)


def write_clear_card():
    import struct
    import zlib
    w, h = CARD_SIZE
    raw = b"".join(b"\x00" + b"\x00" * (4 * w) for _ in range(h))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
    dst = OUT_ROOT / "Common" / CLEAR_CARD
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(png)




NOTES_OUT = OUT_ROOT / "texts" / "scene_notes.tsv"
LANGUAGE = str(langpack.PACK.get("languageName") or "English")
STATUS_OFFICIAL = f"{LANGUAGE}: official script"
STATUS_NONE = f"Japanese only, no {LANGUAGE} translation yet."
NOTE_MIN_SHARE = 0.1


def text_rows(text):
    ""
    lines = rows(text)
    head = lines[0].split("\t")
    ti, e = head.index("Text"), head.index("English")
    out = []
    for i, ln in enumerate(lines[1:], 1):
        c = ln.split("\t")
        if len(c) > ti and c[ti].strip() and (c[0] == "" or c[0].startswith(CARD_COMMANDS)):
            out.append((i, len(c) > e and bool(c[e])))
    return out


def build_scene_notes():
    scenes = STORY / "scene_scripts.tsv"
    if not scenes.exists():
        print("scene notes: scene_scripts.tsv missing (import_story.py writes it), none built")
        return
    kinds, fan_credit = {}, {}
    for ln in (STORY / "sources.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        c = ln.split("\t")
        kinds[c[0]] = c[2]
        if len(c) > 5 and c[5]:
            fan_credit[c[0]] = c[5].split(": ", 1)[-1]
    owner = langpack.owners()
    out = ["quest_id\tscene_no\tnote"]
    stats = collections.Counter()
    for ln in scenes.read_text(encoding="utf-8").splitlines()[1:]:
        quest, _scene, no, scripts, summary = ln.split("\t")
        if not no:
            continue
        pairs = [x.split("/") for x in scripts.split()]
        tabled = [(f, s) for f, s in pairs if langpack.has_table(f, s)]
        parts = []
        if not tabled:
            parts.append(STATUS_NONE)
            stats["japanese"] += 1
        else:
            total = english = 0
            used = collections.Counter()
            for f, s in pairs:
                if langpack.has_table(f, s):
                    t = full_table(f, s)
                    if t is None:
                        continue
                    text = t[0].replace("\r\n", "\n").replace("\r", "\n")
                else:
                    orig = utage(f, "Scenario", f"{s}.tsv.utage")
                    if not orig.exists():
                        continue
                    text = utage_file.decode_tsv(orig.read_bytes()).decode("utf-8")
                for row, has_en in text_rows(text):
                    total += 1
                    if has_en:
                        english += 1
                        used[owner.get((f, s, row), "fix")] += 1


            main = {sid for sid, n in used.items() if n >= max(1, english * NOTE_MIN_SHARE)}
            official = any(kinds.get(sid) == "official" for sid in main)
            fans = []
            for sid, _n in used.most_common():
                name = fan_credit.get(sid)
                if sid in main and name and name not in fans:
                    fans.append(name)
            if official and fans:
                parts.append(f"{STATUS_OFFICIAL}, fan translation: {', '.join(fans)}")
            elif fans:
                parts.append(f"Fan translation: {', '.join(fans)}")
            else:
                parts.append(STATUS_OFFICIAL)
            if english < total:
                parts.append(f"{english} of {total} lines in {LANGUAGE}.")
                stats["partial"] += 1
            else:
                stats["english"] += 1
        if summary:
            parts.append("Summary (Japanese):\\n" + summary)
        out.append(f"{quest}\t{no}\t" + "\\n\\n".join(parts))
    NOTES_OUT.parent.mkdir(parents=True, exist_ok=True)
    NOTES_OUT.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    print(f"scene notes: {stats['english']} English, {stats['partial']} partly English, "
          f"{stats['japanese']} Japanese only")


def scene_credits():
    ""
    path = STORY / "scene_credits.tsv"
    if not path.exists():
        return {}
    out = {}
    for ln in path.read_text(encoding="utf-8").splitlines()[1:]:
        folder, script, _chapter, _sid, credit = ln.split("\t")
        out[(folder, script)] = credit
    return out


def row(head, cmd, arg1="", text="", arg6=""):
    c = [""] * len(head)
    c[0], c[1], c[6] = cmd, arg1, arg6
    if text:
        c[head.index("Text")] = c[head.index("English")] = text
    return "\t".join(c)


def insert_credit(lines, head, credit):
    ""
    cmds = [ln.split("\t")[0] for ln in lines]
    title = next((i for i, x in enumerate(cmds) if x.startswith("SceneTitle")), 0)
    image = title_images().get(cmds[title]) if title else None
    if image:
        lines[title + 1:title + 1] = [row(head, "DivaEffectStart", CLEAR_CARD, credit),
                                      row(head, "DivaClearStartAndContinue")]
        return
    at = next((i for i, x in enumerate(cmds) if i > title and x == "FadeIn"), None)
    if at is None:
        at = title or next(i for i, x in enumerate(cmds) if i and x and not x.startswith("//")) - 1
    c = row(head, "DivaEffect", "BG", credit).split("\t")
    c[2:7] = CREDIT_ARGS
    lines.insert(at + 1, "\t".join(c))


def en_only_changes(raw, label_names, credit=None):
    ""




    text = raw.decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    head = lines[0].split("\t")
    ci_text, ci_en, ci_arg1 = head.index("Text"), head.index("English"), head.index("Arg1")
    cards = names = 0
    if credit:
        insert_credit(lines, head, credit)
    out = [lines[0]]
    for ln in lines[1:]:
        c = ln.split("\t")
        if credit and c[0].startswith("DivaEffect") and c[ci_text] == credit:
            out.append(ln)
            continue
        if c[0].startswith(CARD_COMMANDS) and len(c) > ci_en and c[ci_en]:
            width = next((w for k, w in CARD_SPLIT.items() if c[0].startswith(k)), None)
            y = c[ci_arg1 + 2]
            for k, part in enumerate(wrap(c[ci_en], width) if width else [c[ci_en]]):
                c[ci_text] = c[ci_en] = part
                if k and y.lstrip("-").isdigit():
                    c[ci_arg1 + 2] = str(int(y) - LINE_STEP * k)
                out.append("\t".join(c))
            cards += 1
            continue
        if c[0] == "" and len(c) > ci_text and c[ci_arg1] in label_names:
            c[ci_arg1] = label_names[c[ci_arg1]]
            names += 1
            ln = "\t".join(c)
        if c[0] == "" and len(c) > ci_en and c[ci_en]:
            pages = message_pages(c[ci_en])
            if len(pages) > 1:
                ci_voice = head.index("Voice")
                for k, page in enumerate(pages):
                    d = list(c)
                    d[ci_en] = page
                    if k:
                        d[ci_arg1 + 1:ci_arg1 + 6] = [""] * 5
                        d[ci_voice] = ""
                        d[ci_text] = page
                    out.append("\t".join(d))
                continue
        out.append(ln)
    return nl.join(out).encode("utf-8"), cards, names





MSG_WIDTH = 70
MSG_LINES = 3


def message_pages(text):
    ""

    BR = "\\n"
    lines = []
    for part in text.split(BR):
        lines += wrap(part.strip(), MSG_WIDTH) if part.strip() else [""]
    if len(lines) <= MSG_LINES:
        return [text]

    pages, cur, used = [], [], 0
    for part in (p.strip() for p in text.split(BR)):
        n = len(wrap(part, MSG_WIDTH)) if part else 1
        if n > MSG_LINES:
            if cur:
                pages.append(BR.join(cur)); cur, used = [], 0
            words = wrap(part, MSG_WIDTH)
            for i in range(0, len(words), MSG_LINES):
                pages.append(" ".join(words[i:i + MSG_LINES]))
            continue
        if used + n > MSG_LINES:
            pages.append(BR.join(cur)); cur, used = [], 0
        cur.append(part); used += n
    if cur:
        pages.append(BR.join(cur))
    return pages


def build_characters():
    ""

    names = STORY / "names.tsv"
    if not names.exists():
        return {}
    by_name, by_label = {}, {}
    for ln in names.read_text(encoding="utf-8").splitlines()[1:]:
        kind, ja, en, _src = ln.split("\t")
        (by_name if kind == "name" else by_label)[ja] = en
    src = utage("Diva", "Settings", "Character.tsv.utage")
    text = utage_file.decode_tsv(src.read_bytes()).decode("utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.split(nl)
    head = lines[0].split("\t")
    ci_label, ci_name = head.index("CharacterName"), head.index("NameText")
    labels, renamed = set(), 0
    for i, ln in enumerate(lines[1:], 1):
        c = ln.split("\t")
        if len(c) > ci_name and c[ci_label] and not c[ci_label].startswith("//"):
            labels.add(c[ci_label])
            if c[ci_name] in by_name:
                c[ci_name] = by_name[c[ci_name]]
                lines[i] = "\t".join(c)
                renamed += 1
    dst = OUT / "Diva" / "Settings" / "Character.tsv.utage"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_bytes(utage_file.encode_tsv(nl.join(lines).encode("utf-8")))
    label_names = {k: v for k, v in by_label.items() if k not in labels}
    print(f"characters: {renamed} rows renamed; {len(label_names)} speakers without an entry renamed in the scripts")
    return label_names





STRAY_ENGLISH = [("event045", "347000721"), ("event046", "348000721")]


def build_stray_fixes():
    n = 0
    for folder, script in STRAY_ENGLISH:
        if langpack.has_table(folder, script):
            continue
        orig = utage(folder, "Scenario", f"{script}.tsv.utage")
        if not orig.exists():
            continue
        text = utage_file.decode_tsv(orig.read_bytes()).decode("utf-8")
        nl = "\r\n" if "\r\n" in text else "\n"
        lines = text.split(nl)
        en = lines[0].split("\t").index("English")
        for i, ln in enumerate(lines[1:], 1):
            c = ln.split("\t")
            if len(c) > en and ",cv_" in c[en]:
                c[en] = ""
                lines[i] = "\t".join(c)
                n += 1
        dst = OUT / folder / "Scenario" / f"{script}.tsv.utage"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(utage_file.encode_tsv(nl.join(lines).encode("utf-8")))
    print(f"stray voice ids cleared in the English column: {n}")


CREDITS_HEADER = Path(langpack.CREDITS_HEADER)

V9_CREDITS = Path(langpack.POPUPS) / "CreditScrollPopup.txt"
if not V9_CREDITS.exists():
    V9_CREDITS = HERE / "extracted/work/v9_texts/CreditScrollPopup.txt"
CREDITS_GAP = 4
TEXTS_OUT = OUT_ROOT / "texts"


def build_battle_dialogue():
    ""
    source = Path(langpack.ROOT) / "texts/battle_dialogue.tsv"
    target = TEXTS_OUT / source.name
    if not source.exists():
        target.unlink(missing_ok=True)
        return []
    lines = source.read_text(encoding="utf-8").splitlines()
    known = {row.split("\t")[0] for row in (STORY / "sources.tsv").read_text(encoding="utf-8").splitlines()[1:]}
    sources = []
    seen = set()
    for number, row in enumerate(lines[1:], 2):
        scenes, index, digest, speaker, text, sid, reference = row.split("\t")
        if sid not in known or not reference or not text.strip() or len(digest) != 64:
            sys.exit(f"{source}:{number}: invalid battle dialogue or source")
        for scene in scenes.split(","):
            key = scene, int(index)
            if key in seen:
                sys.exit(f"{source}:{number}: duplicate battle dialogue {key}")
            seen.add(key)
        sources.append(sid)
    TEXTS_OUT.mkdir(parents=True, exist_ok=True)

    target.write_text("\n".join(lines).replace("’", "'") + "\n", encoding="utf-8", newline="\n")
    return sources


def build_credits():
    ""

    used = collections.Counter(langpack.owners().values())
    used.update(build_battle_dialogue())
    lines = []
    for ln in (STORY / "sources.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        sid, _prio, _type, _state, credit = ln.split("\t")[:5]
        if used[sid]:
            lines.append(f"{credit} ({used[sid]:,} line{'' if used[sid] == 1 else 's'})")
    head = CREDITS_HEADER.read_text(encoding="utf-8").replace("{story}", "\n".join(lines))
    staff = V9_CREDITS.read_text(encoding="utf-8") if V9_CREDITS.exists() else ""
    if not staff:
        print(f"credits: {V9_CREDITS} missing (extract_v9_texts.py), the EN popup shows only our part")

    if staff.startswith("### "):
        first, _, rest = staff.partition("\n")
        staff = first + "\n" + "\n" * CREDITS_GAP + rest
    TEXTS_OUT.mkdir(parents=True, exist_ok=True)
    (TEXTS_OUT / "CreditScrollPopup.txt").write_text(head.rstrip("\n") + "\n" + staff, encoding="utf-8", newline="\n")
    print(f"credits: {len(lines)} story source(s) credited")


def build_popups():
    ""


    src = Path(langpack.POPUPS)
    if not src.is_dir():
        print("popups: none in the pack")
        return
    n = 0
    (TEXTS_OUT / "ja").mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.txt")):
        shutil.copyfile(f, TEXTS_OUT / "ja" / f.name)
        n += 1
    for f in sorted((src / "en").glob("*.txt")):
        if f.name != "CreditScrollPopup.txt":
            shutil.copyfile(f, TEXTS_OUT / f.name)
            n += 1
    print(f"popups: {n} text files")


def main(argv):
    if "--clean" in argv and OUT.exists():
        shutil.rmtree(OUT)
    build_credits()
    build_popups()
    build_stray_fixes()
    label_names = build_characters()
    credits = scene_credits()
    write_clear_card()
    build_scene_notes()
    built = failed = cards = renamed = absent = refused = 0
    for folder, script in langpack.story_scripts():
        orig = utage(folder, "Scenario", f"{script}.tsv.utage")
        if not orig.exists():
            if langpack.RELEASE:
                absent += 1
                continue
            print(f"{folder}/{script}: no original, skipped")
            failed += 1
            continue
        text, probs = full_table(folder, script)
        if langpack.RELEASE:
            if probs:
                print(f"{folder}/{script}: {len(probs)} row(s) left Japanese: " + "; ".join(probs[:3]))
                refused += len(probs)
        else:
            probs = check(text, utage_file.decode_tsv(orig.read_bytes()).decode("utf-8"))
            if probs:
                print(f"{folder}/{script}: NOT built: " + "; ".join(probs[:5]))
                failed += 1
                continue
        raw = text.encode("utf-8")
        dst = OUT / folder / "Scenario" / f"{script}.tsv.utage"
        dst.parent.mkdir(parents=True, exist_ok=True)
        raw, n, m = en_only_changes(raw, label_names, credits.get((folder, script)))
        cards += n
        renamed += m
        dst.write_bytes(utage_file.encode_tsv(raw))
        built += 1


    for (folder, script), credit in sorted(credits.items()):
        if langpack.has_table(folder, script):
            continue
        orig = utage(folder, "Scenario", f"{script}.tsv.utage")
        if not orig.exists():
            if langpack.RELEASE:
                absent += 1
                continue
            print(f"{folder}/{script}: no original for the scene credit, skipped")
            failed += 1
            continue
        raw, _n, _m = en_only_changes(utage_file.decode_tsv(orig.read_bytes()), label_names, credit)
        dst = OUT / folder / "Scenario" / f"{script}.tsv.utage"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(utage_file.encode_tsv(raw))
        built += 1
    print(f"story: {built} scripts built into {OUT} ({cards} title/caption cards, {renamed} speaker labels, "
          f"{len(credits)} scene credits), {failed} not built"
          + (f", {absent} without an original in the asset folders (they stay Japanese), {refused} rows refused"
             if langpack.RELEASE else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
