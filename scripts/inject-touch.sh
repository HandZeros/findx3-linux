#!/bin/bash
# 用 Find X3 适配版 synaptics_s3908 覆盖内核树原版：
# 实机抓包(§53, 5203 帧)证明 Find X3 的 S3908 报告为 1 + 12*N 字节，
# 每点比 OnePlus 8T 的 11 字节结构多 1 个尾部字节；不改固件配置，
# 只把 struct tcm_report_point 扩为 12 字节并把校验改为 (len - 1) % 12。
# 用法: bash scripts/inject-touch.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-touch.sh <kernel_dir>}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
TD="$KD/drivers/input/touchscreen"

test -f "$TD/synaptics_s3908.c" || { echo "::error::上游 synaptics_s3908.c 不存在"; exit 1; }
cp "$HERE/kernel/touch/synaptics_s3908.c" "$TD/synaptics_s3908.c"
grep -q 'u8 tail;' "$TD/synaptics_s3908.c" || { echo "::error::12-byte point 补丁未生效"; exit 1; }
grep -q '(len - 1) % sizeof(\*point)' "$TD/synaptics_s3908.c" || { echo "::error::报告长度校验未生效"; exit 1; }
echo "Find X3 touch driver (12-byte point) injected into $TD"
