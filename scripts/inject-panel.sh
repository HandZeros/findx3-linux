#!/bin/bash
# 把 Find X3 面板驱动（Samsung S6E3HC3）注入内核树，幂等可重跑。
# 用法: bash scripts/inject-panel.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-panel.sh <kernel_dir>}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
PD="$KD/drivers/gpu/drm/panel"

cp "$HERE/kernel/panel-s6e3hc3/panel-samsung-s6e3hc3.c" "$PD/"

if ! grep -q "DRM_PANEL_SAMSUNG_S6E3HC3" "$PD/Kconfig"; then
	python3 - "$PD/Kconfig" "$HERE/kernel/panel-s6e3hc3/Kconfig.entry" <<'PYEOF'
import sys

kconfig, entry_path = sys.argv[1], sys.argv[2]
s = open(kconfig).read()
entry = open(entry_path).read()
idx = s.rfind("endmenu")
if idx < 0:
    raise SystemExit("endmenu not found in panel Kconfig")
open(kconfig, "w").write(s[:idx] + entry + s[idx:])
PYEOF
fi

if ! grep -q "panel-samsung-s6e3hc3" "$PD/Makefile"; then
	echo 'obj-$(CONFIG_DRM_PANEL_SAMSUNG_S6E3HC3) += panel-samsung-s6e3hc3.o' >> "$PD/Makefile"
fi

echo "panel driver injected into $PD"
