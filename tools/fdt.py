"""Tiny FDT (flattened device tree) reader, pure stdlib.
Used to inspect the stock Find X3 dtb/dtbo without needing dtc on Windows.
"""
import struct

FDT_MAGIC = 0xD00DFEED
FDT_BEGIN_NODE = 1
FDT_END_NODE = 2
FDT_PROP = 3
FDT_NOP = 4
FDT_END = 9


class Node:
    __slots__ = ("name", "props", "children", "parent")

    def __init__(self, name="", parent=None):
        self.name = name
        self.props = {}
        self.children = []
        self.parent = parent

    def path(self):
        parts = []
        n = self
        while n is not None:
            parts.append(n.name)
            n = n.parent
        return "/" + "/".join(reversed(parts[:-1])) if len(parts) > 1 else "/"

    def find(self, sub):
        """sub like 'reserved-memory' or 'soc@0/spmi@c440000' (relative)."""
        cur = self
        for part in sub.strip("/").split("/"):
            nxt = None
            for c in cur.children:
                if c.name == part or c.name.split("@")[0] == part:
                    nxt = c
                    break
            if nxt is None:
                return None
            cur = nxt
        return cur

    def walk(self):
        yield self
        for c in self.children:
            yield from c.walk()

    def cells(self, prop):
        v = self.props.get(prop)
        if v is None:
            return None
        return list(struct.unpack(">%dI" % (len(v) // 4), v[: len(v) // 4 * 4]))

    def string(self, prop):
        v = self.props.get(prop)
        if v is None:
            return None
        return v.rstrip(b"\x00").decode("utf-8", "replace")

    def strings(self, prop):
        v = self.props.get(prop)
        if v is None:
            return None
        return [s.decode("utf-8", "replace") for s in v.rstrip(b"\x00").split(b"\x00")]


def parse(data, offset=0):
    magic, totalsize, off_struct, off_strings, off_rsvmap, version, last_comp, boot_cpu, size_strings, size_struct = struct.unpack(
        ">10I", data[offset: offset + 40]
    )
    if magic != FDT_MAGIC:
        raise ValueError("not an fdt at offset %d (magic %08x)" % (offset, magic))
    # FDT 内部的 padding 是相对结构块起点（FDT 起始偏移）计算的，
    # dtbo.img 里的 FDT 不一定 4 字节对齐（如 0x90941e），不能用绝对偏移对齐。
    def _align(x):
        return offset + ((x - offset + 3) & ~3)

    end = offset + totalsize
    p = offset + off_struct
    strings = offset + off_strings
    root = None
    cur = None
    while p < end:
        (tok,) = struct.unpack(">I", data[p: p + 4])
        p += 4
        if tok == FDT_BEGIN_NODE:
            e = data.index(b"\x00", p)
            name = data[p:e].decode("utf-8", "replace")
            p = _align(e + 1)
            node = Node(name, cur)
            if cur is not None:
                cur.children.append(node)
            else:
                root = node
            cur = node
        elif tok == FDT_END_NODE:
            cur = cur.parent
            if cur is None:
                # root closed: keep scanning for FDT_END
                break
        elif tok == FDT_PROP:
            ln, nameoff = struct.unpack(">II", data[p: p + 8])
            p += 8
            nend = data.index(b"\x00", strings + nameoff)
            pname = data[strings + nameoff: nend].decode("utf-8", "replace")
            cur.props[pname] = data[p: p + ln]
            p = _align(p + ln)
        elif tok == FDT_NOP:
            continue
        elif tok == FDT_END:
            break
        else:
            raise ValueError("bad fdt token %d at %d" % (tok, p - 4))
    return root, totalsize


def iter_blobs(buf):
    """Yield (offset, size) for every concatenated FDT in buf."""
    pos = 0
    n = len(buf)
    while pos + 40 <= n:
        i = buf.find(b"\xd0\x0d\xfe\xed", pos)
        if i < 0:
            break
        totalsize = struct.unpack(">I", buf[i + 4: i + 8])[0]
        yield i, totalsize
        pos = i + totalsize


if __name__ == "__main__":
    import sys

    buf = open(sys.argv[1], "rb").read()
    for off, size in iter_blobs(buf):
        try:
            root, tot = parse(buf, off)
            print(
                "off=%d size=%d model=%s compatible=%s msm-id=%s board-id=%s"
                % (
                    off,
                    size,
                    root.string("model"),
                    root.strings("compatible"),
                    [hex(x) for x in (root.cells("qcom,msm-id") or [])],
                    [hex(x) for x in (root.cells("qcom,board-id") or [])],
                )
            )
        except Exception as e:  # noqa
            print("off=%d size=%d ERR %s" % (off, size, e))
