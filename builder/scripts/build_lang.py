""






























import glob
import hashlib
import json
import os
import shutil
import struct
import subprocess
import sys


if "--pack" in sys.argv:
    os.environ["XDU_LANG_PACK"] = os.path.abspath(sys.argv[sys.argv.index("--pack") + 1])
    if "--out" not in sys.argv:
        sys.exit("--pack needs --out <folder>")
    os.environ["SGXD_LANG_OUT"] = os.path.abspath(sys.argv[sys.argv.index("--out") + 1])

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ui_language as ui
from potools import read_po, write_mo, write_po

ROOT = ui.ROOT
EN = ui.EN_DIR
WORK = os.path.join(ROOT, "extracted", "work")
import langpack
STORY = langpack.STORY
CATALOG_MO = os.path.join(EN, "gettext", "en_US", "LC_MESSAGES", "messages.mo")
BASE_PROFILE = "v9-proxy-complete"


def find_save_data(given):
    ""

    if given or os.environ.get("SGXD_SAVE_DATA"):
        return os.path.abspath(given or os.environ["SGXD_SAVE_DATA"])
    d = ROOT
    while os.path.dirname(d) != d:
        d = os.path.dirname(d)
        if os.path.exists(os.path.join(d, "save-data", "scripts", "profile.py")):
            return os.path.join(d, "save-data")
    sys.exit("save-data not found: give --save-data <folder>")


