# v38 实机触摸报告 hex dump 与格式分析（隔壁 §52 / §53 交叉验证）

采集方式：v38 镜像上板，动态调试 `echo "file drivers/input/touchscreen/synaptics_s3908.c +p" > /sys/kernel/debug/dynamic_debug/control`
+ `dmesg -w` 流式抓取，用户实机点按/滑动约 3 分钟，原始日志：`C:\FindX3_Backup\k73\touch-dbg3.log`（5203 帧）。

## 报告长度分布（关键）
| `header.length` | 帧数 | 结构 |
|---|---|---|
| 1 | 150 | 释放/无触点帧 `a5 11 01 00 00` |
| 13 | 4076 | 1 个触点 |
| 25 | 902 | 2 个触点 |
| 37 | 70 | 3 个触点 |
| 49 | 5 | 4 个触点 |

即 **`payload_len = 1 + 12 * N`**，校验应为 **`(len - 1) % 12 == 0`**（`len` 为去掉 4 字节 header 后的 payload 长度）。
主线驱动的 `(len - 3) % 11 == 0` 与 v39 草稿的 `(len - 1) % 11 == 0` 都不匹配；每点应为 **12 字节**（主线 `struct tcm_report_point` 为 11 字节，少 1 字节）。

## 典型帧（单点，静止/拖动）
```
a5 11 0d 00 | 00 | 10 25 14 46 14 0d d0 00 03 00 02 00
a5 11 0d 00 | 00 | 10 01 16 ff 18 08 20 01 05 00 3a 00
```
- `a5 11 0d 00`：marker=`a5`, code=`0x11`(REPORT_TOUCH), length=`0x000d`=13
- payload[0] = `0x00`（FPS 字节，所有帧恒为 0）
- 后续每点 12 字节：`b0 b1 b2 b3 b4 b5 b6 b7 b8 b9 b10 b11`
  - `b0` = `0x10..0x13`：高半字节恒为 1（class/finger），低半字节为 slot/index（0..3 等）
  - `b2..b3` 在慢速横滑中近似恒定（`0x1601 → 0x1612`），`b4..b5` 连续单调变化（`0x18ff → 0x1a7b`）
  - 按 12-bit 解包：`X = ((b3 & 0x0f) << 8) | b2`（约 1537~1558），`Y = ((b5 & 0x0f) << 8) | b4`（约 2303~2683）
  - `b6` = `0x08` 常见恒定，`b7` = `0x40` 恒定，`b8` = `0x01`，`b9` = `0x05/0x06`，`b10/b11` 为小数值/0

## 多点帧验证（12 字节步长）
```
a5 11 19 00 | 00 | 10 9f 07 ae 2b 0b b0 00 00 00 00 00 | 01 15 80 42 e3 10 d6 00 00 00 40 00 a
```
（完整 29 字节：`a511190000109f07ae2b0bb000000000001158042e310d60000004000a`）
按 12 字节切分得到 2 个对象；37/49 字节同理分别得 3/4 个对象，坐标连续合理。用 11 字节步长会把第 2 点起全部错位。

## 对 v39 修复的建议
1. `tcm_handle_touch_report()` 的长度校验改为 `(len - 1) % 12 == 0`（或更稳妥：按 `CMD_GET_TOUCH_REPORT_CONFIG (0x25)` 返回的 TLV 动态解析，参考原厂 `synaptics_tcm_touch.c` 的 `touch_get_report_data()`）。
2. `struct tcm_report_point` 增加 1 字节尾部字段（11 → 12 字节）；若走动态 TLV 则无需硬编码。
3. v39 草稿里下发的 29 字节 TLV 是 11 字节/点布局，固件很可能拒收或仍产生 1+12N 报告；建议改为 12 字节/点，或直接采用固件默认配置 + 动态解析。
4. 若需进一步核对固件默认 TLV，v39 probe 中 `CMD_GET_TOUCH_REPORT_CONFIG` 的 `touch report config:` hex dump 可直接与上面的 1+12N 结论互证。

## 附：黑屏小插曲
动态调试期间屏幕曾变黑，根因是背光 sysfs `bl_power=1`（powerdown）、`brightness=0`，`fb0/blank=0` 与 `gpio75 out high` 正常；执行
```
echo 0 > /sys/class/backlight/ae94000.dsi.0/bl_power
echo 2047 > /sys/class/backlight/ae94000.dsi.0/brightness
```
后恢复。后续可在 `findx3-display-on.service` 加背光守护避免复发。
