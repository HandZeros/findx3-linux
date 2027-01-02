#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Enable the PM8150B SMB5 charger in the Find X3 DTB (offline, no flashing).

Root cause of the 2027-01-02 18:46 reboot loop:
  - v70.dtb keeps `/soc@0/spmi@c440000/pmic@2/charger@1000`
    (`qcom,pm8150b-charger`) and `fuel-gauge@4000` at `status = "disabled"`.
  - kernel-configs/findx3_defconfig lacked `CONFIG_CHARGER_QCOM_SMB5`,
    so the kernel had no charger driver at all: while booted, the battery was
    never recharged and the phone died once the pack hit cut-off.

This script:
  1. Ensures `/battery` (`simple-battery`) has a phandle (+ optional
     constant-charge-current-max-microamp / charge-term-current-microamp and
     device-chemistry, only if missing).
  2. Sets `charger@1000` `status = "okay"` and links it to `/battery` via
     `monitored-battery = <&battery>` (required by power_supply_get_battery_info()).
  3. Leaves `fuel-gauge@4000` disabled (the SMB5 charger alone handles CC/CV
     charging; FG can be enabled separately later).

Use together with `CONFIG_CHARGER_QCOM_SMB5=y` in kernel-configs/findx3_defconfig.

Usage:
  python tools/patch_charger_dtb.py v70.dtb v71-charger.dtb
"""
import hashlib
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
import fdt  # noqa: E402
from merge_display_dtb import serialize  # noqa: E402

BATTERY = "/battery"
CHARGER = "/soc@0/spmi@c440000/pmic@2/charger@1000"
FG = "/soc@0/spmi@c440000/pmic@2/fuel-gauge@4000"


def u32(x):
    return struct.pack(">I", x)


def main():
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    blob = src.read_bytes()
    root, _ = fdt.parse(blob)
    nodes = {n.path(): n for n in root.walk()}

    bat = nodes[BATTERY]
    assert bat.string("compatible") == "simple-battery"
    chg = nodes[CHARGER]
    assert "qcom,pm8150b-charger" in (chg.strings("compatible") or [])
    assert chg.string("status") == "disabled"
    assert nodes[FG].string("status") == "disabled"

    # 1) phandle for /battery
    if "phandle" in bat.props:
        ph = struct.unpack(">I", bat.props["phandle"])[0]
    else:
        maxph = max(struct.unpack(">I", n.props["phandle"])[0]
                    for n in root.walk() if "phandle" in n.props)
        ph = maxph + 1
        bat.props["phandle"] = u32(ph)

    # battery info consumed by smb5 probe / power_supply_get_battery_info()
    if "constant-charge-current-max-microamp" not in bat.props:
        bat.props["constant-charge-current-max-microamp"] = u32(1500000)
    if "charge-term-current-microamp" not in bat.props:
        bat.props["charge-term-current-microamp"] = u32(200000)
    if "device-chemistry" not in bat.props:
        bat.props["device-chemistry"] = b"lithium-ion\x00"

    # 2) enable charger and bind battery
    chg.props["status"] = b"okay\x00"
    chg.props["monitored-battery"] = u32(ph)

    hdr = struct.unpack_from(">10I", blob, 0)
    out = serialize(root, blob[hdr[4]:hdr[2]])
    assert len(out) >= len(blob)
    dst.write_bytes(out)

    r2, _ = fdt.parse(out)
    n2 = {n.path(): n for n in r2.walk()}
    assert n2[CHARGER].string("status") == "okay"
    assert struct.unpack(">I", n2[CHARGER].props["monitored-battery"])[0] == ph
    assert struct.unpack(">I", n2[BATTERY].props["phandle"])[0] == ph
    assert n2[FG].string("status") == "disabled"
    sym_old = len(nodes["/__symbols__"].props)
    sym_new = len(n2["/__symbols__"].props)
    assert sym_old == sym_new
    print("SRC", src, hashlib.sha256(blob).hexdigest(), len(blob))
    print("DST", dst, hashlib.sha256(out).hexdigest(), len(out),
          "battery_phandle", ph, "symbols", sym_new, "nodes", len(n2))


if __name__ == "__main__":
    main()