def sha256(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read_text(path):
    with open(path, encoding="utf-8-sig") as f:
        return f.read()


def unescape(s):
    out, i = [], 0
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            out.append({"n": "\n", "r": "\r", "t": "\t"}.get(s[i + 1], s[i + 1]))
            i += 2
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def read_mo(path):
    b = open(path, "rb").read()
    magic, _, n, o_at, t_at = struct.unpack_from("<5I", b, 0)
    if magic != 0x950412DE:
        raise ValueError("not a .mo file")
    out = {}
    for i in range(n):
        (kl, ko), (vl, vo) = struct.unpack_from("<2I", b, o_at + 8 * i), struct.unpack_from("<2I", b, t_at + 8 * i)
        out[b[ko:ko + kl].decode("utf-8")] = b[vo:vo + vl].decode("utf-8")
    out.pop("", None)
    return out


def po(path):
    return {e["msgid"]: e["msgstr"] for e in read_po(path) if e["msgid"] and e["msgstr"]}


def catalog():
    merged = po(langpack.GLOBAL_PO)
    merged.update(po(langpack.UI_PO))
    return merged


def need(ok, message):
    if not ok:
        raise AssertionError(message)




def check_catalog(_):
    want = catalog()
    have = read_mo(CATALOG_MO)
    need(have == want, f"catalog differs from the committed .po files ({len(have)} entries, {len(want)} expected)")
    need(read_mo(os.path.join(EN, "messages.mo")) == want, "lang/en/messages.mo differs from the plugin's copy")
    return f"{len(have)} entries, equal to global_1.2.0.po + ui.po"


def check_scene_texts(_):
    want = {k: v for k, v in catalog().items() if k != v}
    rows = [l.split("\t") for l in read_text(os.path.join(EN, "ui", "scene_texts.tsv")).split("\n")[1:] if l]
    need(all(len(r) == 5 and r[2] in "01" and r[3] in "01" and r[4] in "01" for r in rows), "malformed rows")
    need({unescape(r[0]): unescape(r[1]) for r in rows} == want and len(rows) == len(want),
         f"table differs from the catalog ({len(rows)} rows, {len(want)} expected)")
    in_files = sum(r[4] == "1" for r in rows)
    need(in_files > 0 or langpack.RELEASE, "no entry found on a Text in the client files")
    return (f"{len(rows)} entries ({in_files} on Texts in client files), {sum(r[2] == '1' for r in rows)} wider, "
            f"{sum(r[3] == '1' for r in rows)} with more lines")


def check_literals(_):
    import il2cpp_x64 as x

    want = po(ui.CODE_PO)
    lines = [l for l in read_text(os.path.join(EN, "ui", "literals.tsv")).split("\n") if l]
    _, at, code = lines[0].split("\t")
    img = x.Image(os.path.join(ui.CLIENT, "GameAssembly.dll"))
    o = img.off(int(at, 16))
    need(img.b[o:o + len(code) // 2].hex() == code, "GameAssembly.dll has other code at " + at)
    rows = [l.split("\t") for l in lines[1:]]
    need({unescape(r[2]): unescape(r[3]) for r in rows} == want and len(rows) == len(want),
         f"table differs from code_literals.po ({len(rows)} rows, {len(want)} expected)")
    need(len({r[0] for r in rows}) == len(rows) == len({r[1] for r in rows}), "a number or slot appears twice")
    meta_path = os.path.join(ui.DATA, ui.META_REL)
    if os.path.exists(ui.MARKER) and read_text(ui.MARKER).strip() == "EN":
        meta_path = os.path.join(ui.ORIG, ui.META_REL)
    meta = open(meta_path, "rb").read()
    head = lambda i: struct.unpack_from("<i", meta, i)[0]
    for r in rows:
        ln, off = struct.unpack_from("<Ii", meta, head(8) + 8 * int(r[0]))
        need(meta[head(16) + off:head(16) + off + ln].decode("utf-8") == unescape(r[2]),
             f"number {r[0]} is not {unescape(r[2])!r} in the client's metadata")
    return f"{len(rows)} literals, one number and one slot each; code bytes and Japanese match the client"


def base_tables(profile):
    ""

    d = os.path.join(WORK, "profiles", profile)
    try:
        return os.path.join(WORK, "gamedata", json.loads(read_text(os.path.join(d, "build.json")))["game_data"]["set"],
                            "plain")
    except (OSError, ValueError, KeyError):
        return os.path.join(d, "plain")


def check_db(save_data):
    ""
    spec = json.loads(read_text(os.path.join(save_data, "languages", "en.json")))
    info = json.loads(read_text(os.path.join(WORK, "profiles", spec["base"], "build.json")))["game_data"]
    set_hash = json.loads(read_text(os.path.join(WORK, "gamedata", info["set"], "manifest.json")))["hash"]
    folder = os.path.join(EN, "db", set_hash[:16])
    manifest = json.loads(read_text(os.path.join(folder, "manifest.json")))
    need(manifest["set_hash"] == set_hash, "the manifest names another set")
    need(sorted(manifest["tables"]) == sorted(spec["tables"]), "manifest tables differ from languages/en.json")
    base = base_tables(spec["base"])
    for name, entry in manifest["tables"].items():
        need(sha256(os.path.join(folder, name + ".db")) == entry["sha256"], f"{name}.db is not the file of the build")
        need(sha256(os.path.join(base, name + ".db")) == entry["base_sha256"],
             f"{name} was built from another base table than {spec['base']}'s")
    sets = len([d for d in os.listdir(os.path.join(EN, "db")) if os.path.isdir(os.path.join(EN, "db", d))])
    return (f"{len(manifest['tables'])} tables of {spec['base']}'s set {set_hash[:8]} ({sets} set folder(s)), "
            f"save-data {manifest['save_data_commit']}")


def story_scripts():
    ""
    want = set()
    for path in glob.glob(os.path.join(STORY, "*", "*.tsv")):
        if not os.path.basename(path).startswith("_"):
            want.add((os.path.basename(os.path.dirname(path)), os.path.basename(path)[:-4]))
    credits = os.path.join(STORY, "scene_credits.tsv")
    if os.path.exists(credits):
        want |= {tuple(l.split("\t")[:2]) for l in read_text(credits).splitlines()[1:]}
    return want


def check_story(_):
    out = os.path.join(EN, "Common", "Asset", "Utage")
    want = story_scripts()
    missing = sorted(k for k in want if not os.path.exists(os.path.join(out, k[0], "Scenario", k[1] + ".tsv.utage")))
    if langpack.RELEASE:
        total = len(glob.glob(os.path.join(out, "**", "*.utage"), recursive=True))
        return f"{len(want) - len(missing)} of {len(want)} scripts built ({len(missing)} without an original), {total} story files"
    need(not missing, f"{len(missing)} scripts not built, e.g. {missing[:3]}")
    need(os.path.exists(os.path.join(out, "Diva", "Settings", "Character.tsv.utage")), "Character.tsv missing")
    need(os.path.exists(os.path.join(EN, "Common", "Sample", "Texture", "BG", "burst_credit_clear.png")),
         "credit card picture missing")
    total = len(glob.glob(os.path.join(out, "**", "*.utage"), recursive=True))
    return f"all {len(want)} scripts with a table or a credit, {total} story files in all"


def check_texts(_):
    credits = read_text(os.path.join(EN, "texts", "CreditScrollPopup.txt"))
    staff_path = os.path.join(langpack.POPUPS, "CreditScrollPopup.txt")
    if not os.path.exists(staff_path):
        staff_path = os.path.join(WORK, "v9_texts", "CreditScrollPopup.txt")
    need(os.path.exists(staff_path), "no staff credits: neither in the pack nor in v9_texts/")
    popups = [f for f in os.listdir(langpack.POPUPS) if f.endswith(".txt")] if os.path.isdir(langpack.POPUPS) else []
    need(all(os.path.exists(os.path.join(EN, "texts", "ja", f)) for f in popups), "a popup text is missing in texts/ja/")
    need(read_text(staff_path).strip().splitlines()[-1] in credits, "the staff credits are not in the EN popup")
    notes = read_text(os.path.join(EN, "texts", "scene_notes.tsv")).splitlines()[1:]
    scenes = [l for l in read_text(os.path.join(STORY, "scene_scripts.tsv")).splitlines()[1:] if l.split("\t")[2]]
    need(len(notes) == len(scenes), f"{len(notes)} scene notes, {len(scenes)} scenes")
    return f"credits popup with the staff credits, {len(popups)} popup texts, {len(notes)} scene notes"


PARTS = [("catalog (L1)", check_catalog), ("scene texts (L2)", check_scene_texts), ("code literals (L3)", check_literals),
         ("db overlay (L4)", check_db), ("story (L5)", check_story), ("texts (L6)", check_texts)]


def build(save_data):
    if ui.game_running():
        sys.exit("The game is running; close it first (it reads these files).")
    if os.path.exists(ui.MARKER) and read_text(ui.MARKER).strip() == "EN" and not os.path.isdir(ui.ORIG):
        sys.exit(f"this client is baked English and {ui.ORIG} is missing: no Japanese files to build from")
    utage = os.path.join(ROOT, "extracted", "cdn", "resource.sgxd-kingpawn.jp", "Common", "Asset", "Utage")
    if not os.path.isdir(utage):
        sys.exit(f"original story files missing: {utage}")
    py = [sys.executable, "-I", "-B"]
    env = dict(os.environ, SGXD_NATIVE_PORT=ROOT, PYTHONIOENCODING="utf-8")
    steps = [("catalog", py + [os.path.join(ROOT, "scripts", "build_ui_catalog.py")]),
             ("scene texts", py + [os.path.join(ROOT, "scripts", "build_scene_texts.py")]),
             ("code literals", py + [os.path.join(ROOT, "scripts", "build_literals.py")]),

             ("db overlay", [sys.executable, "-B", os.path.join(save_data, "scripts", "profile.py"), "build-lang", "en"]),
             ("story and texts", py + [os.path.join(ROOT, "scripts", "build_story.py"), "--clean"])]
    for name, cmd in steps:
        print(f"== {name}", flush=True)
        if subprocess.run(cmd, env=env, cwd=ROOT).returncode:
            sys.exit(f"build stopped: {name} failed (see above); the earlier parts are built")


UI_PARTS = [("catalog", "build_ui_catalog.py"), ("scene texts", "build_scene_texts.py"), ("code literals", "build_literals.py")]
MARK = "burst_lang.json"


def client_hashes():




    return {rel: sha1_file(os.path.join(ui.CLIENT, rel)) for rel in
            ("GameAssembly.dll", os.path.join("DMM_Symphogear_Data", ui.META_REL).replace("\\", "/"))}


def sha1_file(path):
    with open(path, "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()


def prebuild(release):
    ""
    need_release(release)
    if os.path.exists(ui.MARKER) and read_text(ui.MARKER).strip() == "EN":
        sys.exit("this client is baked English: prebuild from an original client")
    out = os.path.join(release, "prebuilt")
    if os.path.isdir(out):
        shutil.rmtree(out)
    os.makedirs(out)
    env = dict(os.environ, SGXD_NATIVE_PORT=ROOT, PYTHONIOENCODING="utf-8", XDU_LANG_PACK=release, SGXD_LANG_OUT=out)
    for name, script in UI_PARTS:
        print(f"== {name}", flush=True)
        if subprocess.run([sys.executable, "-I", "-B", os.path.join(ROOT, "scripts", script)], env=env, cwd=ROOT).returncode:
            sys.exit(f"prebuild stopped: {name} failed")
    for extra in ("todo.po",):
        p = os.path.join(out, extra)
        if os.path.exists(p):
            os.remove(p)
    global EN
    EN = out
    failed = run_checks(PARTS[:3])
    pj = os.path.join(release, "pack.json")
    pack = json.loads(read_text(pj))
    files = sorted(os.path.relpath(os.path.join(d, f), out).replace("\\", "/") for d, _, fs in os.walk(out) for f in fs)
    pack["release"]["prebuilt"] = {"parts": ["L1 catalog", "L2 scene texts", "L3 code literals"],
                                   "client": "DMM 8.4.0", "client_sha1": client_hashes(),
                                   "files": {f: hashlib.sha256(open(os.path.join(out, f), "rb").read()).hexdigest() for f in files},
                                   "native_port": git_commit()}
    with open(pj, "w", encoding="utf-8", newline="\n") as f:
        f.write(json.dumps(pack, ensure_ascii=False, indent=2) + "\n")
    print(f"prebuilt: {len(files)} files -> {out}")
    return 1 if failed else 0


def git_commit():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    except OSError:
        return ""


def need_release(release):
    pj = os.path.join(release, "pack.json")
    if not os.path.exists(pj):
        sys.exit(f"{release}: no pack.json")
    if json.loads(read_text(pj)).get("form") != "release 1":
        sys.exit(f"{release}: not a release form pack (xdu-lang-en tools/export.py makes one)")


MO_FILES = ("messages.mo", "gettext/en_US/LC_MESSAGES/messages.mo")


def escape(s):
    return s.replace("\\", "\\\\").replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t")


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def about_width(s):
    ""
    return max(sum(1 if ord(c) > 0x2E7F else 0.6 for c in line) for line in s.split("\n"))


def apply_menu_texts(changed):
    ""

    try:
        want, code = catalog(), po(ui.CODE_PO)
    except (OSError, ValueError) as e:
        sys.exit(f"the pack's ui/ texts cannot be read ({type(e).__name__}: {e})")
    if not changed.intersection(MO_FILES) and read_mo(CATALOG_MO) != want:
        for rel in MO_FILES:
            write_mo(os.path.join(EN, *rel.split("/")), want)
        write_po(os.path.join(EN, "messages.po"), [{"msgid": k, "msgstr": want[k]} for k in sorted(want)], "Merged English UI catalog (generated).")
        print("menu texts: the catalog is made anew from the pack's .po files")
    path = os.path.join(EN, "ui", "scene_texts.tsv")
    if "ui/scene_texts.tsv" not in changed:
        lines = read_text(path).split("\n")
        old = {unescape(r[0]): r for r in (l.split("\t") for l in lines[1:] if l)}
        rows, new = [lines[0]], 0
        for jp, en in sorted(want.items()):
            if jp == en:
                continue
            row = old.get(jp)
            if not row or unescape(row[1]) != en:
                wider = about_width(en) > about_width(jp) or bool(row and row[2] == "1")
                row = [escape(jp), escape(en), str(int(wider)), str(int(en.count("\n") > jp.count("\n"))), row[4] if row else "0"]
                new += 1
            rows.append("\t".join(row))
        if new or len(rows) - 1 != len(old):
            write_text(path, "\n".join(rows) + "\n")
            print(f"menu texts: {new} new or changed, {len(set(old) - set(want))} taken out")
    if "ui/place_texts.tsv" not in changed and os.path.exists(langpack.PLACE_TEXTS):
        text, path = read_text(langpack.PLACE_TEXTS), os.path.join(EN, "ui", "place_texts.tsv")
        if not os.path.exists(path) or read_text(path) != text:
            write_text(path, text)
            print("menu texts: place_texts.tsv taken from the pack's ui folder")
    path = os.path.join(EN, "ui", "literals.tsv")
    if "ui/literals.tsv" not in changed:
        lines = [l for l in read_text(path).split("\n") if l]
        rows, seen, new = [lines[0]], set(), 0
        for r in (l.split("\t") for l in lines[1:]):
            jp = unescape(r[2])
            seen.add(jp)
            if jp not in code:
                continue
            if unescape(r[3]) != code[jp]:
                r[3], new = escape(code[jp]), new + 1
            rows.append("\t".join(r))
        if new or len(rows) != len(lines):
            write_text(path, "\n".join(rows) + "\n")
            print(f"texts in the game's code: {new} changed, {len(lines) - len(rows)} taken out")
        if set(code) - seen:
            print(f"NOTE: {len(set(code) - seen)} new text(s) of ui/code_literals.po are not used: where they are in the game is not known")


def check_readable(_):
    ""
    n = len(read_mo(CATALOG_MO))
    rows = [l.split("\t") for l in read_text(os.path.join(EN, "ui", "scene_texts.tsv")).split("\n")[1:] if l]
    need(all(len(r) == 5 for r in rows), "malformed rows in ui/scene_texts.tsv")
    return f"changed by hand, readable ({n} and {len(rows)} entries)"


def build_pack(release, out):
    ""
    need_release(release)
    pack = json.loads(read_text(os.path.join(release, "pack.json")))
    pre = (pack.get("release") or {}).get("prebuilt")
    if not pre:
        sys.exit(f"{release}: the prebuilt parts are missing (dev side: build_lang.py --prebuild)")
    src = os.path.join(release, "prebuilt")


    plan, changed = [], set()
    for rel, want in pre["files"].items():
        norm = os.path.normpath(rel)
        if os.path.isabs(rel) or os.path.splitdrive(rel)[0] or norm == ".." or norm.startswith(".." + os.sep) or norm.startswith(os.sep):
            sys.exit(f"{release}: pack.json lists a path that leaves the pack: {rel!r}")
        path = os.path.join(src, norm)
        if not os.path.isfile(path):
            sys.exit(f"{release}: prebuilt file missing: {rel}")
        if sha256(path) != want:
            changed.add(norm.replace(os.sep, "/"))
        plan.append((rel, norm, path))
    if os.path.exists(out):
        if not os.path.exists(os.path.join(out, MARK)):
            sys.exit(f"{out} exists and was not made by this builder ({MARK} missing): not touched")
        shutil.rmtree(out)


    try:
        os.makedirs(out)
        for rel, norm, path in plan:
            dst = os.path.join(out, norm)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(path, dst)
        print(f"== prebuilt parts: {len(plan)} files (client {pre.get('client', '?')})", flush=True)
        if changed:
            print("NOTE: this pack was changed, used as it is: " + ", ".join("prebuilt/" + c for c in sorted(changed)), flush=True)
        apply_menu_texts(changed)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        print("== story and texts", flush=True)
        code = subprocess.run([sys.executable, "-I", "-B", os.path.join(ROOT, "scripts", "build_story.py")], env=env, cwd=ROOT).returncode
        if code:
            sys.exit("story build failed (see above)")
        by_hand = {check_catalog: MO_FILES, check_scene_texts: ("ui/scene_texts.tsv",)}
        failed = run_checks([(n, check_readable if changed.intersection(by_hand.get(c, ())) else c) for n, c in PARTS
                             if n.startswith(("catalog", "scene texts", "story", "texts"))])
        if failed:
            sys.exit(f"{failed} check(s) failed (see above); the pack is not finished")
        with open(os.path.join(out, MARK), "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps({"made_by": "native-port scripts/build_lang.py --pack", "pack": pack["id"],
                                "version": pack["version"], "content_sha256": pack["release"].get("content_sha256"),
                                "asset_folders": os.environ.get("SGXD_ASSET_FOLDERS", "")}, indent=2) + "\n")
    except BaseException:
        shutil.rmtree(out, ignore_errors=True)
        raise
    return 0


def run_checks(parts, save_data=None):
    print(f"== checks of {EN}", flush=True)
    failed = 0
    for name, check in parts:
        try:
            print(f"  PASS  {name:20s} {check(save_data)}")
        except Exception as e:
            failed += 1
            print(f"  FAIL  {name:20s} {type(e).__name__}: {e}")
    print(f"{'all parts passed' if not failed else f'{failed} part(s) FAILED'}")
    return failed


def main(argv):
    if "--prebuild" in argv:
        return prebuild(os.path.abspath(argv[argv.index("--prebuild") + 1]))
    if "--pack" in argv:
        return build_pack(os.environ["XDU_LANG_PACK"], os.environ["SGXD_LANG_OUT"])
    given = argv[argv.index("--save-data") + 1] if "--save-data" in argv else None
    save_data = find_save_data(given)
    if "--check" not in argv:
        build(save_data)
    print(f"== checks of {EN}", flush=True)
    failed = 0
    for name, check in PARTS:
        try:
            print(f"  PASS  {name:20s} {check(save_data)}")
        except Exception as e:
            failed += 1
            print(f"  FAIL  {name:20s} {type(e).__name__}: {e}")
    print(f"{'all parts passed' if not failed else f'{failed} part(s) FAILED'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    sys.exit(main(sys.argv[1:]))
