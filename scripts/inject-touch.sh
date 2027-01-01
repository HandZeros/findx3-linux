#!/bin/bash
# 用 Find X3 适配版 synaptics_s3908 覆盖内核树原版：
# probe 时主动下发 SET_TOUCH_REPORT_CONFIG(0x26)，把固件报告布局固定为驱动
# 硬编码的 11 字节点格式，避免 Find X3 出厂默认报告配置导致
# "invalid touch report length" 每 6ms 刷屏。
# 用法: bash scripts/inject-touch.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-touch.sh <kernel_dir>}"
HERE="$(cd "$(dirname "$0")/.." && pwd)"
TD="$KD/drivers/input/touchscreen"

test -f "$TD/synaptics_s3908.c" || { echo "::error::上游 synaptics_s3908.c 不存在"; exit 1; }
cp "$HERE/kernel/touch/synaptics_s3908.c" "$TD/synaptics_s3908.c"
grep -q 'TCM_SET_TOUCH_REPORT_CONFIG' "$TD/synaptics_s3908.c"
echo "Find X3 touch driver injected into $TD"
