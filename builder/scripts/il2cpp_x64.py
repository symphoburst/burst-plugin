""











import bisect
import json
import re
import struct
import sys

import capstone
import numpy as np


class Image:
    def __init__(self, path):
        self.b = open(path, "rb").read()
        pe = struct.unpack_from("<I", self.b, 0x3C)[0]
        nsec = struct.unpack_from("<H", self.b, pe + 6)[0]
        opt = struct.unpack_from("<H", self.b, pe + 20)[0]
        self.base = struct.unpack_from("<Q", self.b, pe + 24 + 24)[0]
        self.secs = []
        o = pe + 24 + opt
        for i in range(nsec):
            name = self.b[o:o + 8].rstrip(b"\0").decode()
            vsize, va, rsize, raw = struct.unpack_from("<IIII", self.b, o + 8)
            self.secs.append((name, va, vsize, raw, rsize))
            o += 40

    def off(self, rva):
        for name, va, vs, raw, rs in self.secs:
            if va <= rva < va + max(vs, rs):
                return raw + rva - va
        return None

    def code_sections(self):

        for name, va, vs, raw, rs in self.secs:
            if name in (".text", "il2cpp"):
                yield va, self.b[raw:raw + min(vs, rs)]


class Script:
    def __init__(self, path, base):
        d = json.load(open(path, encoding="utf-8"))
        self.methods = sorted((m["Address"], m["Name"]) for m in d["ScriptMethod"])
        self.addrs = [a for a, _ in self.methods]
        sub = base if d["ScriptString"] and d["ScriptString"][0]["Address"] > base else 0
        self.strings = {s["Address"] - sub: s["Value"] for s in d["ScriptString"]}
        self.meta = {s["Address"] - sub: s["Name"] for s in d["ScriptMetadata"]}
        self.metam = {s["Address"] - sub: s["Name"] for s in d["ScriptMetadataMethod"]}
        self.byaddr = {}
        for a, n in self.methods:
            self.byaddr.setdefault(a, n)
        self.bounds = sorted(set(self.addrs) | set(d["Addresses"]))

    def containing(self, rva):
        i = bisect.bisect_right(self.addrs, rva) - 1
        return self.methods[i] if i >= 0 else (0, "?")

    def end_of(self, rva):
        i = bisect.bisect_right(self.bounds, rva)
        return self.bounds[i] if i < len(self.bounds) else rva + 0x400


def annotate(sc, target):
    if target in sc.strings:
        return f'"{sc.strings[target][:80]}"'
    if target in sc.meta:
        return f"<{sc.meta[target]}>"
    if target in sc.metam:
        return f"<method {sc.metam[target]}>"
    if target in sc.byaddr:
        return sc.byaddr[target]
    return None


def dis(img, sc, spec, maxinsn):
    if spec.startswith("0x"):
        starts = [(int(spec, 16), sc.byaddr.get(int(spec, 16), spec))]
    else:
        rx = re.compile(spec)
        starts = [(a, n) for a, n in sc.methods if rx.search(n)][:8]
    md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    for rva, name in starts:
        end = sc.end_of(rva)
        off = img.off(rva)
        code = img.b[off:off + min(end - rva, 0x3000)]
        print(f"\n=== {name} @ 0x{rva:X} (size ~0x{end - rva:X})")
        n = 0
        for ins in md.disasm(code, rva):
            note = ""
            m = re.search(r"\[rip ([+-]) 0x([0-9a-f]+)\]", ins.op_str)
            if m:
                t = ins.address + ins.size + (int(m.group(2), 16) * (1 if m.group(1) == "+" else -1))
                note = annotate(sc, t) or f"0x{t:X}"
            elif ins.mnemonic in ("call", "jmp") and ins.op_str.startswith("0x"):
                t = int(ins.op_str, 16)
                note = annotate(sc, t) or ""
            print(f"  {ins.address:08X}  {ins.mnemonic:6s} {ins.op_str:45s} {('; ' + note) if note else ''}")
            n += 1
            if n >= maxinsn:
                break


def xref(img, sc, targets):
    want = np.array(sorted(targets), dtype=np.int64)
    out = {}
    for va, text in img.code_sections():
        arr = np.frombuffer(text, dtype=np.uint8)

        d = (arr[:-3].astype(np.int64) | (arr[1:-2].astype(np.int64) << 8) |
             (arr[2:-1].astype(np.int64) << 16) | (arr[3:].astype(np.int64) << 24))
        d = np.where(d >= 2**31, d - 2**32, d)
        pos = np.arange(len(d), dtype=np.int64) + va
        tgt = pos + 4 + d
        for h in np.nonzero(np.isin(tgt, want))[0]:
            a, n = sc.containing(int(pos[h]))
            out.setdefault((a, n), set()).add(int(tgt[h]))
    return out


def main():
    img = Image(sys.argv[1])
    sc = Script(sys.argv[2], img.base)
    cmd = sys.argv[3]
    if cmd == "dis":
        dis(img, sc, sys.argv[4], int(sys.argv[5]) if len(sys.argv) > 5 else 400)
    elif cmd == "xref-string":
        targets = {a for a, v in sc.strings.items() if v == sys.argv[4]}
        for (a, n), _ in sorted(xref(img, sc, targets).items()):
            print(f"  0x{a:X}  {n}")
    elif cmd == "xref-method":
        rx = re.compile(sys.argv[4])
        targets = {a for a, n in sc.methods if rx.search(n)}
        for (a, n), t in sorted(xref(img, sc, targets).items()):
            print(f"  0x{a:X}  {n}  -> {', '.join(sc.byaddr[x] for x in sorted(t))[:150]}")


if __name__ == "__main__":
    main()
