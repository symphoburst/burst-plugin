""



























import io
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from potools import read_po
from set_language import get_culture, set_culture

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLIENT = os.path.join(ROOT, "extracted", "dmm", "DMM", "DMM_Symphogear")
DATA = os.path.join(CLIENT, "DMM_Symphogear_Data")
LANG = os.path.join(ROOT, "extracted", "work", "lang")
ORIG = os.path.join(LANG, "ja_orig")
EN_OUT = os.path.join(LANG, "en", "Data")

EN_DIR = os.environ.get("SGXD_LANG_OUT") or os.path.join(LANG, "en")
MARKER = os.path.join(DATA, "ui_language.txt")
META_REL = os.path.join("il2cpp_data", "Metadata", "global-metadata.dat")
import langpack
CODE_PO = langpack.CODE_PO
FILES = re.compile(r"(level\d+|sharedassets\d+\.assets|resources\.assets)")


def game_running():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq DMM_Symphogear.exe"], capture_output=True,
                         text=True).stdout
    return "DMM_Symphogear.exe" in out


def original(fn):
    ""
    p = os.path.join(ORIG, fn)
    return p if os.path.exists(p) else os.path.join(DATA, fn)


def load_width():
    ""
    import UnityPy
    from PIL import ImageFont

    font = None
    env = UnityPy.load(original("resources.assets"))
    for o in env.objects:
        if o.type.name == "Font" and o.read().m_Name == "FOT-RodinNTLGPro-B_0":
            font = ImageFont.truetype(io.BytesIO(bytes(o.read().m_FontData)), 32)
    return lambda s: max((font.getlength(l) for l in s.split("\n")), default=0)


def layout_flags(jp, en, width):
    ""


    return width(en) > width(jp) * 1.02, en.count("\n") > jp.count("\n")


def script_names():
    ""

    import UnityPy

    ggm = {}
    for o in list(UnityPy.load(os.path.join(DATA, "globalgamemanagers.assets")).files.values())[0].objects.values():
        if o.type.name == "MonoScript":
            try:
                ggm[o.path_id] = o.read().m_ClassName
            except Exception:
                pass
    return ggm


def data_files():
    return sorted(f for f in os.listdir(DATA) if FILES.fullmatch(f))


def text_objects(sf, ggm):
    ""
    from survey_ui_assets import R, parse_text

    scripts = {}
    for o in sf.objects.values():
        if o.type.name != "MonoBehaviour":
            continue
        raw = o.get_raw_data()
        try:
            r = R(raw)
            r.pptr(); r.u8(); r.align()
            key = r.pptr()
        except Exception:
            continue
        if key not in scripts:
            ff, pid = key
            ext = os.path.basename(sf.externals[ff - 1].path).lower() if 0 < ff <= len(sf.externals) else ""
            if ext == "globalgamemanagers.assets":
                scripts[key] = ggm.get(pid, "?")
            else:
                try:
                    scripts[key] = o.read(check_read=False).m_Script.read().m_ClassName
                except Exception:
                    scripts[key] = "?"
        if not scripts[key].endswith("Text"):
            continue
        try:
            t = parse_text(raw)
        except Exception:
            t = None
        if t:
            yield o, raw, t


