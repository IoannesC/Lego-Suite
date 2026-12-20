#!/usr/bin/env bash
set -e

echo "Desinstalando LeGO Suite Desktop..."
pkill -f "lego_suite_desktop.py" 2>/dev/null || true
for _ in $(seq 1 20); do
  pgrep -f "lego_suite_desktop.py" >/dev/null || break
  sleep 0.1
done
pkill -9 -f "lego_suite_desktop.py" 2>/dev/null || true
rm -rf "$HOME/.local/share/lego-suite-desktop" 2>/dev/null || sudo rm -rf "$HOME/.local/share/lego-suite-desktop"
rm -f "$HOME/.local/share/applications/lego-suite-desktop.desktop"
rm -f "$HOME/.config/autostart/lego-suite-desktop.desktop"
rm -f "$HOME/Escritorio/LeGO Suite.desktop" "$HOME/Desktop/LeGO Suite.desktop"

KWIN_RULES="$HOME/.config/kwinrulesrc"
if [ -f "$KWIN_RULES" ]; then
  /usr/bin/python3 - "$KWIN_RULES" << 'EOF'
import configparser
import sys

path = sys.argv[1]
cfg = configparser.RawConfigParser(strict=False)
cfg.optionxform = str
cfg.read(path, encoding="utf-8")

removed = []
for sec in list(cfg.sections()):
    if sec == "General":
        continue
    if (
        cfg.get(sec, "wmclass", fallback="") == "lego-suite-desktop"
        or cfg.get(sec, "Description", fallback="") == "LeGO Suite Top Right"
    ):
        cfg.remove_section(sec)
        removed.append(sec)

if removed and cfg.has_section("General"):
    rules_raw = cfg.get("General", "rules", fallback="").strip()
    rules_list = [r.strip() for r in rules_raw.split(",") if r.strip() and r.strip() not in removed]
    cfg.set("General", "rules", ",".join(rules_list))
    cfg.set("General", "count", str(len(rules_list)))
    with open(path, "w", encoding="utf-8") as f:
        cfg.write(f, space_around_delimiters=False)
EOF
  qdbus6 org.kde.KWin /KWin reconfigure 2>/dev/null || true
fi

echo "¡LeGO Suite Desktop desinstalado correctamente!"
