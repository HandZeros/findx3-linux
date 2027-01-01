#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""merge_display_dtb.py —— 离线把 B4 面板显示链路合并进 187-stub 基线 DTB。

背景：
  隔壁现役 v34 使用 v22 DTB（187 个 /oplus_overlay_stubs 符号，ABL 套 stock dtbo
  entry27 的 187/187 fixup 全通），但不含 S6E3HC3 面板节点；
  本仓库 CI #7 编出的 DTB 带完整 B4 显示链路，却只有 12/187 fixup（缺 175），
  不能直接替换。

本脚本以 187-stub DTB 为基底，只移植 B4 显示链路所需的最小改动，并做 phandle 重映射：
  * 新增 panel@0 + port/endpoint（samsung,s6e3hc3）
  * 新增 5 个 panel-*-state pinctrl 节点
  * 给 rsc ldo14/ldo2/ldo11 补 phandle，按 B4 调整 vout 1.28V / vdd 3.2V
  * dsi@ae94000 / phy@ae94400 / dispcc(clock-controller@af00000) status=okay
  * dsi@ae94000 补 vdda-supply，port@1/endpoint 补 data-lanes + remote-endpoint
  * phy@ae94400 补 vdds-supply
  * /chosen/framebuffer@9c000000 status=disabled
  * /__symbols__ 追加不冲突的真实显示符号（保留全部 187 个 stub 符号）

用法：
  python tools/merge_display_dtb.py --base v22.dtb --display ci7.dtb -o merged.dtb
