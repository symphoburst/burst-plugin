""










import json
import re
import sys


JP = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff01-\uff5e]")


def load_catalog(path):
    if path.endswith(".json"):
        d = json.load(open(path, encoding="utf-8"))
        return {k.replace("\\n", "\n"): v for k, v in d.items()}

    cat, cur, key, buf = {}, None, None, {}
    def unq(s):
        return json.loads(s)
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if line.startswith("msgid "):
            if "msgid" in buf and "msgstr" in buf:
                cat[buf["msgid"]] = buf["msgstr"]
            buf = {"msgid": unq(line[6:])}
            key = "msgid"
        elif line.startswith("msgstr "):
            buf["msgstr"] = unq(line[7:])
            key = "msgstr"
        elif line.startswith("msgstr[0] "):
            buf["msgstr"] = unq(line[10:])
            key = "msgstr"
        elif line.startswith('"') and key:
            buf[key] = buf.get(key, "") + unq(line)
        elif not line.strip():
            key = None
    if "msgid" in buf and "msgstr" in buf:
        cat[buf["msgid"]] = buf["msgstr"]
    cat.pop("", None)
    return cat


def main():
    import capstone
    sys.path.insert(0, __import__("os").path.dirname(__file__))
    from il2cpp_x64 import Image, Script, xref
    img = Image(sys.argv[1])
    sc = Script(sys.argv[2], img.base)
    cat = load_catalog(sys.argv[3])
    out = sys.argv[4]
    targets = {a for a, n in sc.methods if re.search(r"Diva\.Localize\.LocalizeManager\$\$GetString$", n)}
    callers = xref(img, sc, targets)
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    found = {}
    unresolved = 0
    for (a, name), _ in callers.items():
        if a in targets:
            continue
        end = sc.end_of(a)
        off = img.off(a)
        recent = []
        insns = list(md.disasm(img.b[off:off + min(end - a, 0x8000)], a))
        for i, ins in enumerate(insns):
            m = re.search(r"\[rip ([+-]) 0x([0-9a-f]+)\]", ins.op_str)
            if m:
                t = ins.address + ins.size + int(m.group(2), 16) * (1 if m.group(1) == "+" else -1)
                if t in sc.strings:
                    recent.append((i, sc.strings[t]))
            if ins.mnemonic == "call" and ins.op_str.startswith("0x") and int(ins.op_str, 16) in targets:
                lit = next((s for j, s in reversed(recent) if i - j <= 40), None)
                if lit is None:
                    unresolved += 1
                    continue
                found.setdefault(lit, set()).add(name)
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write("msgid\tin_global\tcallers\n")
        for k in sorted(found):
            esc = k.replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t")
            f.write(f"{esc}\t{int(k in cat)}\t{'; '.join(sorted(found[k]))[:300]}\n")
    jp = [k for k in found if JP.search(k)]
    hit = [k for k in jp if k in cat]
    print(f"call sites without a nearby literal: {unresolved}")
    print(f"distinct literals passed to GetString: {len(found)} (Japanese: {len(jp)})")
    print(f"already in the Global catalog: {len(hit)} ({100 * len(hit) // max(1, len(jp))}%)")
    print(f"Global catalog entries: {len(cat)}; used by 8.4 code: {len(set(cat) & set(found))}")


if __name__ == "__main__":
    main()
