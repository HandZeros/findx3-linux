#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""merge_touch_dtb.py —— 离线把主线 DTS 的触控链路合并进 v22/v37 187-stub DTB。

背景：
  隔壁现役 v37 的 DTB 是 v22（187 stub 符号，187/187 fixup）+ B4 显示链路 + v37
  面板复位极性修复，但 i2c13 处于 disabled 且没有触控节点。CI 新编出的主线 7.3.9
  DTB 含 B5 触控链路（i2c13 下 touchscreen@48 / touchscreen@4b 与 pinctrl 状态）；
  实测两侧 i2c13 路径同为 /soc@0/geniqup@ac0000/i2c@a94000。

本脚本以 v37 DTB 为基底，从 CI 新编出的主线 DTB 读取触控真值属性，合并进 v37 DTB，
并做 phandle 重映射，保留全部 187+8 个符号与既有 UBWC / 面板复位修复。

用法：
  python tools/merge_touch_dtb.py --base v37.dtb --mainline ci10.dtb -o v38.dtb
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt  # noqa: E402
from merge_display_dtb import serialize  # noqa: E402

I2C_ML = "/soc@0/geniqup@ac0000/i2c@a94000"
I2C_BASE = I2C_ML
TOUCH48 = I2C_ML + "/touchscreen@48"
TOUCH4B = I2C_ML + "/touchscreen@4b"
TLMM = "/soc@0/pinctrl@f100000"
LDO13 = "/soc@0/rsc@18200000/regulators-1/ldo13"       # vreg_l13a_ts_3p0 (3.0V)
LDO1 = "/soc@0/rsc@18200000/regulators-2/ldo1"         # vreg_l1c_1p8 (1.8V)
PIN_STATES = (
    TLMM + "/ts-int-active-state",
    TLMM + "/ts-reset-active-state",
    TLMM + "/ts-rst-suspend",
)


def u32(x):
    return struct.pack(">I", x)


def ph(n):
    return int.from_bytes(n.props["phandle"], "big")


def load(path):
    blob = Path(path).read_bytes()
    root, _ = fdt.parse(blob)
    hdr = struct.unpack_from(">10I", blob, 0)
    return root, {n.path(): n for n in root.walk()}, blob[hdr[4]:hdr[2]]


