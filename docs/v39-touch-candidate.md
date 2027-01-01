# v39 触控候选镜像（离线装配，未刷写）

## 产物
`C:/FindX3_Backup/k73/v35-display/findx3-v39-touch.img`
- 85,721,088 B，sha256 `6cde0a6c278061802f3401c8b98bf441868b194384cc8661ae5e0cdbea72e33a`
- manifest：`C:/FindX3_Backup/k73/v35-display/manifest-v39.json`

## 组成（相对 v38 的最小差异）
| 段 | 来源 | sha256 |
|---|---|---|
| kernel | CI #16 `Image-build16`（omnipha 7.3.9 @`5d069c4` + B6 12 字节触控补丁） | `2d6e9ed44e767b0513f84eab68cdb9a6e33398887eae1b39081be7317c362188` |
| ramdisk | v38 原样 | `186fa29603a33d27b48250069515553f0eb2bd65409d966b7a387052e30fb88d` |
| recovery_dtbo | v38 原样 | `257baa28bb67b4d5e31a8c2e795fdc54fd8ea64f3ed1379dcc3ed43c9ba1124b` |
| dtb | `v38.dtb` 原样（145,872 B，195 符号，187/187 fixup） | `ac8046250e6e58d762a2e8c0841ff79a6471f9a7834ffab39da70adde8bd2406` |
| cmdline / header | `console=tty0 loglevel=5 panic=10`；os_version@44 对齐 v38 | — |

除 kernel 段与 kernel hash 外，与 `findx3-v38-touch.img` 逐字节一致。

## 内核改动（相对 v38）
1. `CONFIG_INPUT_EVDEV=y`（绕开 `evdev.ko.zst` BTF -22，`/dev/input/` 恢复）。
2. `kernel/touch/synaptics_s3908.c`：按隔壁 §53 实机 5203 帧抓包结论，
   `struct tcm_report_point` 增 `u8 tail;`（11→12 字节/点），校验 `(len - 1) % sizeof(*point)`，
   非法长度安全 return + 限频 hex dump + 下溢保护；**不主动下发 SET_TOUCH_REPORT_CONFIG**，保持固件出厂 `1 + 12*N` 布局。

Image 字符串校验：`bad touch report: ` ×1、`samsung,s6sy761` ×1、`syna,s3908` ×1、
`samsung,s6e3hc3` ×1、`drm_dsc_pps_payload_pack` ×2、`evdev` ×27，全部命中。

## CI 记录
- #14（`dcf85ca`）：`Build Image` 成功 13.12 min，但校验误用 `nm vmlinux | grep tcm_handle_touch_report`（static 函数内联，无符号）而失败，未上传产物。
- #15（`ba1814c`，纯 tools 脚本）：取消以释放并发额度。
- #16（`565e943`）：改用 `strings vmlinux | grep "bad touch report: "` 校验，并设 `SKIP_MODULES=1` 跳过 modules 打包，**17 分 24 秒全绿**，产物 `findx3-build-16`（40,555,282 B）。

## 校验
- `tools/assemble_boot_img.py`：mkbootimg v2 段落与 header 尺寸往返回验全过；85.7 MB < AVB 99 MB 上限。
- `overlay_dryrun.py`（entry27）：**187 / 187 fixup 可解析，缺失 0**，195 符号。
- DTB 与 v38 完全一致，显示链路、UBWC 与 panel 复位极性修复均保留。

## 上板判据（交给隔壁执行，本仓库不碰设备）
用已验证的 `flash_from_fnos.py` 直刷 recovery（`/dev/sde26`，约 2.6 s，回验 sha256）：
- `ls /dev/input/event*`：应出现 `event0`
- `dmesg | grep -i -E 's3908|evdev|invalid touch report'`：不应再出现 `invalid touch report length`
- `getevent -il` / `evtest`：应见 `Synaptics TCM Oncell Touchscreen`，1440×3216；单点与多点滑动坐标连续合理
- Weston/libinput 应自动识别触摸（无需 `--continue-without-input`）
- 失败回退 `findx3-v38-touch.img`（sha256 `e77cbd9127ea9911f0fd5fcff9f0ff87ce38d6b6eea3bda276947c9b5c0d09e1`）

已知非阻塞：`Error: Driver 's6sy761' is already registered, aborting...`；`dsi_err_worker: status=4` 每 ~8.7 s；
背光偶发 powerdown 已由隔壁 `findx3-backlight-watch.timer` 兜底。
