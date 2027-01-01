#!/bin/bash
# Fix Find X3 sporadic black screen (bl_power=1 / brightness=0) caused by
# cmd-mode DSI 58ms idle power collapse on the S6E3HC3 panel.
# DPU encoder disables DSI resources and backlight after 58ms without a new
# frame; the 20s backlight-watch timer only recovers afterwards.
# 用法: bash scripts/inject-display.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-display.sh <kernel_dir>}"
F="$KD/drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c"

test -f "$F" || { echo "::error::$F 不存在"; exit 1; }

python3 - "$F" <<'PYEOF'
import sys
p = sys.argv[1]
s = open(p).read()
old = "\tif (disp_info->intf_type != INTF_WB)\n\t\tdpu_enc->idle_pc_supported =\n\t\t\t\tdpu_kms->catalog->caps->has_idle_pc;\n"
new = ("\tif (disp_info->intf_type != INTF_WB)\n"
       "\t\t/* Find X3 S6E3HC3 cmd-mode panel: disable 58ms idle power\n"
       "\t\t * collapse to avoid sporadic DSI resource disable / bl_power=1. */\n"
       "\t\tdpu_enc->idle_pc_supported = false;\n")
if "dpu_enc->idle_pc_supported = false;" in s:
    print("idle_pc_supported = false already applied")
elif old in s:
    assert s.count(old) == 1, f"anchor not unique: {s.count(old)}"
    open(p, "w").write(s.replace(old, new, 1))
    print("patched idle_pc_supported = false")
else:
    raise SystemExit("::error::dpu_encoder.c idle_pc_supported anchor not found")
PYEOF

grep -q 'dpu_enc->idle_pc_supported = false;' "$F" || { echo "::error::显示 idle_pc 补丁未生效"; exit 1; }
echo "Find X3 display idle_pc fix injected into $F"
