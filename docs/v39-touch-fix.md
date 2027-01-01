# v39 触控修复（针对隔壁 §52 v38 上板测试）

## 上板事实（隔壁 §52，19:13）
- v38 成功 probe 出 `synaptics-tcm 13-004b`（Find X3 实焊 Synaptics S3908），`gpio38 out high`、`gpio39 in low pull up`，说明 DTS 接线与供电/复位极性正确。
- 两个阻塞：
  1. `CONFIG_INPUT_EVDEV=m`，`evdev.ko.zst` 被 BTF 校验拒绝（`BPF: Invalid name / failed to validate module [evdev] BTF: -22`），`/dev/input/` 不存在。
  2. `synaptics-tcm 13-004b: invalid touch report length` 2914 次：主线 `synaptics_s3908.c` 硬编码 OnePlus 8T 的 `(len - 3) % 11 == 0`，Find X3 固件出厂默认报告配置不同。

## 本仓库修复
1. `kernel-configs/findx3_defconfig`：`CONFIG_INPUT_EVDEV=m` → `=y`，evdev 直接编进 Image，绕开模块 BTF 校验。
2. `kernel/touch/synaptics_s3908.c`（基于 omnipha `5d069c4` 原版最小补丁）：
   - 新增 `CMD_GET_TOUCH_REPORT_CONFIG (0x25)`：probe 时 dump 一次固件默认配置 TLV 供协议核对。
   - 新增 `CMD_SET_TOUCH_REPORT_CONFIG (0x26)` + `tcm_set_report_config()`：先 `TCM_DISABLE_REPORT (0x06)` 停上报，再下发与 `struct tcm_report_point`（11 字节/点）严格自洽的 TLV 配置：`FPS(8) + FOREACH_ACTIVE_OBJECT + [unknown(8) + buttons(1) + pad(7) + idx(4) + class(4) + x(12) + y(12) + z(8) + wx(8) + wy(8) + tx(8) + rx(8)] * N + FOREACH_END + END`，即 payload = `1 + 11*N`，29 字节配置。
   - `tcm_handle_touch_report()`：校验改为 `(len - 1) % 11 == 0`（与循环 `(len-1)/11` 一致），非法长度时**安全 return**（原来继续解析有越界读风险）并限频打印 `bad touch report:` hex dump（含实际长度）。
   - SET 失败仅 `dev_warn` 继续 probe，不破坏输入设备注册；此时 hex dump 可用于下一轮精确逆向。
3. `scripts/inject-touch.sh` + CI：注入修订驱动，新增校验 `CONFIG_INPUT_EVDEV=y` 与 `nm vmlinux | grep tcm_set_report_config`。

## 装配与验证（CI 完成后的离线步骤）
- DTB 不变（v38.dtb，187/187 fixup），只需换 CI 新 Image 装配 `findx3-v39-touch.img`。
- 上板判据：
  - `ls /dev/input/event*`：应出现 event0
  - `dmesg | grep -i -E 'touch report config|s3908|evdev'`：应见 `touch report config set to 11-byte point layout` 且无 `invalid touch report length`
  - `getevent -il` / `evtest`：应见 `Synaptics TCM Oncell Touchscreen`，坐标上限 1440×3216
  - Weston/libinput 应自动识别触摸（无需 `--continue-without-input`）
- 若仍报 `invalid touch report length N`：`dmesg | grep -A 4 'bad touch report'` 与 `touch report config:` 即为固件真实配置，据此调整 TLV 与解析式即可。
