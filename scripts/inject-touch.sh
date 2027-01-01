#!/bin/bash
# 用 Find X3 适配版 synaptics_s3908 覆盖内核树原版：
# 实机抓包(§53/§60, 18421 帧)证明 Find X3 的 S3908 报告为 1 + 12*N 字节，
# 每点 12 字节且 {idx:4, class:4, x:12, y:12} 从每点偏移 0 开始（不是 2）；
# 不改固件配置，修正 struct tcm_report_point 布局与 12-bit 坐标解析。
# 用法: bash scripts/inject-touch.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-touch.sh <kernel_dir>}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
TD="$KD/drivers/input/touchscreen"

test -f "$TD/synaptics_s3908.c" || { echo "::error::上游 synaptics_s3908.c 不存在"; exit 1; }
cp "$HERE/kernel/touch/synaptics_s3908.c" "$TD/synaptics_s3908.c"
grep -q 'u8 idx_class;' "$TD/synaptics_s3908.c" || { echo "::error::v42 偏移 0 结构未生效"; exit 1; }
grep -q 'le16_to_cpu(point->x) & 0xfff' "$TD/synaptics_s3908.c" || { echo "::error::12-bit 坐标解析未生效"; exit 1; }
grep -q '(len - 1) % sizeof(\*point)' "$TD/synaptics_s3908.c" || { echo "::error::报告长度校验未生效"; exit 1; }
echo "Find X3 touch driver (v42 offset-0 12-byte point) injected into $TD"
