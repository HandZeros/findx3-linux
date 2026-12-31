#!/usr/bin/env bash
# 解析内核源码目录。CI 里用 KERNEL_DIR 环境变量覆盖；本地默认 ~/findx3-fnos/kernel/linux。
set -euo pipefail
if [ -n "${KERNEL_DIR:-}" ]; then
    echo "$KERNEL_DIR"
else
    echo "$HOME/findx3-fnos/kernel/linux"
fi
