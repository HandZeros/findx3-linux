#!/usr/bin/env bash
# 打包 B3 最小 initramfs：aarch64 静态 busybox + initramfs/init + keymon
# 用法：bash initramfs/build.sh   （在 Linux/WSL 里；Windows 侧不打包）
# 输出：out/initramfs.cpio.gz（含清单 out/initramfs.list 便于核对）
#
# busybox 来源：initramfs/vendor/busybox-arm64（Ubuntu 24.04 arm64 busybox-static 1.36.1-6ubuntu3.1
# 从 ports.ubuntu.com 提取的 ELF64 AArch64 静态二进制，含 telnetd/ip/hexdump/dd 等 applet，已提交进仓库）。
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="$ROOT/out"
BUILD="$OUT/initramfs-root"
BUSYBOX="${BUSYBOX:-$ROOT/initramfs/vendor/busybox-arm64}"

[ -f "$BUSYBOX" ] || { echo "!! 缺少 $BUSYBOX（设置 BUSYBOX= 或恢复 initramfs/vendor/busybox-arm64）" >&2; exit 1; }
# ELF 头 e_machine 偏移 18（小端 u16）：0xB7 = AArch64
MACH="$(od -An -tx1 -j18 -N2 "$BUSYBOX" | tr -d ' \n')"
if [ "$MACH" != "b700" ]; then
  echo "!! 警告：$BUSYBOX 不是 AArch64 ELF（e_machine=$MACH，应为 b700），手机上无法执行" >&2
fi

command -v cpio >/dev/null 2>&1 || { echo "!! 缺少 cpio（apt-get install -y cpio）" >&2; exit 1; }

mkdir -p "$OUT"
rm -rf "$BUILD"
mkdir -p "$BUILD"/{bin,sbin,usr/bin,usr/sbin,proc,sys,dev,newroot,tmp,etc,root,run}

cp "$BUSYBOX" "$BUILD/bin/busybox"
chmod 0755 "$BUILD/bin/busybox"

# 常用 applet 软链
for app in sh mount umount cat ls sleep dmesg mknod switch_root dd ln mkdir \
           grep awk sed ip ifconfig telnetd hexdump cut wc tail head ps free \
           uname df blkid fdisk mdev find xargs chmod touch sync reboot poweroff \
           printf date sha256sum gzip gunzip more less; do
  ln -sf busybox "$BUILD/bin/$app"
done
ln -sf busybox "$BUILD/sbin/init"

# 安装时去掉可能混入的 CR（initramfs/init 不是 .sh，外部 sed 清洗可能漏掉；CR 会让 busybox sh 报 not found）
tr -d '\r' < "$ROOT/initramfs/init"   > "$BUILD/init";  chmod 0755 "$BUILD/init"
tr -d '\r' < "$ROOT/initramfs/keymon" > "$BUILD/bin/keymon"; chmod 0755 "$BUILD/bin/keymon"

# 设备节点（devtmpfs 挂载前内核也会自己建 /dev/console；这里兜底）
mknod -m 600 "$BUILD/dev/console" c 5 1 2>/dev/null || true
mknod -m 666 "$BUILD/dev/null"    c 1 3 2>/dev/null || true

(
  cd "$BUILD"
  find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 2>/dev/null | gzip -9
) > "$OUT/initramfs.cpio.gz"

( cd "$BUILD" && find . | LC_ALL=C sort ) > "$OUT/initramfs.list"
ls -lh "$OUT/initramfs.cpio.gz"
echo "== initramfs 条目数：$(wc -l < "$OUT/initramfs.list")  内容见 out/initramfs.list"
