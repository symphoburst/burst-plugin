""









import hashlib
import importlib.util
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
IMPORT_NAMES = {"pycryptodome": "Crypto"}


def main():
    try:
        with open(os.path.join(HERE, "module.json"), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError) as e:
        print(f"fail: module.json unreadable: {e}")
        return 1
    print(f"version: {m.get('version', '?')}")
    fails = 0
    listed = m.get("files", {})
    for rel, want in listed.items():
        p = os.path.join(HERE, *rel.split("/"))
        if not os.path.isfile(p):
            print(f"fail: missing {rel}")
            fails += 1
            continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        if h.hexdigest() != want:
            print(f"fail: changed {rel}")
            fails += 1
    extra = []
    for base, dirs, names in os.walk(HERE):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for n in names:
            rel = os.path.relpath(os.path.join(base, n), HERE).replace("\\", "/")
            if rel != "module.json" and rel not in listed and not rel.endswith(".pyc"):
                extra.append(rel)
    for rel in sorted(extra)[:20]:
        print(f"fail: not part of the module: {rel}")
    fails += len(extra)
    if not fails:
        src = ", ".join(f"{k} {v.get('commit')}" for k, v in m.get("source", {}).items())
        print(f"ok: {m.get('id')} {m.get('version')}: {len(listed)} files as built ({src})")
    for pkg in m.get("requires", {}).get("python_packages", []):
        name = pkg.split("==")[0].split(">=")[0].strip()
        mod = IMPORT_NAMES.get(name.lower(), name)
        if importlib.util.find_spec(mod) is None:
            print(f"warn: Python package {pkg} not installed (the launcher installs it)")
        else:
            print(f"ok: Python package {name}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
