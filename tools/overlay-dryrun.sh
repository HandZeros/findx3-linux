#!/usr/bin/env bash
# 离线枚举：主线 DTB 套原厂 dtbo entry27 时，__fixups__ 引用了哪些 label、
# 我们的 DTB 缺少哪些。**零刷写、纯本地分析**（WSL/Ubuntu 内运行）。
#
# 背景（bringup-log 第二十三节）：ABL 强制对主线 DTB 应用 stock dtbo overlay，
# 我们的 DTB /__symbols__ 为空 → 0/172 fixup 失败 → 内核不启动。
# 本脚本不做 overlay，只做符号对照：
#   1. 从 stock dtbo.img 提取 entry27（ro.boot.dtbo_idx=27）
#   2. dtc 反编译，取 __fixups__ 里被引用的全部 label
#   3. 与我们 DTB 的 __symbols__（需 dtc -@ 编译才有）对照，列出缺失清单
#
# 用法：bash tools/overlay-dryrun.sh <our.dtb> <stock-dtbo.img>
#   our.dtb      = 我们编出的 sm8250-oppo-findx3.dtb（务必带 /__symbols__，即 DTC_FLAGS += -@）
#   stock-dtbo.img = 原厂 dtbo 分区镜像（本地备份，勿入库），如 C:/FindX3_Backup/partitions/dtbo.img
set -euo pipefail

OURS="${1:?用法: overlay-dryrun.sh our.dtb stock-dtbo.img}"
DTBO="${2:?缺 stock dtbo.img 路径}"
IDX="${IDX:-27}"
command -v dtc >/dev/null || { echo "!! 缺 dtc（apt install device-tree-compiler）" >&2; exit 1; }

TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT

# 1) 提取 dtbo entry $IDX 为裸 dtbo blob（Android dt_table 格式：40B 头 + 32B/项）
python3 - "$DTBO" "$IDX" "$TMP/entry$IDX.dtbo" <<'PYEOF'
import struct, sys
data = open(sys.argv[1], 'rb').read()
idx = int(sys.argv[2])
magic, total_size, header_size, entry_size, entry_count = struct.unpack_from('>5I', data, 0)
assert magic == 0xd7b7ab1e, f"bad dt_table magic {magic:#x}"
assert entry_size == 32 and idx < entry_count, f"bad dt_table (count={entry_count})"
e = header_size + idx * entry_size
# Find X3 原厂 dtbo.img 条目为 (size, offset) 大端序，offset 处为 FDT magic d00dfeed
size, off = struct.unpack_from('>2I', data, e)
assert data[off:off+4] == b'\xd0\x0d\xfe\xed', f"entry{idx} FDT magic mismatch at {off}"
open(sys.argv[3], 'wb').write(data[off:off+size])
print(f"entry{idx}: offset={off} size={size}")
PYEOF

dtc -I dtb -O dts "$TMP/entry$IDX.dtbo" > "$TMP/e27.dts"
dtc -I dtb -O dts "$OURS" > "$TMP/ours.dts"

# 2) __fixups__ 的属性名 = overlay 需要的 label
sed -n '/__fixups__ {/,/};/p' "$TMP/e27.dts" | grep -oE '^\s*[A-Za-z0-9_@,.+-]+\s*=' \
    | tr -d ' =:' | sort -u > "$TMP/needed.txt"

# 3) 我们 DTB 的 __symbols__
sed -n '/__symbols__ {/,/};/p' "$TMP/ours.dts" | grep -oE '^\s*[A-Za-z0-9_@,.+-]+\s*=' \
    | tr -d ' =:' | sort -u > "$TMP/have.txt"

echo "== entry$IDX __fixups__ 需要 label 数：$(wc -l < "$TMP/needed.txt")"
echo "== 我们的 DTB /__symbols__ label 数：$(wc -l < "$TMP/have.txt")"
if [ ! -s "$TMP/have.txt" ]; then
    echo "!! 我们的 DTB 没有 /__symbols__ —— 编译时加 -@（DTC_FLAGS_<name> += -@）再重试" >&2
fi
MISSING=$(comm -23 "$TMP/needed.txt" "$TMP/have.txt")
echo "== 缺失 label 数：$(printf '%s\n' "$MISSING" | grep -c . || true)"
echo "== 缺失清单（写入 tools/out/missing-labels.txt）=="
mkdir -p tools/out
{ echo "# entry$IDX __fixups__ 缺失 label（$(date -Is)）"; echo "$MISSING"; } | tee tools/out/missing-labels.txt
echo
echo "下一步：在 DTS 里为缺失 label 提供同名标签（或确认该 fixup 可安全忽略），重编 dtb 再对照，直到缺失=0。"
