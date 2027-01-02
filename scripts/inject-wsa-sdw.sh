#!/bin/bash
# Find X3 WSA881x / swr0 SoundWire resume fix.
#
# Mainline wsa881x.c sets clk_stop_mode1=true, which makes the Qualcomm
# SoundWire controller mark clock_stop_not_supported=true and perform
# SWRM_COMP_SW_RESET + full re-enumeration on every runtime resume.
# On Find X3 (F.21), WSA881x SD_N is kept high by TLMM pinctrl gpio127/129
# and swr1/swr2 already work with the clock-stop path; forcing swr0 through
# the same path avoids the "link failed to connect" / -ETIMEDOUT on playback.
#
# 用法: bash scripts/inject-wsa-sdw.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-wsa-sdw.sh <kernel_dir>}"
F="$KD/sound/soc/codecs/wsa881x.c"

test -f "$F" || { echo "::error::$F 不存在"; exit 1; }

python3 - "$F" <<'PYEOF'
import sys
p = sys.argv[1]
s = open(p).read()
old = "\tpdev->prop.clk_stop_mode1 = true;\n"
new = ("\t/* Find X3: keep swr0 on the clock-stop resume path like swr1/swr2;\n"
       "\t * full SW_RESET re-enumeration fails with SD_N held high. */\n"
       "\tpdev->prop.clk_stop_mode1 = false;\n")
if "clk_stop_mode1 = false;" in s:
    print("clk_stop_mode1 = false already applied")
elif old in s:
    assert s.count(old) == 1, f"anchor not unique: {s.count(old)}"
    open(p, "w").write(s.replace(old, new, 1))
    print("patched clk_stop_mode1 = false")
else:
    raise SystemExit("::error::wsa881x.c clk_stop_mode1 anchor not found")
PYEOF

grep -q 'clk_stop_mode1 = false;' "$F" || { echo "::error::WSA SoundWire 补丁未生效"; exit 1; }
echo "Find X3 WSA SoundWire fix injected into $F"