"""
import argparse
import copy
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt  # noqa: E402

DSI = "/soc@0/display-subsystem@ae00000/dsi@ae94000"
DSI_EP = DSI + "/ports/port@1/endpoint"
PANEL = DSI + "/panel@0"
PANEL_EP = PANEL + "/port/endpoint"
PHY = "/soc@0/display-subsystem@ae00000/phy@ae94400"
DISPCC = "/soc@0/clock-controller@af00000"
FB = "/chosen/framebuffer@9c000000"
TLMM = "/soc@0/pinctrl@f100000"
RSC = "/soc@0/rsc@18200000"
LDO14 = RSC + "/regulators-1/ldo14"
LDO5 = RSC + "/regulators-1/ldo5"
LDO9 = RSC + "/regulators-1/ldo9"
LDO2 = RSC + "/regulators-2/ldo2"
LDO11 = RSC + "/regulators-2/ldo11"

PINCTRL_STATES = (
    TLMM + "/panel-reset-default-state",
    TLMM + "/panel-reset-suspend-state",
    TLMM + "/panel-vout-default-state",
    TLMM + "/panel-vout-suspend-state",
    TLMM + "/panel-vsync-state",
)

# 追加的真实显示符号（均不与 v22 的 187 个 stub label 冲突）
EXTRA_SYMBOLS = {
    "mdss_dsi0_out": DSI_EP,
    "mdss_dsi0_phy": PHY,
    "panel_in": PANEL_EP,
    "dispcc": DISPCC,
    "panel_reset_default": PINCTRL_STATES[0],
    "panel_reset_suspend": PINCTRL_STATES[1],
    "panel_vout_default": PINCTRL_STATES[2],
    "panel_vout_suspend": PINCTRL_STATES[3],
    "panel_vsync": PINCTRL_STATES[4],
}


def load(path):
    blob = Path(path).read_bytes()
    root, total = fdt.parse(blob)
    hdr = struct.unpack_from(">10I", blob, 0)
    rsvmap = blob[hdr[4]:hdr[2]]
    nodes = {n.path(): n for n in root.walk()}
    return blob, root, nodes, rsvmap


def u32(x):
    return struct.pack(">I", x)


def ph(n):
    return int.from_bytes(n.props["phandle"], "big")


def clone_subtree(b4_root, b4_nodes, path, parent, ph_remap, prop_remap):
    """复制 B4 子树，按 4 字节单元重映射 phandle 引用。"""
    src = b4_nodes[path]
    dst = fdt.Node(src.name, parent)
    for k, v in src.props.items():
        if k in prop_remap:
            cells = list(struct.unpack(">%dI" % (len(v) // 4), v))
            cells = [prop_remap[k].get(c, c) for c in cells]
            dst.props[k] = struct.pack(">%dI" % len(cells), *cells)
        elif k == "phandle":
            old = int.from_bytes(v, "big")
            dst.props[k] = u32(ph_remap[old])
        else:
            dst.props[k] = v
    for c in src.children:
        clone_subtree(b4_root, b4_nodes, c.path(), dst, ph_remap, prop_remap)
    parent.children.append(dst)
    return dst


def serialize(root, rsvmap):
    """纯 stdlib FDT v17 序列化器。"""
    strings = {}
    strbuf = bytearray()

    def nameoff(name):
        if name not in strings:
            strings[name] = len(strbuf)
            strbuf.extend(name.encode("utf-8") + b"\0")
        return strings[name]

    structbuf = bytearray()

    def emit(node):
        structbuf.extend(u32(fdt.FDT_BEGIN_NODE))
        nm = node.name.encode("utf-8") + b"\0"
        structbuf.extend(nm + b"\0" * ((-len(nm)) % 4))
        for k, v in node.props.items():
            structbuf.extend(u32(fdt.FDT_PROP))
            structbuf.extend(u32(len(v)))
            structbuf.extend(u32(nameoff(k)))
            structbuf.extend(v + b"\0" * ((-len(v)) % 4))
        for c in node.children:
            emit(c)
        structbuf.extend(u32(fdt.FDT_END_NODE))

    emit(root)
    structbuf.extend(u32(fdt.FDT_END))

    off_rsv = 40
    off_struct = off_rsv + len(rsvmap)
    off_struct = (off_struct + 3) & ~3
    rsvmap = rsvmap + b"\0" * (off_struct - (off_rsv + len(rsvmap)))
    off_strings = off_struct + len(structbuf)
    totalsize = (off_strings + len(strbuf) + 7) & ~7
    hdr = struct.pack(">10I", fdt.FDT_MAGIC, totalsize, off_struct, off_strings,
                      off_rsv, 17, 16, 0, len(strbuf), len(structbuf))
    out = bytearray(hdr)
    out.extend(rsvmap)
    out.extend(structbuf)
    out.extend(strbuf)
    out.extend(b"\0" * (totalsize - len(out)))
    return bytes(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="187-stub 基线 DTB（v22）")
    ap.add_argument("--display", required=True, help="带 B4 面板链路的 DTB（CI #7）")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()

    _, base_root, A, rsvmap = load(args.base)
    _, disp_root, B, _ = load(args.display)

    for p in (DSI, DSI_EP, PHY, DISPCC, FB, LDO14, LDO5, LDO9, LDO2, LDO11):
        if p not in A:
            raise SystemExit("基线缺节点: " + p)
    for p in (PANEL, PANEL_EP, *PINCTRL_STATES):
        if p not in B:
            raise SystemExit("显示 DTB 缺节点: " + p)

    # B4 新增/依赖的 10 个 phandle（0xd2..0xdb）→ 基线重新分配
    next_ph = max(ph(n) for n in A.values() if "phandle" in n.props) + 1

    def alloc():
        nonlocal next_ph
        v = next_ph
        next_ph += 1
        return v

    b4_ph = {p: ph(B[p]) for p in (DSI_EP, LDO14, LDO2, LDO11)}
    for p in PINCTRL_STATES:
        b4_ph[p] = ph(B[p])
    b4_ph[PANEL_EP] = ph(B[PANEL_EP])

    ph_remap = {}
    base_new_ph = {}
    for p in (LDO14, LDO2, LDO11, DSI_EP, PANEL_EP, *PINCTRL_STATES):
        new = alloc()
        ph_remap[b4_ph[p]] = new
        base_new_ph[p] = new
    # ldo5 / ldo9 两边 phandle 相同，显示链路直接引用即可
    ph_remap[ph(B[LDO5])] = ph(A[LDO5])
    ph_remap[ph(B[LDO9])] = ph(A[LDO9])

    prop_remap = {
        "vddio-supply": {b4_ph[LDO14]: base_new_ph[LDO14]},
        "vout-supply": {b4_ph[LDO2]: base_new_ph[LDO2]},
        "vdd-supply": {b4_ph[LDO11]: base_new_ph[LDO11]},
        "pinctrl-0": {b4_ph[p]: base_new_ph[p] for p in PINCTRL_STATES},
        "pinctrl-1": {b4_ph[p]: base_new_ph[p] for p in PINCTRL_STATES},
        "remote-endpoint": {
            b4_ph[DSI_EP]: base_new_ph[DSI_EP],
            b4_ph[PANEL_EP]: base_new_ph[PANEL_EP],
        },
    }

    # 1) 补 rsc regulator phandle + 电压（vout 1.28V / vdd 3.2V）
    for p in (LDO14, LDO2, LDO11):
        n = A[p]
        if "phandle" in n.props and int.from_bytes(n.props["phandle"], "big") != base_new_ph[p]:
            raise SystemExit("phandle 冲突: " + p)
        n.props["phandle"] = u32(base_new_ph[p])
        for k in ("regulator-min-microvolt", "regulator-max-microvolt"):
            if k in B[p].props:
                n.props[k] = B[p].props[k]

    # 2) 新增 5 个 pinctrl state 节点
    tlmm = A[TLMM]
    for p in PINCTRL_STATES:
        clone_subtree(disp_root, B, p, tlmm, ph_remap, prop_remap)

    # 3) 新增 panel@0 子树
    dsi = A[DSI]
    clone_subtree(disp_root, B, PANEL, dsi, ph_remap, prop_remap)

    # 4) dsi@ae94000 / port@1 endpoint
    dsi.props["status"] = b"okay\0"
    dsi.props["vdda-supply"] = u32(ph(A[LDO9]))
    ep = A[DSI_EP]
    ep.props["phandle"] = u32(base_new_ph[DSI_EP])
    ep.props["data-lanes"] = B[DSI_EP].props["data-lanes"]
    ep.props["remote-endpoint"] = u32(base_new_ph[PANEL_EP])

    # 5) phy@ae94400
    phy = A[PHY]
    phy.props["status"] = b"okay\0"
    phy.props["vdds-supply"] = u32(ph(A[LDO5]))

    # 6) dispcc + simple-framebuffer
    A[DISPCC].props["status"] = b"okay\0"
    A[FB].props["status"] = b"disabled\0"

    # 重建路径索引（新节点已加入树）
    A = {n.path(): n for n in base_root.walk()}

    # v37 上板验证：原厂复位序列 <1 10>,<0 5>,<1 10> 为物理电平，
    # 驱动按 gpiod 逻辑值翻转，故 reset-gpios 必须标 GPIO_ACTIVE_HIGH(0)，
    # 否则 gpio75 停在 out low 一直按住复位（面板黑屏、DCS/PPS 全部落空）。
    rg = A[PANEL].cells("reset-gpios")
    if not rg or len(rg) < 3:
        raise SystemExit("panel@0 reset-gpios 缺失")
    if rg[2] != 0:
        A[PANEL].props["reset-gpios"] = struct.pack(">3I", rg[0], rg[1], 0)

    # 7) /__symbols__ 追加不冲突的真实显示符号
    syms = A["/__symbols__"].props
    added = []
    for label, path in EXTRA_SYMBOLS.items():
        if label in syms:
            continue  # 绝不覆盖 ABL 187 个 stub 符号
        if path not in A:
            raise SystemExit("符号目标不存在: " + path)
        syms[label] = (path + "\0").encode("utf-8")
        added.append(label)

    out = serialize(base_root, rsvmap)
    # 往返校验
    check_root, _ = fdt.parse(out)
    check = {n.path(): n for n in check_root.walk()}
    assert len(check) == len(A), (len(check), len(A))
    assert check[PANEL].string("compatible") == "samsung,s6e3hc3"
    assert check[PANEL].cells("reset-gpios")[2] == 0  # GPIO_ACTIVE_HIGH
    assert check[PANEL].cells("vddio-supply") == [base_new_ph[LDO14]]
    assert check[PANEL].cells("vout-supply") == [base_new_ph[LDO2]]
    assert check[PANEL].cells("vdd-supply") == [base_new_ph[LDO11]]
    assert check[LDO2].cells("regulator-min-microvolt") == [0x138800]
    assert check[LDO11].cells("regulator-min-microvolt") == [0x30D400]
    assert check[DSI].string("status") == "okay"
    assert check[PHY].string("status") == "okay"
    assert check[DISPCC].string("status") == "okay"
    assert check[FB].string("status") == "disabled"
    assert len(check["/__symbols__"].props) == 187 + len(added)
    assert len(check["/oplus_overlay_stubs"].children) == len(A["/oplus_overlay_stubs"].children)

    Path(args.output).write_bytes(out)
    print(json.dumps({
        "output": str(args.output),
        "size": len(out),
        "nodes_before": len(A),
        "nodes_after": len(check),
        "symbols": len(check["/__symbols__"].props),
        "added_symbols": added,
        "new_phandles": {k.split("/")[-1]: v for k, v in base_new_ph.items()},
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
