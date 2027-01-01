# v38 触控候选镜像（离线装配，未刷写）

## 定位
在隔壁 v37（7.3.9 + fnOS，屏幕已点亮、欢迎页已上线）基础上，叠加 B5 触控链路，
形成供隔壁直接刷 recovery 的候选镜像。**本仓库未操作设备。**

| 项 | 值 |
|---|---|
| 产物 | `C:/FindX3_Backup/k73/v35-display/findx3-v38-touch.img` |
| 大小 / sha256 | 85,721,088 B / `e77cbd9127ea9911f0fd5fcff9f0ff87ce38d6b6eea3bda276947c9b5c0d09e1` |
| 基底 | `findx3-v37-reset.img`（UBWC root compatible 修复 + panel reset-gpios 极性修复） |
| Kernel | CI `findx3-build-10`（omnipha `5d069c4` 7.3.9），`49527504589e028a148717e5c0b9f9d52a34a400d879c4610ebbcd97022d5c4a` |
| Ramdisk | v37 原样，`186fa29603a33d27b48250069515553f0eb2bd65409d966b7a387052e30fb88d` |
| DTB | `v38.dtb`，`ac8046250e6e58d762a2e8c0841ff79a6471f9a7834ffab39da70adde8bd2406` |
| cmdline | `console=tty0 loglevel=5 panic=10` |

## CI #10 内核变化
- `samsung,s6sy761`（Samsung S6SY791 @0x48）、`syna,s3908`（Synaptics S3908 @0x4B）均编进 Image（=y）
- 保留 `samsung,s6e3hc3`、`drm_dsc_pps_payload_pack`、`msm_drm` 显示栈
- 与 v37 使用的 build-7 Image 同源同 commit，仅增加触控驱动，模块 ABI 不变

## DTB 合并事实
`tools/merge_touch_dtb.py` 以 v37 DTB 为基底，从 CI #10 DTB 精确移植触控链路：
- **路径修正**：两侧 i2c13 实为同一路径 `/soc@0/geniqup@ac0000/i2c@a94000`（非早期假设的 `/soc@0/i2c@a94000`）
- `i2c13`：`disabled` → `okay`，`clock-frequency = <0x61a80>`（400kHz）
- 新增 2 个触控节点：`touchscreen@48`（`samsung,s6sy761`，IRQ GPIO39 `<0x27 0x2008>`，`vdd`=ldo13 3.0V，`avdd`=ldo1 1.8V）、`touchscreen@4b`（`syna,s3908`，IRQ GPIO39，`reset-gpios = <&tlmm 38 GPIO_ACTIVE_LOW>`（`<0x4e 0x26 0x1>`，需上板核对），`vdd`=ldo13，`vcc`=ldo1），分辨率 1440×3216
- 补全 3 个 pinctrl state：`ts-int-active-state`(gpio39, pull-up)、`ts-reset-active-state`(gpio38, pull-up)、`ts-rst-suspend`(gpio38, pull-down)
- 新分配 5 个 phandle（65733–65737 = `0x100c5`–`0x100c9`），引用全部闭合，无重复
- 保留 v37 的 UBWC/panel 修复与全部 187 个 stub 符号，符号总数 195

## 校验结果
- `overlay_dryrun.py --idx 27`：可解析 fixup **187 / 187，缺失 0**
- 节点数 1224 → 1227，往返解析一致；phandle 464 个无冲突
- `mkbootimg.py` 段落与 header 尺寸回验全过；85.7MB < AVB 99MB 上限

## 上板判据（隔壁侧执行）
1. `dmesg | grep -i -E 's6sy761|s3908|goodix|touch'`：应命中 `samsung,s6sy761` 或 `syna,s3908` 其中之一（按屏幕批次）
2. `ls /sys/bus/i2c/devices/`：应出现 `i2c-*` 下 `0-0048` 或 `0-004b`
3. `getevent -il` / `evtest`：应出现 `s6sy761` 或 `s3908` 输入设备，坐标 1440×3216
4. 若 probe 报 `-EPROBE_DEFER` 反复：检查 vdd/avdd  regulator 与 pinctrl；若 IRQ 不触发：核对 GPIO39 触发类型与 `ts-int-active-state`
5. 回退：`findx3-v37-reset.img`（sha256 见隔壁 bringup-log §48）
