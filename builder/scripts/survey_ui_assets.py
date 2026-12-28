""









import collections
import os
import re
import struct
import sys

import UnityPy

JP = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uff01-\uff5e]")


class R:
    def __init__(self, b, p=0):
        self.b, self.p = b, p

    def i32(self):
        v = struct.unpack_from("<i", self.b, self.p)[0]
        self.p += 4
        return v

    def f32(self):
        v = struct.unpack_from("<f", self.b, self.p)[0]
        self.p += 4
        return v

    def u8(self):
        v = self.b[self.p]
        self.p += 1
        return v

    def align(self):
        self.p = (self.p + 3) & ~3

    def pptr(self):
        f = self.i32()
        pid = struct.unpack_from("<q", self.b, self.p)[0]
        self.p += 8
        return f, pid

    def string(self):
        n = self.i32()
        if n < 0 or n > len(self.b) - self.p:
            raise ValueError("bad string")
        s = self.b[self.p:self.p + n].decode("utf-8")
        self.p += n
        self.align()
        return s


def parse_text(raw):
    ""
    r = R(raw)
    r.pptr()
    r.u8(); r.align()
    r.pptr()
    r.string()
    r.pptr()
    color = [r.f32() for _ in range(4)]
    r.u8(); r.align()
    ncalls = r.i32()
    for _ in range(ncalls):
        r.pptr(); r.string(); r.i32()
        r.pptr(); r.string(); r.i32(); r.f32(); r.string(); r.u8(); r.align()
        r.i32()

    font = r.pptr()
    size_off = r.p
    size = r.i32()
    style = r.i32()
    best_off = r.p
    best = r.u8(); r.align()
    min_off = r.p
    mn, mx, align = r.i32(), r.i32(), r.i32()
    r.u8(); r.align()
    r.u8(); r.align()
    hov, vov = r.i32(), r.i32()
    r.f32()
    text_off = r.p
    text = r.string()
    if not (0 <= size <= 400 and best in (0, 1) and hov in (0, 1) and vov in (0, 1)):
        return None

    return dict(font=font, size=size, best=best, min=mn, max=mx, hov=hov, vov=vov, text=text,
                size_off=size_off, best_off=best_off, min_off=min_off, text_off=text_off, text_end=r.p)


def go_path(env_file, go_obj, cache):
    parts = []
    go = go_obj
    for _ in range(40):
        try:
            d = go.read()
        except Exception:
            break
        parts.append(d.m_Name)
        tr = None
        for c in d.m_Component:
            pp = c.component if hasattr(c, "component") else c[1] if isinstance(c, tuple) else c
            try:
                if pp.type.name in ("RectTransform", "Transform"):
                    tr = pp.read()
                    break
            except Exception:
                continue
        if tr is None or not tr.m_Father or tr.m_Father.path_id == 0:
            break
        try:
            go = tr.m_Father.read().m_GameObject
        except Exception:
            break
    return "/".join(reversed(parts))


def rect_size(go_ptr):
    try:
        d = go_ptr.read()
        for c in d.m_Component:
            pp = c.component if hasattr(c, "component") else c
            if pp.type.name == "RectTransform":
                t = pp.read()
                return round(t.m_SizeDelta.x), round(t.m_SizeDelta.y)
    except Exception:
        pass
    return None


def main():
    data, out = sys.argv[1], sys.argv[2]
    cat = {}
    if len(sys.argv) > 3:
        sys.path.insert(0, os.path.dirname(__file__))
        from survey_ui_strings import load_catalog
        cat = load_catalog(sys.argv[3])
    files = sorted(f for f in os.listdir(data)
                   if re.fullmatch(r"(level\d+|sharedassets\d+\.assets|resources\.assets)", f))
    rows = []
    fonts = collections.Counter()
    script_names = {}
    font_names = {}
    for fn in files:
        env = UnityPy.load(os.path.join(data, fn))
        for o in env.objects:
            if o.type.name == "Font":
                try:
                    font_names[(fn.lower(), o.path_id)] = o.read().m_Name
                except Exception:
                    pass
    print("fonts in the client:", sorted(set(font_names.values())))
    bad = 0
    for fn in files:
        env = UnityPy.load(os.path.join(data, fn))
        for o in env.objects:
            if o.type.name != "MonoBehaviour":
                continue
            raw = o.get_raw_data()
            try:
                r = R(raw)
                r.pptr(); r.u8(); r.align()
                sf, sp = r.pptr()
            except Exception:
                continue
            key = (o.assets_file.name, sf, sp)
            if key not in script_names:
                try:
                    mb = o.read(check_read=False)
                    s = mb.m_Script.read()
                    script_names[key] = f"{s.m_Namespace}.{s.m_ClassName}"
                except Exception:
                    script_names[key] = "?"
            cls = script_names[key]
            if not (cls == "UnityEngine.UI.Text" or (cls.split(".")[-1].endswith("Text") and "UI" in cls)):
                if cls != "UnityEngine.UI.Text":
                    pass
            if cls != "UnityEngine.UI.Text":

                if not cls.endswith("Text"):
                    continue
            try:
                t = parse_text(raw)
            except Exception:
                t = None
            if t is None:
                bad += 1
                continue
            mb = o.read(check_read=False)
            ff, fp = t["font"]
            fontname = "none"
            if fp:
                try:
                    src = o.assets_file.externals[ff - 1].path if ff else fn
                except Exception:
                    src = f"ext{ff}"
                src = os.path.basename(src).lower()
                fontname = font_names.get((src, fp), f"{src}:{fp}")
            path = go_path(o.assets_file, mb.m_GameObject, {})
            size = rect_size(mb.m_GameObject)
            fonts[fontname] += 1
            rows.append((fn, cls, path, size, t, fontname))
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write("file\tclass\tpath\trect_w\trect_h\tfont\tsize\tbest_fit\tmin\tmax\thoverflow\tvoverflow\tin_global\ttext\n")
        for fn, cls, path, size, t, fontname in rows:
            w, h = size if size else ("", "")
            esc = t["text"].replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("\t", "\\t")
            f.write(f"{fn}\t{cls}\t{path}\t{w}\t{h}\t{fontname}\t{t['size']}\t{t['best']}\t{t['min']}\t"
                    f"{t['max']}\t{t['hov']}\t{t['vov']}\t{int(t['text'] in cat)}\t{esc}\n")
    jp = [r for r in rows if JP.search(r[4]["text"])]
    distinct = {r[4]["text"] for r in jp}
    print(f"files scanned: {len(files)}; Text components: {len(rows)} (unparsed: {bad})")
    print(f"with Japanese text: {len(jp)}; distinct Japanese strings: {len(distinct)}")
    if cat:
        hit = [s for s in distinct if s in cat]
        print(f"distinct Japanese strings already in the Global catalog: {len(hit)}")
    print("classes:", collections.Counter(r[1] for r in rows).most_common(8))
    print("fonts:", fonts.most_common(8))
    print("best-fit on:", sum(1 for r in jp if r[4]["best"]), "of", len(jp))


if __name__ == "__main__":
    main()
