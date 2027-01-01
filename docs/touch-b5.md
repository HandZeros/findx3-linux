# B5 触控定位与接入（离线分析，2027-01-01 18:10）

> 目标：解决隔壁 v37 屏幕点亮后「`/dev/input/` 为空、触摸未起」的遗留项。全程只读原厂镜像 + 主线源码，未碰设备。

## 1. 原厂事实来源

`C:/FindX3_Backup/partitions/dtbo.img` **entry27**（`oplus,dtsi_no=0x4e5d`，Find X3 / 20061）的 `fragment@66`：

| 项 | 原厂值 | 主线对应 |
|---|---|---|
| `target` fixup label | `qupv3_se13_i2c` | 原厂主 DTB `/soc/i2c@a94000` → 主线 `i2c13: i2c@a94000`；v22/v37 基底为 `/soc@0/geniqup@ac0000/i2c@a94000` |
| 供应商 A | `sec-s6sy791` `s6sy791_19065@48`，reg `0x48`，`platform_support_project_commandline = 19065_samsung_1440_3168_dsc_cmd` | `samsung,s6sy761`（`drivers/input/touchscreen/s6sy761.c`） |
| 供应商 B | `synaptics-s3908` `synaptics20061@4B`，reg `0x4B`，`platform_support_project_commandline = mdss_dsi_oplus20061_samsung_1440_3216` | `syna,s3908`（`drivers/input/touchscreen/synaptics_s3908.c`） |
| IRQ | `0x27` = GPIO39，`0x2008` | 与主线 `sm8250-oneplus-instantnoodlep.dts` 的 `<0x27 0x2008>` 完全一致 |
| RST | `0x26` = GPIO38，flag `0x1` | `reset-gpios = <&tlmm 38 GPIO_ACTIVE_LOW>`（S3908 驱动使用） |
| `vdd_2v8-supply` | `pm8150_l13`，`0x2de600` = 3.0V | `vreg_l13a_ts_3p0`（`regulators-1/ldo13`） |
| `vcc_1v8-supply` | `pm8150a_l1`，`0x1b7740` = 1.8V | `vreg_l1c_1p8`（`regulators-2/ldo1`） |
| pinctrl | `ts_int_active`（fragment@66:pinctrl-0:0）、`ts_reset_active`（:pinctrl-0:4） | `ts-int-active-state`（gpio39）、`ts-reset-active-state`（gpio38）、`ts-rst-suspend`（suspend） |

两家触控芯片焊在同一条 i2c13 总线上、地址不同（0x48 / 0x4B），随屏幕批次二选一；DTS 同时声明两个节点，内核按 I2C 探测实际存在的那颗。

## 2. 主线驱动绑定核对（omnipha `5d069c4`）

- `s6sy761.c`：`of_match = "samsung,s6sy761"`；`devm_regulator_bulk_get` 必需 `vdd` + `avdd`；`IRQF_TRIGGER_LOW | IRQF_ONESHOT`；不使用 reset-gpio。
- `synaptics_s3908.c`：`of_match = "syna,s3908"`；必需 `vdd` + `vcc` + `reset` gpio（`GPIOD_OUT_LOW`）；`IRQF_ONESHOT`。
- 参考主线同 SoC 已验证节点：`sm8250-oneplus-instantnoodlep.dts`（s6sy761 @0x48，IRQ `<0x27 0x2008>`，vdd `vreg_l13a_ts_3p0`，avdd `vreg_l1c_1p8`）与 `sm8250-oneplus-kebab.dts`（syna,s3908 @0x4b，IRQ `<&tlmm 39 IRQ_TYPE_LEVEL_LOW>`，RST `<&tlmm 38 GPIO_ACTIVE_LOW>`，vdd/vcc 同上）。

## 3. 本次改动（`70ffc44`）

- `device/sm8250-oppo-findx3.dts`：拆分 `ts_int_active`(gpio39) / 新增 `ts_reset_active`(gpio38)；新增 `&i2c13`（clock-frequency 400000、status okay）及 `touchscreen@48`、`touchscreen@4b` 两个节点，坐标 1440×3216。
- `kernel-configs/findx3_defconfig`：`CONFIG_TOUCHSCREEN_S6SY761=y`、`CONFIG_TOUCHSCREEN_SYNAPTICS_S3908=y`（内置进 Image，避免依赖 rootfs 模块加载时序）。
- `.github/workflows/build.yml`：CI 校验增加两个触控 compatible 与两个 `CONFIG_TOUCHSCREEN_*=y`。
- `tools/merge_touch_dtb.py`：离线以 v37 187-stub DTB 为基底，按路径映射合并触控链路并做 phandle 重映射，保留 187/187 fixup。

## 4. 离线候选装配（CI #10 完成后）

以隔壁 v37 镜像为基底：
1. `tools/merge_touch_dtb.py --base v37.dtb --mainline CI#10.dtb -o v38.dtb` → 187/187 fixup + 触控节点闭合校验
2. 替换 boot.img kernel 段为 CI #10 Image（含两个触控驱动 =y）
3. 保留 v37 的 recovery_dtbo（含 UBWC 14B 补丁）与内嵌 DTB 的 `reset-gpios` 极性修复
4. 产出 `findx3-v38-touch.img`，仍**不刷写**，由隔壁侧自行决定刷 recovery 时机
