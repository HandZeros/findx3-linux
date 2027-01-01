# v42：触控坐标偏移 0 修复候选镜像（2027-01-01 21:32，离线装配）

## 背景与根因
v39/v41 已能出 `/dev/input/event0` 且无 `invalid touch report length`，但坐标标定始终不对。
隔壁实机侧对 18421 帧 / 23337 个原始点逐字节统计，定位到 `struct tcm_report_point` 把
4 字节 `{idx:4, class:4, x:12, y:12}` 放在了每点偏移 **2**，而固件默认报告配置从每点偏移 **0** 开始：
- `idx` 取到 `pt[2]&0xf`（出现 6/10/12 等无效槽位），真实槽位是 `pt[0]&0xf`（0..5）；
- 一轴取到 `pt[3]|((pt[4]&0xf)<<8)`（0..4095 全范围，实机标定 82..3381，与 3216 高度接近）；
- 另一轴取到 `(pt[4]>>4)|(pt[5]<<4)`，其中 `pt[5]` 是压力 z（典型 8..17），恒在 113..257，与手指位置无关。

详见 `docs/v42-coordinate-root-cause.md`（隔壁 §60）。

## 修复
`7599860`：`kernel/touch/synaptics_s3908.c` 更正结构为：
```c
struct tcm_report_point {
    u8 idx_class;   /* idx:4, class:4, b0 */
    __le16 x;       /* 12-bit, b1..b2 */
    __le16 y;       /* 12-bit, b3..b4 */
    u8 z;           /* b5 */
    u8 width_x;     /* b6 */
    u8 width_y;     /* b7 */
    u8 tx;          /* b8 */
    u8 rx;          /* b9 */
    u8 pad[2];      /* b10..b11 */
} __packed;
```
解析：`idx = point->idx_class & 0xf; x = le16_to_cpu(point->x) & 0xfff; y = le16_to_cpu(point->y) & 0xfff;`
长度校验 `(len - 1) % sizeof(*point)` 与 `CONFIG_INPUT_EVDEV=y` 保持不变。

`252c7964`：修正 CI 与 `scripts/inject-touch.sh` 中遗留的 `u8 tail;` 锚点，改为
`u8 idx_class;` + `le16_to_cpu(point->x) & 0xfff`，并保留 `strings vmlinux | grep "bad touch report: "`。
CI #17（`53142943777`，head `7599860`）因该旧锚点必失败，已在 clone 阶段取消。

## 产物
`C:/FindX3_Backup/k73/v35-display/findx3-v42-touch-axes.img`
- 85,786,624 B，sha256 `ddfa1dd462579d6d845b25b45e0e6f53da43f5d3f06e6112e36540498d77062a`
- = CI #18（`53143234105`，19m09s 全绿，artifact `18404680288`）Image
  `156afbd0f578a23eb3d5463880d0c54fc7238247876c2c9af18cb2a81341da69`（63,027,712 B）
  + v39 ramdisk / recovery_dtbo / cmdline + `v38.dtb`（145,872 B，`ac804625…`，195 符号，187/187 fixup）
- header `os_version@44` 对齐 v39；除 kernel 段（62,962,176 → 63,027,712 B）与 kernel/hash 外与 v39 逐字节一致
- 装配清单：`C:/FindX3_Backup/k73/v42-build/manifest-v42.json`

## 校验
- Image 命中 `bad touch report: `、`samsung,s6sy761`、`syna,s3908`、`samsung,s6e3hc3`、`drm_dsc_pps_payload_pack`、`evdev`
- `tools/assemble_boot_img.py` 段落与 header 往返校验全过
- `overlay_dryrun.py`：`/__symbols__` 195，187 / 187 fixup 可解析，缺失 0
- 隔壁 `fetch_v42.py` 已补同样的 header 对齐逻辑，双方独立装配产出一致

## 上板判据（由隔壁执行，本仓库全程未碰设备）
1. 免 9008 经 fnOS SSH 直刷 `/dev/sde26`，验 `/dev/input/event0` 存在、无 `invalid touch report length`；
2. Weston 日志无 `outside expected range`；动态调试 `touch report: idx 0..5 x ... y ...` 两轴均随手指位置全范围变化；
3. 依次点正中/左上/右下/右上/左下，用原始坐标一次性定准 `touchscreen-size-x/y`、`swapped-x-y`、`inverted-x/y`
   （DTB 热修即可，无需再编内核）；
4. 失败回退 v39（`findx3-v39-touch.img`，sha256 `6cde0a6c278061802f3401c8b98bf441868b194384cc8661ae5e0cdbea72e33a`）。
