# super.img（PEDM00 ColorOS V13.1 F.21 线刷包）解析笔记（2027-01-01）

来源：`C:/FindX3_Backup/firmware/fw_out/super.img`（11,190,403,072 B = 10.42 GiB，RAW 非 sparse）。

## LP metadata 实测布局（OPPO 定制，与 AOSP liblp 有差异）

- 0x0000：4 KiB 保留（全零）
- 0x1000 / 0x2000：geometry 主/备（magic `gDla` 0x616C4467；md_max_size=0x10000，slots=2，logical_block=4096）
- 0x3000 / 0x13000：metadata slot0/slot1（header magic `0PLA` 0x414C5030，header_size=128）
- header 字段偏移（实测）：@0x08 header_size、@0x30–0x4f 32B 校验、
  @0x50 起：0, partitions_total, partitions_offset(52), extents_offset(780), extents_total(38),
  extents_entry_size(24), groups_offset(1692), groups_total(2), groups_entry_size(48),
  block_devices_offset(1788), block_devices_total(1), block_device_entry_size(64)
- **partitions 表在 md+0x80，条目 52 B**（name[36] + attr u32 + first_extent u32 + num_extents u32 + 4B 填充）
  —— 15 个分区：system, vendor, product, my_engineering, my_product, system_ext, my_heytap,
  my_stock, my_region, my_carrier, my_preload, my_company, my_manifest, my_bigball（+odm 待确认）
- vendor：first_extent=3, num_extents=1；system：0..2（3 个）
- **extents 表位置待定**：md+0x38c 处有形似 extents 的数据（24 B 条目，
  num_sectors 语义像 4K 扇区），但其 target_data 无法用任何一致单位解释出全分区覆盖，
  与实测文件系统落点对不上 —— **不要直接沿用，提取 vendor 请走下述地面真值路径**。

## 地面真值：13 个 4K 对齐的 EROFS 文件系统起点（全量魔数扫描）

```
0x100000    0x178000    0x2e278000 (385.6 MiB)
0x48e78000  0x48ef8000  0x833f8000 (2.05 GiB)
0x9a2f8000  0xc7a78000 (1082.5 MiB)  0x10b978000 (4.18 GiB)
0x1795f8000 (5.90 GiB)  0x1860f8000 (6.09 GiB)
0x1ca2f8000 (7.16 GiB)  0x1d6d78000 (7.36 GiB)
```
（另有 4 处非 4K 对齐命中，判定为噪声）

对应分区候选推断：0x2e278000(385.6M)≈product 系、0xc7a78000(1082M)≈system_ext 系、
7.36 GiB≈my_bigball。**vendor 未唯一确定** —— vendor 可能是 ext4（扫描未做对齐过滤）
或被 OPPO 改造过。

## 提取 /vendor/firmware 的推荐路径（按代价排序）

1. **adb 直读（最省事，手机进 ColorOS 后 5 分钟）**：
   `adb shell ls /vendor/firmware/` → `adb pull /vendor/firmware/qca .`
   ath11k 需要的文件：`qca6390/hw2.0/{amss.bin,m3.bin,board-2.bin}`（或 vendor 里的实际路径）。
2. WSL：`simg2img` 不需要（已是 raw），直接 `debugfs -R "ls -l /firmware" vendor.img`？
   —— 仅当 vendor 是 ext4；EROFS 则用 `fsck.erofs --extract`（erofs-utils，Ubuntu 有包）。
3. 主线内核活 shell（v19）里挂载动态分区需自建 dm-linear，代价高，不推荐。

## 工具（本仓库 tools/）

- `sparse_to_raw.py`：sparse→raw（本包 super 已是 raw，用不上但留作通用工具）
- `super_vendor.py`：LP 解析骨架（geometry/header/partitions 表已验证可用；
  extents 单位解释未定，见上）
