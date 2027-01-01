#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""merge_wifi_dtb.py —— 把 CI 主线 DTB 的 QCA6390 Wi-Fi pwrseq 链路合并进已验证的 187-stub DTB。

背景：
  ABL 会对我们刷入的 DTB 强套 ColorOS stock dtbo entry27（187 个 __fixups__ label），
  因此 v38.dtb（187 stub + B4 显示 + B5 触控，195 符号、187/187 fixup、实机点亮+触摸可用）
  不能直接换成 CI 新编的主线 DTB（614 符号但缺 174 个 stock label，overlay 会大面积失败）。

  本脚本以 v38.dtb 为基底，从 CI 主线 DTB（含 commit 5fcea0e / 34a4633 的 Wi-Fi 改动）
  读取 qca6390-pmu、wifi@0、wlan/bt pinctrl 与 uart6 bluetooth 的真值属性，
  重映射 phandle 后合并进基底，保持 /__symbols__ 195 项与显示/触控链路逐字节不变。

用法：
  python tools/merge_wifi_dtb.py --base v38.dtb --mainline findx3-v44.dtb -o v44.dtb
"""
import argparse
import json
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fdt  # noqa: E402
from merge_display_dtb import serialize  # noqa: E402

PMU = "/qca6390-pmu"
WIFI = "/soc@0/pcie@1c00000/pcie@0/wifi@0"
BT = "/soc@0/geniqup@9c0000/serial@998000/bluetooth"
PCIE0_PHY = "/soc@0/phy@1c06000"
TLMM = "/soc@0/pinctrl@f100000"
WLAN_STATE = TLMM + "/wlan-default-state/wlan-en"
OLD_QCA639X = "/qca639x"

ALL_CELLS_PROPS = {
    "pinctrl-0", "pinctrl-1", "pinctrl-2", "pinctrl-3",
    "power-domains", "interrupt-parent",
}
FIRST_CELL_PROPS = {"interrupts-extended"}


def u32(x):
    return struct.pack(">I", x)


def ph(node):
    return int.from_bytes(node.props["phandle"], "big")


def load(path):
    blob = Path(path).read_bytes()
    root, _ = fdt.parse(blob)
    hdr = struct.unpack_from(">10I", blob, 0)
    return root, {n.path(): n for n in root.walk()}, blob[hdr[4]:hdr[2]]


def is_ref_prop(name):
    return name.endswith("-supply") or name.endswith("-gpios") or name.endswith("-gpio") or name in ALL_CELLS_PROPS or name in FIRST_CELL_PROPS


def remap_prop(name, val, ph_map):
    if not is_ref_prop(name) or len(val) % 4:
        return val
    cells = list(struct.unpack(">%dI" % (len(val) // 4), val))
    if name.endswith("-gpios") or name.endswith("-gpio") or name in FIRST_CELL_PROPS:
        cells[0] = ph_map.get(cells[0], cells[0])
    else:
        cells = [ph_map.get(c, c) for c in cells]
    return struct.pack(">%dI" % len(cells), *cells)


def clone(src, parent, ph_map):
    dst = fdt.Node(src.name, parent)
    for k, v in src.props.items():
        if k == "phandle":
            old = int.from_bytes(v, "big")
            dst.props[k] = u32(ph_map.get(old, old))
        else:
            dst.props[k] = remap_prop(k, v, ph_map)
    for c in src.children:
        clone(c, dst, ph_map)
    parent.children.append(dst)
    return dst


def check_phandle_closure(root):
    """所有 phandle 引用必须指向树内已存在的 phandle。"""
    have = {ph(n) for n in root.walk() if "phandle" in n.props}
    bad = []
    for n in root.walk():
        for k, v in n.props.items():
            if not is_ref_prop(k) or len(v) % 4:
                continue
            cells = list(struct.unpack(">%dI" % (len(v) // 4), v))
            refs = cells[:1] if (k.endswith("-gpios") or k.endswith("-gpio") or k in FIRST_CELL_PROPS) else cells
            for c in refs:
                if c and c != 0xffffffff and c not in have:
                    bad.append((n.path(), k, c))
    if bad:
        raise AssertionError("phandle 引用未闭合: %s" % bad[:10])
    return len(have)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True, help="v38.dtb（187/187 fixup 已验证基底）")
    ap.add_argument("--mainline", required=True, help="CI 新编主线 DTB（含 QCA6390 pwrseq 节点）")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()

    base_root, A, rsvmap = load(args.base)
    ml_root, M, _ = load(args.mainline)

    for p in (PMU, WIFI, BT, WLAN_STATE, PCIE0_PHY, TLMM):
        if p not in M:
            raise SystemExit("主线 DTB 缺节点: " + p)
    for p in (OLD_QCA639X, BT, WLAN_STATE, PCIE0_PHY, TLMM, "/soc@0/pcie@1c00000/pcie@0"):
        if p not in A:
            raise SystemExit("基底 DTB 缺节点: " + p)
    if M[PMU].string("compatible") != "qcom,qca6390-pmu":
        raise SystemExit("主线 qca6390-pmu compatible 不符")
    if M[WIFI].string("compatible") != "pci17cb,1101":
        raise SystemExit("主线 wifi@0 compatible 不符")

    # 1) 同路径节点：直接复用基底 phandle（电源轨 / tlmm / pinctrl 状态等）
    ph_map = {}
    for p, n in M.items():
        if "phandle" in n.props and p in A and "phandle" in A[p].props:
            ph_map[ph(n)] = ph(A[p])

    # 2) 新引入节点：分配不与基底冲突的 phandle
    next_ph = max(ph(n) for n in A.values() if "phandle" in n.props) + 1
    new_nodes = [PMU] + sorted(p for p in M if p.startswith(PMU + "/") and "phandle" in M[p].props)
    for p in new_nodes:
        ph_map[ph(M[p])] = next_ph
        next_ph += 1

    # 3) 删除占位 qca639x，去掉指向它的 power-domains（pwrseq PMU 不是 genpd）
    del A[OLD_QCA639X].parent.children[A[OLD_QCA639X].parent.children.index(A[OLD_QCA639X])]
    for p in (PCIE0_PHY, BT):
        A[p].props.pop("power-domains", None)

    # 4) 更新 wlan_en_active pinctrl：output-low -> output-high（对齐原厂 cnss_wlan_en_active）
    wlan_en = A[WLAN_STATE]
    for k in list(wlan_en.props):
        del wlan_en.props[k]
    for k, v in M[WLAN_STATE].props.items():
        wlan_en.props[k] = v

    # 5) 合并 qca6390-pmu 子树（根级）
    clone(M[PMU], base_root, ph_map)

    # 6) 合并 pcieport0/wifi@0
    clone(M[WIFI], A["/soc@0/pcie@1c00000/pcie@0"], ph_map)

    # 7) 更新 uart6 bluetooth 的 PMU 输出 supply（保留基底 pinctrl；
    #    删除 enable-gpios，避免与 qca6390-pmu 的 bt-enable-gpios 争抢 tlmm21）
    bt = A[BT]
    for k in list(bt.props):
        if k.endswith("-supply") or k == "enable-gpios":
            del bt.props[k]
    for k, v in M[BT].props.items():
        if k.endswith("-supply"):
            bt.props[k] = remap_prop(k, v, ph_map)

    A = {n.path(): n for n in base_root.walk()}
    out = serialize(base_root, rsvmap)
    check_root, _ = fdt.parse(out)
    check = {n.path(): n for n in check_root.walk()}

    # 往返与关键不变量校验
    assert len(check) == len(A), (len(check), len(A))
    assert len(check["/__symbols__"].props) == 195
    assert check[PMU].string("compatible") == "qcom,qca6390-pmu"
    assert check[WIFI].string("compatible") == "pci17cb,1101"
    assert "output-high" in check[WLAN_STATE].props and "output-low" not in check[WLAN_STATE].props
    assert OLD_QCA639X not in check
    assert "power-domains" not in check[PCIE0_PHY].props and "power-domains" not in check[BT].props
    assert "enable-gpios" not in check[BT].props
    # 显示/触控链路保持
    assert check["/soc@0/display-subsystem@ae00000/dsi@ae94000/panel@0"].cells("reset-gpios")[2] == 0
    i2c13 = "/soc@0/geniqup@ac0000/i2c@a94000"
    assert check[i2c13].string("status") == "okay"
    assert check[i2c13 + "/touchscreen@48"].string("compatible") == "samsung,s6sy761"
    assert check[i2c13 + "/touchscreen@4b"].string("compatible") == "syna,s3908"
    n_ph = check_phandle_closure(check_root)

    Path(args.output).write_bytes(out)
    print(json.dumps({
        "output": str(args.output),
        "size": len(out),
        "nodes": len(check),
        "symbols": len(check["/__symbols__"].props),
        "phandles": n_ph,
        "new_phandles": {p.split("/")[-1]: ph_map[ph(M[p])] for p in new_nodes},
    }, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
