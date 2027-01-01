#!/usr/bin/env python3
"""Android sparse image -> raw 转换（流式，stdlib only）。
用法: python3 sparse_to_raw.py <in.sparse.img> <out.raw.img>
识别: 偏移 0 处 magic 0xED26FF3A（小端读出 0x3AFF26ED 时为 sparse）。
"""
import struct, sys

SPARSE_MAGIC = 0xED26FF3A

def main(src, dst):
    with open(src, 'rb') as f:
        header = f.read(28)
        magic, major, minor, file_hdr_sz, chunk_hdr_sz, blk_sz, total_blks = struct.unpack('<IHHIIII', header)
        if magic != SPARSE_MAGIC:
            print(f"不是 sparse 镜像（magic={magic:#x}），直接按 raw 处理")
            import shutil; shutil.copyfile(src, dst); return
        print(f"sparse v{major}.{minor} blk_sz={blk_sz} total={total_blks*blk_sz} ({total_blks*blk_sz/2**30:.2f} GiB)")
        with open(dst, 'wb') as o:
            o.truncate(total_blks * blk_sz)
            out_pos = 0
            while True:
                ch = f.read(chunk_hdr_sz)
                if len(ch) < chunk_hdr_sz:
                    break
                t, _, size, total = struct.unpack('<HHII', ch[:12])
                if t == 0:      # RAW
                    data = f.read(size * blk_sz)
                    o.seek(out_pos); o.write(data); out_pos += size * blk_sz
                elif t == 1:    # FILL
                    val = f.read(4)
                    o.seek(out_pos)
                    remain = size * blk_sz
                    block = val * (blk_sz // 4)
                    while remain > 0:
                        n = min(remain, blk_sz)
                        o.write(block[:n]); remain -= n
                    out_pos += size * blk_sz
                elif t == 2:    # DONT_CARE
                    out_pos += size * blk_sz
                elif t == 3:    # CRC32
                    f.read(4)
                else:
                    print(f"未知 chunk 类型 {t}，中止"); sys.exit(1)
            print(f"完成: {dst}")

if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
