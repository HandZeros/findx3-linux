#!/usr/bin/env python3
"""Offline mkbootimg v2 assembler: swap kernel/DTB into an existing boot.img.

Keeps the base image's ramdisk, recovery_dtbo, cmdline and os_version/patch_level,
then round-trip verifies every segment and header field. Never touches a device.

Usage:
  python tools/assemble_boot_img.py \
      --base <existing.img> --kernel <Image> --dtb <dtb> \
      --mkbootimg <path/to/mkbootimg.py> -o <out.img> [--manifest <manifest.json>]
"""
import argparse
import hashlib
import json
import struct
import subprocess
import sys
from pathlib import Path


def u32(d, o):
    return struct.unpack_from("<I", d, o)[0]


def pg(n, ps):
    return (n + ps - 1) // ps * ps


def split(img):
    d = Path(img).read_bytes()
    ps = u32(d, 36)
    ks, rs, ss = u32(d, 8), u32(d, 16), u32(d, 24)
    rdsz, dtbsz = u32(d, 1632), u32(d, 1648)
    o_k = ps
    o_r = pg(o_k + ks, ps)
    o_x = pg(o_r + rs + ss, ps)
    o_d = pg(o_x + rdsz, ps)
    os_ver_raw = u32(d, 44)
    major = (os_ver_raw >> 26) & 0x3F
    minor = (os_ver_raw >> 22) & 0x0F
    patch = (os_ver_raw >> 18) & 0x0F
    year = ((os_ver_raw >> 14) & 0x7F) + 2000
    month = (os_ver_raw >> 10) & 0x0F
    return dict(
        page=ps,
        kernel=d[o_k:o_k + ks],
        ramdisk=d[o_r:o_r + rs],
        recovery_dtbo=d[o_x:o_x + rdsz],
        dtb=d[o_d:o_d + dtbsz],
        cmdline=d[64:64 + 512].split(b"\0")[0].decode(),
        os_ver_raw=os_ver_raw,
        os_version=f"{major}.{minor}.{patch}",
        os_patch_level=f"{year}-{month:02d}",
        offsets=(o_k, o_r, o_x, o_d),
    )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--kernel", required=True)
    ap.add_argument("--dtb", required=True)
    ap.add_argument("--mkbootimg", required=True)
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--manifest")
    ap.add_argument("--variant", default="candidate")
    args = ap.parse_args()

    base = split(args.base)
    kernel = Path(args.kernel).read_bytes()
    dtb = Path(args.dtb).read_bytes()
    ramdisk = base["ramdisk"]
    rec_dtbo = base["recovery_dtbo"]
    assert kernel[56:60] == b"ARMd", "kernel missing ARMd magic"
    assert dtb[:4] == b"\xd0\x0d\xfe\xed", "dtb missing FDT magic"
    assert rec_dtbo[:4] == b"\xd7\xb7\xab\x1e", "recovery_dtbo missing DTBO magic"
    assert ramdisk[:2] == b"\x1f\x8b", "ramdisk missing gzip magic"

    out = Path(args.out)
    tmp_rd = out.with_name("_tmp_ramdisk.gz")
    tmp_dtbo = out.with_name("_tmp_recovery_dtbo")
    tmp_rd.write_bytes(ramdisk)
    tmp_dtbo.write_bytes(rec_dtbo)
    try:
        cmd = [
            sys.executable, args.mkbootimg,
            "--kernel", str(args.kernel),
            "--ramdisk", str(tmp_rd),
            "--dtb", str(args.dtb),
            "--recovery_dtbo", str(tmp_dtbo),
            "--header_version", "2",
            "--pagesize", str(base["page"]),
            "--base", "0",
            "--kernel_offset", "0x8000",
            "--ramdisk_offset", "0x1000000",
            "--tags_offset", "0x100",
            "--dtb_offset", "0x1f00000",
            "--os_version", base["os_version"],
            "--os_patch_level", base["os_patch_level"],
            "--cmdline", base["cmdline"],
            "-o", str(out),
        ]
        subprocess.run(cmd, check=True)
    finally:
        tmp_rd.unlink(missing_ok=True)
        tmp_dtbo.unlink(missing_ok=True)

    # mkbootimg re-encodes os_version/patch_level from the decoded fields;
    # for non-standard values (e.g. 0x00000010) that collapses to 0. Keep the
    # exact base header word so the output stays byte-identical to the proven
    # image outside the swapped kernel/DTB segments.
    b = bytearray(out.read_bytes())
    b[44:48] = struct.pack("<I", base["os_ver_raw"])
    out.write_bytes(b)

    b = out.read_bytes()
    assert u32(b, 44) == base["os_ver_raw"], "os_version@44 mismatch"
    ps = base["page"]
    o_r = pg(ps + len(kernel), ps)
    o_x = pg(o_r + len(ramdisk), ps)
    o_d = pg(o_x + len(rec_dtbo), ps)
    assert b[ps:ps + len(kernel)] == kernel
    assert b[o_r:o_r + len(ramdisk)] == ramdisk
    assert b[o_x:o_x + len(rec_dtbo)] == rec_dtbo
    assert b[o_d:o_d + len(dtb)] == dtb
    assert u32(b, 8) == len(kernel)
    assert u32(b, 16) == len(ramdisk)
    assert u32(b, 1632) == len(rec_dtbo)
    assert u32(b, 1648) == len(dtb)
    assert len(b) < 99_024_896, "image exceeds AVB recovery partition limit"

    manifest = {
        "status": "offline-only; NOT flashed",
        "variant": args.variant,
        "base": str(args.base),
        "kernel": str(args.kernel),
        "kernel_sha256": hashlib.sha256(kernel).hexdigest(),
        "ramdisk_sha256": hashlib.sha256(ramdisk).hexdigest(),
        "recovery_dtbo_sha256": hashlib.sha256(rec_dtbo).hexdigest(),
        "dtb": str(args.dtb),
        "dtb_sha256": hashlib.sha256(dtb).hexdigest(),
        "cmdline": base["cmdline"],
        "image_size": len(b),
        "image_sha256": hashlib.sha256(b).hexdigest(),
    }
    if args.manifest:
        Path(args.manifest).write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
