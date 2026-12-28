""




import json
import struct


def _unq(s):

    return json.loads(s)


def _q(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\r", "\\r") \
        .replace("\n", "\\n") + '"'


def read_po(path_or_text, is_text=False):
    text = path_or_text if is_text else open(path_or_text, encoding="utf-8").read()
    entries, cur, key = [], None, None

    def flush():
        if cur is not None and "msgid" in cur:
            cur.setdefault("msgstr", "")
            entries.append(cur)

    cur = {"comments": [], "flags": set()}
    for line in text.splitlines():
        s = line.strip()
        if not s:
            flush()
            cur, key = {"comments": [], "flags": set()}, None
            continue
        if s.startswith("#~"):
            continue
        if s.startswith("#,"):
            cur["flags"] |= {f.strip() for f in s[2:].split(",") if f.strip()}
        elif s.startswith("#"):
            if "msgid" in cur:
                flush()
                cur, key = {"comments": [], "flags": set()}, None
            cur["comments"].append(s)
        elif s.startswith("msgid_plural "):
            key = "plural"
            cur["plural"] = _unq(s[13:])
        elif s.startswith("msgid "):
            if "msgid" in cur:
                flush()
                cur = {"comments": [], "flags": set()}
            key = "msgid"
            cur["msgid"] = _unq(s[6:])
        elif s.startswith("msgstr[0] "):
            key = "msgstr"
            cur["msgstr"] = _unq(s[10:])
        elif s.startswith("msgstr["):
            key = None
        elif s.startswith("msgstr "):
            key = "msgstr"
            cur["msgstr"] = _unq(s[7:])
        elif s.startswith('"') and key:
            cur[key] = cur.get(key, "") + _unq(s)
    flush()
    return entries


def header(lang="en_US"):
    return ("Language: %s\nMIME-Version: 1.0\nContent-Type: text/plain; charset=UTF-8\n"
            "Content-Transfer-Encoding: 8bit\nPlural-Forms: nplurals=2; plural=(n != 1);\n" % lang)


def write_po(path, entries, top_comment="", lang="en_US"):
    out = []
    if top_comment:
        out += ["# " + l if l else "#" for l in top_comment.splitlines()]
    out += ['msgid ""', 'msgstr ""'] + [_q(l + "\n") for l in header(lang).splitlines()] + [""]
    for e in entries:
        if e["msgid"] == "":
            continue
        out += e.get("comments", [])
        if e.get("flags"):
            out.append("#, " + ", ".join(sorted(e["flags"])))
        out.append("msgid " + _q(e["msgid"]))
        out.append("msgstr " + _q(e.get("msgstr", "")))
        out.append("")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(out))


def write_mo(path, catalog, lang="en_US"):
    ""
    items = {"": header(lang)}
    items.update({k: v for k, v in catalog.items() if k and v})
    keys = sorted(items, key=lambda k: k.encode("utf-8"))
    ids = [k.encode("utf-8") for k in keys]
    strs = [items[k].encode("utf-8") for k in keys]
    n = len(keys)
    o_tab = 28
    t_tab = o_tab + 8 * n
    data_off = t_tab + 8 * n
    blob, otab, ttab = b"", [], []
    for b in ids:
        otab.append((len(b), data_off + len(blob)))
        blob += b + b"\0"
    for b in strs:
        ttab.append((len(b), data_off + len(blob)))
        blob += b + b"\0"
    with open(path, "wb") as f:
        f.write(struct.pack("<7I", 0x950412DE, 0, n, o_tab, t_tab, 0, 0))
        for l, o in otab:
            f.write(struct.pack("<2I", l, o))
        for l, o in ttab:
            f.write(struct.pack("<2I", l, o))
        f.write(blob)
