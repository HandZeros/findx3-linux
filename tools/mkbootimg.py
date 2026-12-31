#!/usr/bin/env python3
"""纯 stdlib 的 Android boot image 打包器（header v0/v1/v2），替代 mkbootimg。

为什么自己写：WSL 基础 rootfs 里没有 mkbootimg，apt 源里包名也随发行版变化；
Find X3 原厂 boot 是 **header v2 + 单页头 + dtb 段紧跟 ramdisk**（已实测，见下方字段），
这个脚本能把每个字段钉死并可在 Windows 侧直接自检。

原厂 boot.img 实测（2026-12-27 读取 C:/FindX3_Backup/partitions/boot.img）：
  magic ANDROID!  kernel_size 46927888  kernel_addr 0x8000
  ramdisk_size 1012103  ramdisk_addr 0x1000000  second_addr 0x0  tags_addr 0x100
  page_size 4096  header_version 2  os_version 0x18000173 (=13.0.0)
  header_size 1660  recovery_dtbo_size 0  dtb_size 14168714  dtb_addr 0x1f00000

用法（与 mkbootimg 常用参数同名）：
  python3 tools/mkbootimg.py --kernel Image --ramdisk initramfs.cpio.gz --dtb x.dtb \
      --header_version 2 --pagesize 4096 --base 0 --kernel_offset 0x8000 \
      --ramdisk_offset 0x1000000 --tags_offset 0x100 --dtb_offset 0x1f00000 \
      --os_version 13.0.0 --os_patch_level 2023-03 --cmdline "console=ttyMSM0,115200n8" \
      -o out/boot-fnos-test.img
  python3 tools/mkbootimg.py --dump out/boot-fnos-test.img   # 打印头部字段
"""
import argparse
import hashlib
import struct
import sys

BOOT_MAGIC = b"ANDROID!"
BOOT_ARGS_SIZE = 512
BOOT_EXTRA_ARGS_SIZE = 1024
BOOT_NAME_SIZE = 16
HDR_V0_SIZE = 1632   # magic .. extra_cmdline
HDR_V1_SIZE = 1648   # + recovery_dtbo_size/offset + header_size
HDR_V2_SIZE = 1660   # + dtb_size + dtb_addr（packed，无对齐）


def round_up(n, page):
    return (n + page - 1) // page * page


def parse_os_version(s):
    """'13.0.0' -> ((13<<14)|(0<<7)|0)"""
    parts = [int(x) for x in s.split(".")]
    while len(parts) < 3:
        parts.append(0)
    a, b, c = parts[:3]
    return (a << 14) | (b << 7) | c


def parse_os_patch_level(s):
    """'2023-03' -> ((2023-2000)<<4)|3"""
    y, m = [int(x) for x in s.split("-")]
    return ((y - 2000) << 4) | m


