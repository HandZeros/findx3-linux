#!/usr/bin/env python3
"""Enable DWC3 OTG role switch on an already-verified Find X3 DTB (v46 -> v49).

KC 7.3.9 drivers/usb/dwc3/core.c forces dr_mode=OTG back to gadget unless
'usb-role-switch' is present. With the three properties below, the default
role stays peripheral (gadget/RNDIS SSH preserved), and writing 'host' to
/sys/class/usb_role/a600000.usb-role-switch/role registers xHCI.

F.21 stock boot.img DTB reference: /soc/ssusb@a600000/dwc3@a600000 had
dr_mode = "drd" and maximum-speed = "super-speed-plus"; we keep high-speed
and the HS PHY only (same as K40-fnOS V3.2.0) to avoid unconfigured SS PHY.
"""
import argparse
import hashlib
import struct
import sys

sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
import fdt
from merge_display_dtb import serialize

DWC = "/soc@0/usb@a6f8800/usb@a600000"
SYMBOLS = 195


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", help="input DTB (verified v46.dtb)")
    ap.add_argument("dst", help="output DTB")
    args = ap.parse_args()

    blob = open(args.src, "rb").read()
    hdr = struct.unpack_from(">10I", blob, 0)
    rsvmap = blob[hdr[4]:hdr[2]]
    root, _ = fdt.parse(blob)
    nodes = {n.path(): n for n in root.walk()}
    dwc = nodes[DWC]
    assert len(nodes["/__symbols__"].props) == SYMBOLS
    assert dwc.string("dr_mode") == "peripheral"
    assert "usb-role-switch" not in dwc.props
    assert "role-switch-default-mode" not in dwc.props

    dwc.props["dr_mode"] = b"otg\x00"
    dwc.props["role-switch-default-mode"] = b"peripheral\x00"
    dwc.props["usb-role-switch"] = b""

    out = serialize(root, rsvmap)
    r2, _ = fdt.parse(out)
    n2 = {n.path(): n for n in r2.walk()}
    assert len(n2) == len(nodes)
    assert len(n2["/__symbols__"].props) == SYMBOLS
    assert n2[DWC].string("dr_mode") == "otg"
    assert n2[DWC].string("role-switch-default-mode") == "peripheral"
    assert "usb-role-switch" in n2[DWC].props
    for p, n in nodes.items():
        for k, v in n.props.items():
            if p == DWC and k in ("dr_mode", "usb-role-switch", "role-switch-default-mode"):
                continue
            assert n2[p].props.get(k) == v, (p, k)

    open(args.dst, "wb").write(out)
    print(f"{args.dst}: {len(out)} bytes sha256={hashlib.sha256(out).hexdigest()} "
          f"symbols={SYMBOLS}")


if __name__ == "__main__":
    main()
