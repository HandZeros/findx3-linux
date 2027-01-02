#!/bin/bash
# Find X3 MP2650 charger input/status driver (S1, 2027-01-02).
#
# OPPO/realme 2S boards (RMX1931 samurai, Find X3 k73) charge through the
# external MP2650 buck-boost charger on I2C5 0x5c, not through PM8150B SMB5.
# The thin power_supply driver comes from hmhmdcy/realme-x2-pro-linux
# (drivers/power/supply/mp2650_charger.c), exposing ONLINE (ACOK), STATUS,
# VOLTAGE_NOW (VIN ADC) and CURRENT_NOW (IIN ADC), plus an optional OTG VBUS
# regulator that is only registered when the DT node has otg-gpios.
#
# 用法: bash scripts/inject-charger.sh <kernel_dir>
set -euo pipefail

KD="${1:?usage: inject-charger.sh <kernel_dir>}"
SRC="$(cd "$(dirname "$0")/.." && pwd)/kernel/chargers/mp2650_charger.c"
DST="$KD/drivers/power/supply/mp2650_charger.c"
KCONFIG="$KD/drivers/power/supply/Kconfig"
MAKEFILE="$KD/drivers/power/supply/Makefile"

test -f "$SRC" || { echo "::error::找不到 $SRC"; exit 1; }
test -d "$KD/drivers/power/supply" || { echo "::error::内核树缺 drivers/power/supply"; exit 1; }
cp "$SRC" "$DST"

python3 - "$KCONFIG" "$MAKEFILE" <<'PYEOF'
import sys
kconfig, makefile = sys.argv[1:3]

s = open(kconfig).read()
if "config CHARGER_MP2650" not in s:
    anchor = "endif # POWER_SUPPLY"
    assert s.count(anchor) == 1, "Kconfig endif anchor not unique"
    block = """config CHARGER_MP2650
\ttristate "Monolithic Power MP2650 input/status support"
\tdepends on I2C
\tdepends on REGULATOR
\thelp
\t  Say Y here to enable the MP2650 USB input/charger status driver
\t  used on OPPO/realme 2-cell phones (RMX1931 samurai, Find X3 k73).
\t  It exposes input ONLINE/STATUS and VIN/IIN ADC through the standard
\t  power_supply class, and optionally registers the board OTG VBUS
\t  boost regulator (usb-otg-vbus child, otg-gpios).

"""
    s = s.replace(anchor, block + anchor, 1)
    open(kconfig, "w").write(s)
    print("Kconfig: CHARGER_MP2650 added")
else:
    print("Kconfig: CHARGER_MP2650 already present")

m = open(makefile).read()
if "mp2650_charger.o" not in m:
    if not m.endswith("\n"):
        m += "\n"
    m += "obj-$(CONFIG_CHARGER_MP2650)\t+= mp2650_charger.o\n"
    open(makefile, "w").write(m)
    print("Makefile: mp2650_charger.o added")
else:
    print("Makefile: mp2650_charger.o already present")
PYEOF

grep -q "config CHARGER_MP2650" "$KCONFIG"
grep -q "mp2650_charger.o" "$MAKEFILE"
echo "MP2650 charger driver injected"
