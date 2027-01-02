#!/usr/bin/env python3
"""v81 = v80-s1-sink.dtb + 启用 PM8150B fuel-gauge@4000（qcom_fg -> qcom-battery SOC）。

背景（隔壁 v80-fnos 实测 2027-01-03 00:45）：
- mp2650-input online=1 Charging (VIN 4.55V/1.2A)，SMB5 online=1 Charging(+37.6mA)；
- bq27541@55 在 i2c-16 NACK（仅 da9313@0x68 ACK），SOC 无来源；
- CONFIG_BATTERY_QCOM_FG=y 已在 CI #34 Image 内建（字符串 qcom,pm8150b-fg / qcom-battery 均在）。

改动：
1) /soc@0/spmi@c440000/pmic@2/fuel-gauge@4000: status=okay；
2) fuel-gauge@4000 增 monitored-battery=<&battery>（qcom_fg probe 要 power_supply_get_battery_info）；
3) /battery 补 voltage-min-design-microvolt=<3000000>（1S Li-ion；qcom_fg 暴露 VOLTAGE_MIN_DESIGN）；
4) i2c16 的 battery@55(bq27541) 置 disabled（NACK 无数值，避免 16-0055 噪声）；i2c16 总线仍 okay。
"""
import hashlib, struct, sys
from pathlib import Path
REPO = Path(r"C:/Users/hz/WorkBuddy/2026-12-31-20-40-31/porting/repo")
sys.path.insert(0, str(REPO / "tools"))
import fdt
from merge_display_dtb import serialize

SRC = Path(r"C:/FindX3_Backup/k73/v44-build/v80-s1-sink.dtb")
OUT = Path(r"C:/FindX3_Backup/k73/v44-build/v81-fg.dtb")

blob = SRC.read_bytes()
root, _ = fdt.parse(blob)
nodes = {n.path(): n for n in root.walk()}
fg = [n for n in root.walk() if n.name == "fuel-gauge@4000"][0]
bat = nodes["/battery"]
ph = bat.props.get("phandle")
assert ph is not None, "battery phandle missing"
print("battery phandle raw:", ph.hex())

fg.props["status"] = b"okay\x00"
fg.props["monitored-battery"] = ph
if "voltage-min-design-microvolt" not in bat.props:
    bat.props["voltage-min-design-microvolt"] = struct.pack(">I", 3000000)

for n in root.walk():
    if n.name == "battery@55" and n.path().endswith("i2c@888000/battery@55"):
        n.props["status"] = b"disabled\x00"

hdr = struct.unpack_from(">10I", blob, 0)
out = serialize(root, blob[hdr[4]:hdr[2]])
OUT.write_bytes(out)

r2, _ = fdt.parse(out)
n2 = {n.path(): n for n in r2.walk()}
fg2 = [n for n in r2.walk() if n.name == "fuel-gauge@4000"][0]
assert fg2.string("status") == "okay"
assert fg2.props["monitored-battery"] == ph
assert n2["/battery"].props["voltage-min-design-microvolt"] == struct.pack(">I", 3000000)
b55 = [n for n in r2.walk() if n.name == "battery@55"][0]
assert b55.string("status") == "disabled"
# 确认 sink 修复与 mp2650 节点未受影响
c = [n for n in r2.walk() if n.path().endswith("/typec@1500/connector")][0]
assert c.string("power-role") == "dual" and c.string("try-power-role") == "sink"
assert n2["/soc@0/geniqup@9c0000/i2c@994000/charger@5c"].strings("compatible") == ["mps,mp2650"]
print("v81.dtb", len(out), "sha256", hashlib.sha256(out).hexdigest(),
      "nodes", len(n2), "symbols", len(n2["/__symbols__"].props))