def pack(args):
    kern = open(args.kernel, "rb").read()
    ramd = open(args.ramdisk, "rb").read()
    second = open(args.second, "rb").read() if args.second else b""
    rdtbo = open(args.recovery_dtbo, "rb").read() if args.recovery_dtbo else b""
    dtb = open(args.dtb, "rb").read() if args.dtb else b""

    page = args.pagesize
    hv = args.header_version
    base = args.base

    if hv < 2 and dtb:
        raise SystemExit("header_version < 2 不支持 dtb 段")
    if hv < 1 and rdtbo:
        raise SystemExit("header_version < 1 不支持 recovery_dtbo")

    kernel_addr = (base + args.kernel_offset) & 0xFFFFFFFF
    ramdisk_addr = (base + args.ramdisk_offset) & 0xFFFFFFFF
    second_addr = (base + args.second_offset) & 0xFFFFFFFF
    tags_addr = (base + args.tags_offset) & 0xFFFFFFFF
    dtb_addr = (base + args.dtb_offset) & 0xFFFFFFFF

    cmdline = args.cmdline.encode("utf-8")
    if len(cmdline) > BOOT_ARGS_SIZE - 1:
        raise SystemExit("cmdline 超过 %d 字节" % (BOOT_ARGS_SIZE - 1))
    name = args.board.encode("utf-8")[:BOOT_NAME_SIZE]

    # id：与 AOSP mkbootimg 一致，sha1(kernel+ramdisk+second[+recovery_dtbo][+dtb])，后 12 字节补 0
    h = hashlib.sha1()
    for blob in (kern, ramd, second, rdtbo if hv >= 1 else b"", dtb if hv >= 2 else b""):
        h.update(blob)
    img_id = (h.digest() + b"\x00" * 12)[:32]

    # AOSP 布局：os_version 字段 = (A<<14|B<<7|C) << 11 | ((年-2000)<<4|月)
    # （原厂 boot 头为 0x18000173，即 Android 12.0.0 + 2023-03；OS 自称 ColorOS 13 但头里写 12）
    os_version = 0
    if args.os_version:
        os_version |= parse_os_version(args.os_version) << 11
    if args.os_patch_level:
        os_version |= parse_os_patch_level(args.os_patch_level)

    hdr_size = {0: HDR_V0_SIZE, 1: HDR_V1_SIZE, 2: HDR_V2_SIZE}[hv]

    out = bytearray()
    out += struct.pack(
        "<8s10I16s512s32s1024s",
        BOOT_MAGIC,
        len(kern), kernel_addr,
        len(ramd), ramdisk_addr,
        len(second), second_addr,
        tags_addr, page,
        hv, os_version,
        name, cmdline, img_id, b"",
    )
    if hv >= 1:
        rdtbo_off = (round_up(hdr_size, page)
                     + round_up(len(kern), page)
                     + round_up(len(ramd), page)
                     + round_up(len(second), page)) if len(rdtbo) else 0
        out += struct.pack("<IQ", len(rdtbo), rdtbo_off)
        out += struct.pack("<I", hdr_size)
    if hv >= 2:
        out += struct.pack("<IQ", len(dtb), dtb_addr if len(dtb) else 0)
    assert len(out) == hdr_size, (len(out), hdr_size)

    # 头部占整页（不足 page 时补 0），其余各段按 page 对齐
    out += b"\x00" * (round_up(hdr_size, page) - len(out))
    for blob in (kern, ramd, second, rdtbo if hv >= 1 else b"", dtb if hv >= 2 else b""):
        if not blob:
            continue
        out += blob
        out += b"\x00" * (round_up(len(blob), page) - len(blob))

    with open(args.output, "wb") as f:
        f.write(out)
    print("[mkbootimg.py] %s  %d bytes  sha256=%s" % (args.output, len(out), hashlib.sha256(out).hexdigest()[:16]))
    print("[mkbootimg.py] hdr=v%d page=%d kernel=%d@0x%x ramdisk=%d@0x%x dtb=%d@0x%x cmdline=%r"
          % (hv, page, len(kern), kernel_addr, len(ramd), ramdisk_addr, len(dtb), dtb_addr, args.cmdline[:60]))


def dump(path):
    with open(path, "rb") as f:
        d = f.read(4096)
    f0 = struct.unpack_from("<8s10I16s512s32s1024s", d, 0)
    magic = f0[0]
    (ks, ka, rs, ra, ss, sa, ta, page, hv, osv) = f0[1:11]
    print("magic=%r kernel=%d@0x%x ramdisk=%d@0x%x second=%d@0x%x tags=0x%x page=%d hdr_ver=%d os_ver=0x%x"
          % (magic, ks, ka, rs, ra, ss, sa, ta, page, hv, osv))
    print("name=%r cmdline=%r" % (f0[11].rstrip(b"\x00"), f0[12].rstrip(b"\x00")))
    print("id=%s" % f0[13].hex())
    if hv >= 1:
        ro, roff = struct.unpack_from("<IQ", d, 1632)
        hs, = struct.unpack_from("<I", d, 1644)
        print("recovery_dtbo=%d@0x%x header_size=%d" % (ro, roff, hs))
    if hv >= 2:
        ds, da = struct.unpack_from("<IQ", d, 1648)
        print("dtb=%d@0x%x" % (ds, da))
    import os
    print("file_size=%d" % os.path.getsize(path))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", help="打印已有 boot 镜像头部字段")
    ap.add_argument("--kernel")
    ap.add_argument("--ramdisk")
    ap.add_argument("--second")
    ap.add_argument("--recovery_dtbo")
    ap.add_argument("--dtb")
    ap.add_argument("--cmdline", default="")
    ap.add_argument("--board", default="")
    ap.add_argument("--base", type=lambda x: int(x, 0), default=0)
    ap.add_argument("--kernel_offset", type=lambda x: int(x, 0), default=0x8000)
    ap.add_argument("--ramdisk_offset", type=lambda x: int(x, 0), default=0x1000000)
    ap.add_argument("--second_offset", type=lambda x: int(x, 0), default=0xF00000)
    ap.add_argument("--tags_offset", type=lambda x: int(x, 0), default=0x100)
    ap.add_argument("--dtb_offset", type=lambda x: int(x, 0), default=0x1F00000)
    ap.add_argument("--pagesize", type=lambda x: int(x, 0), default=4096)
    ap.add_argument("--header_version", type=int, default=2)
    ap.add_argument("--os_version", default="")
    ap.add_argument("--os_patch_level", default="")
    ap.add_argument("-o", "--output", default="boot.img")
    args = ap.parse_args()
    if args.dump:
        dump(args.dump)
        return
    if not args.kernel or not args.ramdisk:
        ap.error("需要 --kernel 与 --ramdisk（或 --dump）")
    pack(args)


if __name__ == "__main__":
    main()
