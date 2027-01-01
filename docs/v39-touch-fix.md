# v39 触控修复（针对隔壁 §52/§53 v38 上板测试与实机抓包）

## 上板事实
- 隔壁 §52（19:13）：v38 成功 probe 出 `synaptics-tcm 13-004b`（Find X3 实焊 Synaptics S3908），`gpio38 out high`、`gpio39 in low pull up`，说明 DTS 接线、供电与复位极性正确。两个阻塞：
  1. `CONFIG_INPUT_EVDEV=m`，`evdev.ko.zst` 被 BTF 校验拒绝（`BPF: Invalid name / failed to validate module [evdev] BTF: -22`），`/dev/input/` 不存在。
  2. `synaptics-tcm 13-004b: invalid touch report length` 2914 次：主线 `synaptics_s3908.c` 硬编码 OnePlus 8T 的 `(len - 3) % 11 == 0`。
- 隔壁 §53（19:46）：开启 `drivers/input/touchscreen/synaptics_s3908.c +p` 动态调试，实机点按/滑动抓到 **5203 帧**原始报告，日志 `C:/FindX3_Backup/k73/touch-dbg3.log`。

## 实机报告格式（已由抓包证实）
帧头 `a5 11 <len:le16>`，payload 长度 `len = 1 + 12 * N`（N=0..6 触点，观测到 1/13/25/37/49/73）：
- `payload[0] = 0x00`：FPS 报告
- 之后每点 **12 字节**（比主线 `struct tcm_report_point` 的 11 字节多 1 个尾部字节）：

| 字节偏移 | 含义 |
|---|---|
| b0 | `0x10..0x15`：高半字节 class=1，低半字节触点序号；多点帧严格连续递增，是 12 字节步进的铁证 |
| b1 | 状态/按键字节 |
| b2..b5 | `__le32 point`：`idx:4, class:4, x:12, y:12`（与主线结构体一致；单点帧 `(len-1)/11==1` 时坐标已正确解出） |
| b6..b10 | `z, width_x, width_y, tx, rx`（与主线结构体一致） |
| b11 | Find X3 新增尾部字节 |

证据帧（len=13，1 点）：
```
a5 11 0d 00 | 00 | 10 19 16 de 17 08 20 01 04 00 46 00
```
`b2..b5 = 16 de 17 08` → `le32 = 0x0817de16` → `idx 6, x 2014, y 129`，与抓包日志 `touch report: idx 6 x 2014 y 129` 完全一致。

len=73（6 点）按 12 字节切分，各点 b0 依次为 `10 11 12 13 14 15`；按 11 字节连续步进则从第二点起错位，输出垃圾坐标。

## 本仓库最终修复（v39，已撤销早先的 11 字节 TLV 草稿）
1. `kernel-configs/findx3_defconfig`：`CONFIG_INPUT_EVDEV=m` → `=y`，evdev 直接编进 Image，绕开模块 BTF 校验。
2. `kernel/touch/synaptics_s3908.c`（基于 omnipha `5d069c4` 原版最小补丁）：
   - `struct tcm_report_point` 末尾增加 `u8 tail;`（11 → 12 字节），不改固件出厂报告配置（避免 SET_TOUCH_REPORT_CONFIG 破坏实机已知布局）。
   - `tcm_handle_touch_report()`：校验改为 `(len - 1) % sizeof(*point) == 0`，循环仍为 `(len - 1) / sizeof(*point)`；非法长度时**安全 return**（原来继续解析有越界读风险）并限频打印 `bad touch report:` hex dump（最多 3 次，含实际长度）。
   - 增加 `len < sizeof(header) + 1` 下溢保护。
3. `scripts/inject-touch.sh` + `.github/workflows/build.yml`：注入 12 字节点补丁，校验 `u8 tail;`、`(len - 1) % sizeof(*point)`、`CONFIG_INPUT_EVDEV=y` 与 `nm vmlinux | grep tcm_handle_touch_report`。

## 装配与验证（CI 完成后的离线步骤）
- DTB 不变（v38.dtb，187/187 fixup），只需换 CI 新 Image 装配 `findx3-v39-touch.img`。
- 上板判据：
  - `ls /dev/input/event*`：应出现 event0
  - `dmesg | grep -i -E 's3908|evdev'`：应无 `invalid touch report length`（单点与多点均验证）
  - `getevent -il` / `evtest`：应见 `Synaptics TCM Oncell Touchscreen`，坐标上限 1440×3216；多点滑动坐标应连续、量级合理
  - Weston/libinput 应自动识别触摸（无需 `--continue-without-input`）
- 顺带已知（非阻塞）：`Error: Driver 's6sy761' is already registered, aborting...` 重复注册警告；`dsi_err_worker: status=4` 每 ~8.7s 一次；背光 `bl_power=1/brightness=0` 变黑已由隔壁 `findx3-backlight-watch` 服务兜底。