def clone(src, parent, ph_map, prop_map):
    """复制 DTB 子树，按 4 字节单元重映射 phandle 引用。"""
    dst = fdt.Node(src.name, parent)
    for k, v in src.props.items():
        if k in prop_map:
            cells = list(struct.unpack(">%dI" % (len(v) // 4), v))
            dst.props[k] = struct.pack(">%dI" % len(cells), *[prop_map[k].get(c, c) for c in cells])
        elif k == "phandle":
            old = int.from_bytes(v, "big")
            dst.props[k] = u32(ph_map.get(old, old))
        else:
            dst.props[k] = v
    for c in src.children:
        clone(c, dst, ph_map, prop_map)
    parent.children.append(dst)
    return dst


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="v22/v37 187-stub DTB")
    ap.add_argument("--mainline", required=True, help="CI 新编出的主线 DTB")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()

    base_root, A, rsvmap = load(args.base)
    ml_root, M, _ = load(args.mainline)

    for p in (I2C_BASE, LDO13, LDO1, TLMM + "/ts-int-active-state"):
        if p not in A:
            raise SystemExit("基底缺节点: " + p)
    for p in (I2C_ML, TOUCH48, TOUCH4B, *PIN_STATES):
        if p not in M:
            raise SystemExit("主线 DTB 缺节点: " + p)

    next_ph = max(ph(n) for n in A.values() if "phandle" in n.props) + 1

    def alloc():
        nonlocal next_ph
        v = next_ph
        next_ph += 1
        return v

    # 构造 phandle 映射：主线节点 phandle → 基底新分配/已有 phandle
    mappings = {
        LDO13: M[LDO13].props.get("phandle"),
        LDO1: M[LDO1].props.get("phandle"),
    }
    ph_map = {}
    for p in (LDO13, LDO1, *PIN_STATES):
        if p in mappings and mappings[p] is None:
            raise SystemExit("主线节点缺 phandle: " + p)
        new = alloc()
        ph_map[ph(M[p])] = new
        mappings[p] = new
    # tlmm phandle 两边一致（0x4e），确认后直接复用
    if ph(A[TLMM]) != ph(M[TLMM]):
        ph_map[ph(M[TLMM])] = ph(A[TLMM])

    prop_map = {
        "vdd-supply": {ph(M[LDO13]): mappings[LDO13]},
        "avdd-supply": {ph(M[LDO1]): mappings[LDO1]},
        "vcc-supply": {ph(M[LDO1]): mappings[LDO1]},
        "pinctrl-0": {ph(M[p]): mappings[p] for p in PIN_STATES},
        "pinctrl-1": {ph(M[p]): mappings[p] for p in PIN_STATES},
        "interrupts-extended": {ph(M[TLMM]): ph(A[TLMM])},
        "interrupt-parent": {ph(M[TLMM]): ph(A[TLMM])},
    }

    # 1) 补 regulator phandle（不改变既有电压）
    for p in (LDO13, LDO1):
        n = A[p]
        if "phandle" in n.props and int.from_bytes(n.props["phandle"], "big") != mappings[p]:
            raise SystemExit("phandle 冲突: " + p)
        n.props["phandle"] = u32(mappings[p])

    # 2) 更新/新增 pinctrl state（仅属性，复用基底节点或新建）
    tlmm = A[TLMM]
    for p in PIN_STATES:
        name = p.split("/")[-1]
        dst = A.get(p)
        if dst is None:
            dst = fdt.Node(name, tlmm)
            tlmm.children.append(dst)
        for k, v in M[p].props.items():
            if k == "phandle":
                dst.props[k] = u32(mappings[p])
            else:
                dst.props[k] = v
        A[p] = dst

    # 3) 启用 i2c13 并挂两个触控节点
    i2c = A[I2C_BASE]
    i2c.props["status"] = b"okay\0"
    i2c.props["clock-frequency"] = M[I2C_ML].props["clock-frequency"]
    for p in (TOUCH48, TOUCH4B):
        clone(M[p], i2c, ph_map, prop_map)

    A = {n.path(): n for n in base_root.walk()}
    out = serialize(base_root, rsvmap)
    check_root, _ = fdt.parse(out)
    check = {n.path(): n for n in check_root.walk()}

    # 往返与引用闭合校验
    assert len(check) == len(A), (len(check), len(A))
    assert len(check["/__symbols__"].props) == 187 + 8
    assert check[I2C_BASE].string("status") == "okay"
    t48 = check[I2C_BASE + "/touchscreen@48"]
    t4b = check[I2C_BASE + "/touchscreen@4b"]
    assert t48.string("compatible") == "samsung,s6sy761" and t48.cells("reg") == [0x48]
    assert t4b.string("compatible") == "syna,s3908" and t4b.cells("reg") == [0x4B]
    assert t48.cells("vdd-supply") == [mappings[LDO13]]
    assert t48.cells("avdd-supply") == [mappings[LDO1]]
    assert t4b.cells("vdd-supply") == [mappings[LDO13]]
    assert t4b.cells("vcc-supply") == [mappings[LDO1]]
    assert t48.string("compatible") == "samsung,s6sy761"
    assert check["/soc@0/display-subsystem@ae00000/dsi@ae94000/panel@0"].cells("reset-gpios")[2] == 0

    Path(args.output).write_bytes(out)
    print(json.dumps({
        "output": str(args.output),
        "size": len(out),
        "nodes": len(check),
        "symbols": len(check["/__symbols__"].props),
        "new_phandles": {k.split("/")[-1]: v for k, v in mappings.items()},
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
