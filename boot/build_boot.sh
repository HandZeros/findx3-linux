#!/usr/bin/env bash
# 打包 Find X3 测试用 boot 镜像（B3）。
# 依据真机取证（docs/findx3-inventory.md）：
#   原厂 boot = Android boot header **v2**，page_size 4096，DTB 在 boot 自带 dtb 段（dtb_addr 0x1f00000）
#   无 vendor_boot，无 _a/_b 槽。 各地址与 mkbootimg 参数见 tools/mkbootimg.py 文件头（实测值）。
# 打包器：tools/mkbootimg.py（纯 stdlib，已用原厂 boot 分量做过往返校验：除 id 外逐字节一致）。
# 用法：bash boot/build_boot.sh   → out/boot-fnos-test.img（只用于 fastboot boot，不写盘）
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
KERNEL_DIR="$(bash "$ROOT/scripts/kernel-dir.sh")"
OUT="$ROOT/out"
IMG="$KERNEL_DIR/arch/arm64/boot/Image"
DTB="${DTB:-$OUT/sm8250-oppo-findx3.dtb}"
[ -f "$DTB" ] || DTB="$KERNEL_DIR/arch/arm64/boot/dts/qcom/sm8250-oppo-findx3.dtb"
INITRD="${INITRD:-$OUT/initramfs.cpio.gz}"
# B3 默认 cmdline：串口控制台 + earlycon（无串口也能进 pstore console），loglevel=8/ignore_loglevel 让 dmesg 尽量全
# 进 ramoops；androidboot.* 主线不解析，保留只为与原厂对比日志；panic=-1 不自动重启（便于保持 pstore 现场）。
CMDLINE_DEFAULT="console=ttyMSM0,115200n8 earlycon=msm_geni_serial,0xa90000 loglevel=8 ignore_loglevel androidboot.hardware=qcom androidboot.usbcontroller=a600000.dwc3 lpm_levels.sleep_disabled=1 swiotlb=2048 loop.max_part=7 panic=-1"
CMDLINE="${CMDLINE:-$CMDLINE_DEFAULT}"
OUTIMG="$OUT/boot-fnos-test.img"

PY="$(command -v python3 || command -v python || true)"
[ -n "$PY" ] || { echo "!! 找不到 python3（apt-get install -y python3）" >&2; exit 1; }
for f in "$IMG" "$DTB" "$INITRD"; do [ -f "$f" ] || { echo "缺少 $f（先 make kernel / dtb / initramfs）" >&2; exit 1; }; done

mkdir -p "$OUT"
"$PY" "$ROOT/tools/mkbootimg.py" \
  --kernel "$IMG" \
  --ramdisk "$INITRD" \
  --dtb "$DTB" \
  --header_version 2 \
  --pagesize 4096 \
  --base 0 \
  --kernel_offset 0x8000 \
  --ramdisk_offset 0x01000000 \
  --second_offset 0 \
  --tags_offset 0x100 \
  --dtb_offset 0x01f00000 \
  --os_version 12.0.0 --os_patch_level 2023-03 \
  --cmdline "$CMDLINE" \
  -o "$OUTIMG"

echo "== 头部回读 =="
"$PY" "$ROOT/tools/mkbootimg.py" --dump "$OUTIMG"
echo "== 产出：$OUTIMG ($(stat -c %s "$OUTIMG") bytes)"
sha256sum "$OUTIMG" | tee "$OUT/boot-fnos-test.img.sha256"
echo "== 只用于：fastboot boot $OUTIMG   （不要 flash 到 boot 分区，除非 G1 已过且已做回退备份）"
