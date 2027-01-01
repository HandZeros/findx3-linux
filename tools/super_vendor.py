#!/usr/bin/env python3
"""解析 Android dynamic partition (super) 的 LP metadata，拼接指定分区为裸 ext4 镜像。
用法: python3 super_vendor.py <super.raw.img> <分区名,如 vendor> <out.img>
全部 stdlib。super 为 LP 元数据格式（offset 4096 处 magic 0x616C4467 'gDla'）。
"""
import struct, sys

GEOM_MAGIC = 0x616C4467      # LP_METADATA_GEOMETRY_MAGIC
HDR_MAGIC  = 0x414C5030      # LP_METADATA_HEADER_MAGIC
EXT_LINEAR = 0

def main(super_path, part_name, out_path):
    f = open(super_path, 'rb')
    # liblp 布局: [0x0000 保留4K][0x1000 geometry主][0x2000 geometry备][0x3000 metadata slot0]...
    f.seek(0x1000)
    magic, struct_size = struct.unpack('<II', f.read(8))
    f.read(32)  # checksum
    md_max_size, md_slot_count, lblk_size = struct.unpack('<IIQ', f.read(16))
    if magic != GEOM_MAGIC:
        print(f"不是 LP super（geometry magic={magic:#x}）"); sys.exit(1)
    md_base = 0x3000
    print(f"geometry: md_max_size={md_max_size:#x} slots={md_slot_count} logical_blk={lblk_size}")
    f.seek(md_base)
    md = f.read(md_max_size)

    hdr_magic, hdr_maj, hdr_min, hdr_hdr_sz, flags = struct.unpack_from('<IHHII', md, 0)
    if hdr_magic != HDR_MAGIC:
        print(f"metadata magic={hdr_magic:#x} 非 LP header"); sys.exit(1)
    tables_size, tables_offset = struct.unpack_from('<2I', md, 48)
    parts_total, parts_off = struct.unpack_from('<2I', md, 56)
    exts_total, exts_off = struct.unpack_from('<2I', md, 64)
    print(f"metadata: parts={parts_total} exts={exts_total} tables@{tables_offset:#x} size={tables_size:#x}")

    def table(base_off, entry_sz, count):
        p = tables_offset + base_off
        return [md[p + i*entry_sz : p + (i+1)*entry_sz] for i in range(count)]

    parts = table(parts_off, 48, parts_total)     # name[36]+attr(4)+first_ext(4)+num_ext(4)
    exts  = table(exts_off, 24, exts_total)       # num_sectors(8)+type(4)+target_data(8)+source(4)

    print("\n分区表：")
    for i, p in enumerate(parts):
        name = p[:36].rstrip(b'\0').decode('ascii', 'replace')
        fe, ne = struct.unpack_from('<II', p, 36)
        total_sec = 0
        ranges = []
        for k in range(fe, fe + ne):
            e = exts[k]
            ns, et, td = struct.unpack_from('<QIQ', e, 0)
            total_sec += ns
            if et == EXT_LINEAR:
                ranges.append((td, ns * 512))
        print(f"  [{i}] {name:<12} {total_sec*512/2**20:9.1f} MiB  extents={ne}")

    target = part_name.strip()
    sel = next((p for p in parts if p[:36].rstrip(b'\0').decode() == target), None)
    if not sel:
        print(f"\n!! 未找到分区 {target}"); sys.exit(1)
    fe, ne = struct.unpack_from('<II', sel, 36)
    print(f"\n拼接 {target}: {ne} 个 extent -> {out_path}")
    with open(out_path, 'wb') as o:
        for k in range(fe, fe + ne):
            e = exts[k]
            ns, et, td = struct.unpack_from('<QIQ', e, 0)
            if et != EXT_LINEAR:
                print(f"  跳过非 LINEAR extent type={et}"); continue
            f.seek(td)
            remain = ns * 512
            while remain:
                chunk = f.read(min(remain, 1 << 24))
                if not chunk: break
                o.write(chunk); remain -= len(chunk)
    import os
    print(f"完成: {out_path} ({os.path.getsize(out_path)/2**20:.1f} MiB)")

if __name__ == '__main__':
    main(*sys.argv[1:4])
