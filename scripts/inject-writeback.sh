#!/bin/bash
# Draft (NOT wired into CI): K40-fnOS V3.2.0 Issue #5 writeback stability fix.
# omnipha 7.3.9 already contains the jbd2 checkpoint.c nr_to_scan exact-decrement
# and ufshcd.c __set_current_state(TASK_UNINTERRUPTIBLE) fixes. The remaining
# md-llbitmap.c timeout path still lacks wake_up(&pctl->wait) after resurrecting
# the percpu_ref, so a timed-out suspend can leave llbitmap_raise_barrier()
# blocked forever on pctl->wait.
#
# NOTE: findx3_defconfig has CONFIG_BLK_DEV_MD=m and CI uses SKIP_MODULES=1,
# so md-mod.ko is never built/loaded on Find X3. Only wire this in if MD/RAID
# becomes built-in. See docs/writeback-issue5-audit.md.
# 用法: bash scripts/inject-writeback.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-writeback.sh <kernel_dir>}"
F="$KD/drivers/md/md-llbitmap.c"

test -f "$F" || { echo "::error::$F 不存在"; exit 1; }

python3 - "$F" <<'PYEOF'
import sys
p = sys.argv[1]
s = open(p).read()
old = ("\tif (!wait_event_timeout(pctl->wait, percpu_ref_is_zero(&pctl->active),\n"
       "\t\t\tllbitmap->mddev->bitmap_info.daemon_sleep * HZ)) {\n"
       "\t\tpercpu_ref_resurrect(&pctl->active);\n"
       "\t\treturn -ETIMEDOUT;\n"
       "\t}\n")
new = ("\tif (!wait_event_timeout(pctl->wait, percpu_ref_is_zero(&pctl->active),\n"
       "\t\t\tllbitmap->mddev->bitmap_info.daemon_sleep * HZ)) {\n"
       "\t\tpercpu_ref_resurrect(&pctl->active);\n"
       "\t\t/* Issue #5: wake waiters after resurrect so a timeout does not\n"
       "\t\t * strand llbitmap_raise_barrier() on pctl->wait. */\n"
       "\t\twake_up(&pctl->wait);\n"
       "\t\treturn -ETIMEDOUT;\n"
       "\t}\n")
if "wake_up(&pctl->wait);\n\t\treturn -ETIMEDOUT;" in s:
    print("llbitmap_suspend_timeout wake_up already applied")
elif s.count(old) == 1:
    open(p, "w").write(s.replace(old, new, 1))
    print("patched llbitmap_suspend_timeout wake_up")
else:
    raise SystemExit(f"::error::md-llbitmap.c anchor not unique/found: {s.count(old)}")
PYEOF

grep -q 'wake_up(&pctl->wait);' "$F" || { echo "::error::writeback 补丁未生效"; exit 1; }
echo "Issue #5 md-llbitmap wake_up fix injected into $F"
