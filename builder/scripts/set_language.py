""










import json
import os
import sys
import winreg

PREFS = "prefs.json"
REG_VALUE = "current_culture_h4082352479"
CULTURE = {"EN": "en-US", "JP": "ja"}


def registry_key(client):
    ""
    info = os.path.join(client, "DMM_Symphogear_Data", "app.info")
    with open(info, encoding="utf-8") as f:
        lines = [line.strip() for line in f.read().splitlines()]
    if len(lines) < 2 or not lines[0] or not lines[1]:
        raise SystemExit(f"no company and product name in {info}")
    return rf"Software\{lines[0]}\{lines[1]}"


def set_culture(client, culture):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, registry_key(client)) as k:
        winreg.SetValueEx(k, REG_VALUE, 0, winreg.REG_BINARY, culture.encode("ascii") + b"\0")


def get_culture(client):
    ""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, registry_key(client)) as k:
            value = winreg.QueryValueEx(k, REG_VALUE)[0]
    except OSError:
        return None
    if isinstance(value, bytes):
        value = value.decode("utf-8", "replace")
    return value.rstrip("\0").strip() or None


def prefs_culture(save_dir):
    ""

    with open(os.path.join(save_dir, PREFS), encoding="utf-8") as f:
        value = json.load(f).get("string", {}).get("current_culture")
    return value.strip() if isinstance(value, str) and value.strip() else None


def language(client, save_dir=None):
    ""

    if save_dir and os.path.isfile(os.path.join(save_dir, PREFS)):
        culture, where = prefs_culture(save_dir), "prefs.json"
    else:
        culture, where = get_culture(client), "current_culture"
    if culture:
        return ("EN" if culture.lower().startswith("en") else "JP"), f"{where} {culture}"
    marker = os.path.join(client, "DMM_Symphogear_Data", "ui_language.txt")
    if os.path.exists(marker):
        with open(marker, encoding="utf-8-sig") as f:
            s = f.read().strip().upper()
        if s in CULTURE:
            return s, "ui_language.txt, current_culture not set"
    return "EN", "default, no setting"


def main():
    if len(sys.argv) != 3 or sys.argv[2].upper() not in ("EN", "JP", "STATUS"):
        sys.exit(__doc__)
    client, cmd = sys.argv[1], sys.argv[2].upper()
    if not os.path.isfile(os.path.join(client, "DMM_Symphogear_Data", "app.info")):
        sys.exit(f"not a client folder (no DMM_Symphogear_Data\\app.info): {client}")
    if cmd != "STATUS":
        set_culture(client, CULTURE[cmd])
    lang, source = language(client)
    print(f"{registry_key(client)}: language {lang} (from {source})")


if __name__ == "__main__":
    main()
