#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Fix v61 WSA881x SD_N pinctrl: move gpio127/gpio129 from LPASS LPI to top-level TLMM.

v61 (patch_wsa_sd_n_dtb.py) appended `spkr-en-pins` with `pins = "gpio127",
"gpio129"; function = "gpio"` under /soc@0/pinctrl@33c0000/wsa-swr-active-state.
That node is `qcom,sm8250-lpass-lpi-pinctrl`, whose gpio-ranges only cover
gpio0..gpio13 and whose functions are wsa_swr_clk/wsa_swr_data/etc. (no "gpio").
F.21 dtbo.img __fixups__: `/fragment@75:target:0` -> symbol `tlmm`, i.e. the
top-level /soc@0/pinctrl@f100000 (`qcom,sm8250-pinctrl`), where
`spkr_1_sd_n_active` (gpio127) and `spkr_2_sd_n_active` (gpio129) live.

Correct fix: remove the invalid LPI child, add a proper TLMM state
`wsa-spkr-en-active-state` (gpio127+gpio129, function "gpio", drive 16,
bias-disable, output-high) and append its phandle to wsamacro's pinctrl-0
list alongside <&wsa_swr_active>.

Usage:
  python tools/patch_wsa_tlmm_dtb.py v61.dtb v62.dtb
"""
import hashlib
import struct
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent
sys.path.insert(0, str(REPO))
import fdt  # noqa: E402
from merge_display_dtb import serialize  # noqa: E402

SYMBOLS = 195
LPI_ACTIVE = "/soc@0/pinctrl@33c0000/wsa-swr-active-state"
TLMM = "/soc@0/pinctrl@f100000"
NEW_STATE = TLMM + "/wsa-spkr-en-active-state"
WSAMACRO = "/soc@0/codec@3240000"
NEW_PHANDLE = 65763


def u32(x):
    return struct.pack(">I", x)


def main():
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2])
    blob = src.read_bytes()
    root, _ = fdt.parse(blob)
    nodes = {n.path(): n for n in root.walk()}
    assert len(nodes["/__symbols__"].props) == SYMBOLS
    assert nodes["/sound"].string("compatible") == "qcom,sm8250-sndcard"

    lpi = nodes[LPI_ACTIVE]
    bad = next((c for c in lpi.children if c.name == "spkr-en-pins"), None)
    assert bad is not None, "v61 spkr-en-pins not found"
    lpi.children.remove(bad)

    assert NEW_STATE not in nodes
    tlmm = nodes[TLMM]
    assert tlmm.string("compatible") == "qcom,sm8250-pinctrl"
    state = fdt.Node("wsa-spkr-en-active-state", tlmm)
    state.props["pins"] = b"gpio127\x00gpio129\x00"
    state.props["function"] = b"gpio\x00"
    state.props["drive-strength"] = u32(16)
    state.props["bias-disable"] = b""
    state.props["output-high"] = b""
    state.props["phandle"] = u32(NEW_PHANDLE)
    tlmm.children.append(state)

    wsa = nodes[WSAMACRO]
    p0 = wsa.props["pinctrl-0"]
    assert len(p0) == 4, "unexpected pinctrl-0"
    wsa.props["pinctrl-0"] = p0 + u32(NEW_PHANDLE)

    hdr = struct.unpack_from(">10I", blob, 0)
    out = serialize(root, blob[hdr[4]:hdr[2]])
    assert len(out) >= len(blob)
    dst.write_bytes(out)

    r2, _ = fdt.parse(out)
    n2 = {n.path(): n for n in r2.walk()}
    assert len(n2["/__symbols__"].props) == SYMBOLS
    assert len(n2) == len(nodes)  # -1 LPI child +1 TLMM state
    assert n2[NEW_STATE].string("function") == "gpio"
    assert struct.unpack(">%dI" % (len(n2[WSAMACRO].props["pinctrl-0"]) // 4),
                         n2[WSAMACRO].props["pinctrl-0"]) == (106, NEW_PHANDLE)
    print("SRC", src, hashlib.sha256(blob).hexdigest(), len(blob))
    print("DST", dst, hashlib.sha256(out).hexdigest(), len(out),
          "symbols", SYMBOLS, "nodes", len(n2))


if __name__ == "__main__":
    main()