def build_assets(catalog):
    import struct
    import UnityPy

    width = load_width()
    ggm = script_names()
    os.makedirs(EN_OUT, exist_ok=True)
    os.makedirs(ORIG, exist_ok=True)
    changed_files, n_text, n_fit = [], 0, 0
    for fn in data_files():
        env = UnityPy.load(original(fn))
        sf = list(env.files.values())[0]
        n_file = 0
        for o, raw, t in text_objects(sf, ggm):
            jp = t["text"].replace("\r", "")
            en = catalog.get(jp)
            if not en or en == jp:
                continue
            b = en.encode("utf-8")
            pad = (-len(b)) % 4
            raw2 = bytearray(raw[:t["text_off"]] + struct.pack("<i", len(b)) + b + b"\0" * pad + raw[t["text_end"]:])
            wider, more = layout_flags(jp, en, width)
            if wider and not t["best"] and t["size"] > 0:
                raw2[t["best_off"]] = 1
                struct.pack_into("<ii", raw2, t["min_off"], max(8, round(t["size"] * 0.6)), t["size"])
                n_fit += 1
            ls_off = t["text_off"] - 4
            if more and struct.unpack_from("<f", raw2, ls_off)[0] > 0.9:
                struct.pack_into("<f", raw2, ls_off, 0.9)
            o.set_raw_data(bytes(raw2))
            n_file += 1
        if n_file:
            if not os.path.exists(os.path.join(ORIG, fn)):
                shutil.copy2(os.path.join(DATA, fn), os.path.join(ORIG, fn))
            with open(os.path.join(EN_OUT, fn), "wb") as f:
                f.write(sf.save())
            changed_files.append(fn)
            n_text += n_file
    with open(os.path.join(EN_OUT, "files.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(changed_files) + "\n")
    print(f"scene texts: {n_text} Texts in {len(changed_files)} files translated, best-fit added to {n_fit}")
    return changed_files


def build_metadata():
    ""
    import struct
    src = os.path.join(ORIG, META_REL) if os.path.exists(os.path.join(ORIG, META_REL)) else os.path.join(DATA, META_REL)
    data = bytearray(open(src, "rb").read())
    want = {e["msgid"].encode("utf-8"): e["msgstr"].encode("utf-8")
            for e in read_po(CODE_PO) if e["msgid"] and e["msgstr"]}
    lo, ls, do = struct.unpack_from("<III", data, 8)
    n = 0
    for k in range(ls // 8):
        ln, idx = struct.unpack_from("<II", data, lo + 8 * k)
        en = want.get(bytes(data[do + idx:do + idx + ln]))
        if en is None:
            continue
        while len(data) % 4:
            data.append(0)
        struct.pack_into("<II", data, lo + 8 * k, len(en), len(data) - do)
        data += en
        n += 1
    if n:
        if not os.path.exists(os.path.join(ORIG, META_REL)):
            os.makedirs(os.path.dirname(os.path.join(ORIG, META_REL)), exist_ok=True)
            shutil.copy2(os.path.join(DATA, META_REL), os.path.join(ORIG, META_REL))
        out = os.path.join(EN_OUT, META_REL)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        open(out, "wb").write(data)
    print(f"code literals: {n} patched in global-metadata.dat ({len(want)} listed)")
    return [META_REL] if n else []


def main():
    cmd = (sys.argv[1] if len(sys.argv) > 1 else "status").upper()
    if cmd == "STATUS":
        lang = open(MARKER, encoding="utf-8").read().strip() if os.path.exists(MARKER) else "JP (no marker)"
        print(f"installed UI language: {lang}; game setting current_culture = {get_culture(CLIENT) or '(not set)'}")
        return
    if cmd not in ("EN", "JP"):
        sys.exit(__doc__)
    if game_running():
        sys.exit("The game is running. Close it first.")
    if cmd == "EN":
        subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts", "build_ui_catalog.py"), "--install"],
                       check=True)
        merged = read_po(os.path.join(LANG, "en", "messages.po"))
        catalog = {e["msgid"]: e["msgstr"] for e in merged if e["msgid"] and e["msgstr"]}
        files = build_assets(catalog) + build_metadata()
        for fn in files:
            shutil.copy2(os.path.join(EN_OUT, fn), os.path.join(DATA, fn))


        r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "scripts", "build_story.py"), "--clean"])
        if r.returncode:
            print("warning: some story tables were not built (see above); the rest is installed")
        set_culture(CLIENT, "en-US")
    else:
        restored = 0
        if os.path.isdir(ORIG):
            for d, _, names in os.walk(ORIG):
                for name in names:
                    rel = os.path.relpath(os.path.join(d, name), ORIG)
                    shutil.copy2(os.path.join(ORIG, rel), os.path.join(DATA, rel))
                    restored += 1
        print(f"restored {restored} original files")
        set_culture(CLIENT, "ja")
    with open(MARKER, "w", encoding="utf-8") as f:
        f.write(cmd + "\n")
    print(f"UI language is now {cmd}.")


if __name__ == "__main__":
    main()
