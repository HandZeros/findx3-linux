"""Scan stock Find X3 dtbo.img for display overlay content (panel node, supplies, gpios).
Uses fdt.py (pure stdlib).
"""
import sys
sys.path.insert(0, r"C:/Users/hz/WorkBuddy/2026-12-31-20-40-31/porting/repo/tools")
import fdt


def show_prop(n, p, maxlen=64):
    v = n.props[p]
    if len(v) <= maxlen and all(32 <= c < 127 or c == 0 for c in v):
        return repr(n.string(p))
    if len(v) % 4 == 0 and len(v) <= 32:
        return str(n.cells(p))
    h = v[:32].hex()
    return f"<{len(v)}B {h}{'...' if len(v) > 32 else ''}>"


def main(path):
    buf = open(path, "rb").read()
    for off, size in fdt.iter_blobs(buf):
        try:
            root, _ = fdt.parse(buf, off)
        except Exception as e:
            continue
        blob = buf[off:off + size]
        if b"oplus20061" not in blob and b"S6E3HC3" not in blob:
            continue
        print(f"===== FDT off={off:#x} size={size} model={root.string('model')} =====")
        # print nodes mentioning oplus20061 / panel / dsi and interesting props
        for n in root.walk():
            comp = (n.strings("compatible") or [])
            nm = n.name
            if any(("oplus20061" in c or "panel" in c.lower() or "dsi" in nm.lower() or "dsi" in c.lower())
                   for c in comp) or "panel" in nm.lower():
                if len(n.props) == 0:
                    continue
                print(f"  [{n.path()}] {nm} compat={comp}")
                for p in sorted(n.props):
                    if p in ("compatible",):
                        continue
                    if any(k in p for k in ("gpio", "supply", "vout", "vddr", "te-esd", "reset", "panel-name",
                                            "ctrl-num", "phy-num", "pinctrl", "width", "height", "label")):
                        print(f"      {p} = {show_prop(n, p)}")
        # search scalar prop names containing vout/te-esd/vddr-aod anywhere in blob nodes
        for n in root.walk():
            for p in n.props:
                if any(k in p for k in ("vout", "te-esd", "vddr-aod", "esd")):
                    print(f"  ~ {n.path()} : {p} = {show_prop(n, p)}")
        print()


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else r"C:/FindX3_Backup/partitions/dtbo.img")
