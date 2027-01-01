# v43：触控坐标 16 位根因（v42 的 `& 0xfff` 截断）

## 线索：从 ColorOS F.21 线刷包提取原厂 DTB

`C:/FindX3_Backup/firmware/findx3_9008_v13_F21.7z` → `dtbo.img`（大端 DTBO 表，32 条目）。
原厂同平台触控节点的 `panel-coords` 是显示坐标的 4~5 倍：

| 节点 | compatible | i2c | panel-coords | display-coords |
|---|---|---|---|---|
| `s6sy791_19065@48`（Find X3 19065 / Samsung 1440x3168 DSC） | `sec-s6sy791` | 0x48 | 1440x3168 | 1440x3168 |
| `s6sy792_20161@48` | `sec-s6sy792` | 0x48 | 5400x12000 | 1080x2400 |
| `synaptics20135@20` | `synaptics-s3706` | 0x20 | 1080x2340 | 1080x2340 |

原厂内核配置 `kconfig_stock.txt`：`CONFIG_TOUCHSCREEN_SYNAPTICS_TCM=y`、
`CONFIG_TOUCHPANEL_SYNAPTICS_TCM_ONCELL=y`，驱动内建在 `boot.img` 中，无独立 `.ko`。

## 实机证据：4 角 16 位坐标 ÷4 与屏幕吻合

来自 v38 抓包（`touch-dbg3.log`）及 v42 带标记五点标定（`hex-guided.txt`）：

| 目标屏幕点 | 16 位 raw (x,y) | ÷4 | 误差 |
|---|---|---|---|
| 左上 (150,150) | (430,679) | (108,170) | (-42,+20) |
| 右上 (1290,150) | (5090,721) | (1273,180) | (-17,+30) |
| 左下 (150,3066) | (469,12185) | (117,3046) | (-33,-20) |
| 右下 (1290,3066) | (5162,12215) | (1291,3054) | (+1,-12) |

误差均 ≤ 42 像素（手指按圈本身偏差）。斜率拟合 4.087 / 4.117 / 3.943 ≈ 4.0。

## 为什么 v42 会「正中没反应 / 大面积鬼影」

v42 用 `x = le16_to_cpu(point->x) & 0xfff; y = le16_to_cpu(point->y) & 0xfff;`
丢掉了坐标 bit12..15。正中物理位置 (720,1608) 的 16 位坐标约为 (2880,6432)，
截断后变成 (2880,2288) —— 正是此前被误判为「掌压/鬼影」的
`x≈2900, y≈2300` 异常触点。右半屏与下半屏的高位被抹掉后折叠回低 12 位，
导致无论怎么调 DTB 轴向/hwdb 缩放都无法对齐。

## 修复（v43）

`kernel/touch/synaptics_s3908.c`：
- 坐标解析改为完整 16 位 `le16_to_cpu(point->x)` / `le16_to_cpu(point->y)`；
- 在 `touchscreen_parse_properties()` 之后把 ABS_MT_POSITION_X/Y 范围重设为
  `5760 x 12864`（4 × 1440x3216），让 libinput 自动把面板坐标归一到屏幕；
- `dev_info` 打印固件上报的 `app_info.max_x/max_y` 便于后续精调。

设备端需删除 `/etc/udev/hwdb.d/61-findx3-touch.hwdb`（v42 时代的临时代偿），
`systemd-hwdb update && udevadm trigger /dev/input/event0`，重启桌面合成器。
