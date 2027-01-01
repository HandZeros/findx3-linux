# P2 硬件线索离线清单（ColorOS F.21 boot.img DTB + dtbo.img，2027-01-02 05:45）

来源：`C:/FindX3_Backup/k73/f21-extract/{boot.img,dtbo.img}`（F.21 线刷包），
用 `tools/fdt.py` 解析 28 份 boot DTB 与 32 份 dtbo overlay（不含推测）。
用途：供隔壁 `docs/TODO.md` P2 摄像头 / NFC / 传感器 / 音频 / 基带 bringup 定位硬件，
实机 I2C 地址与供电仍需上板核对。

## 1. NFC — NXP SN100T（与 K40 同型号）
- `dtbo.img` 各 SKU `nfc_chipset`（`compatible = "oplus-nfc-chipset"`）均写
  `chipset-20061 = "SN100T"`（Find X3 20061 屏幕版本；另有 19065/20161/20351 等也是 SN100T）。
- `boot.img` pinctrl `/soc/pinctrl@f000000/nfc/` 给出主线 `nxp-nci-i2c` 所需的 GPIO：
  | 名称 | GPIO | Active / Suspend 配置 |
  |---|---|---|
  | `nfc_int_active` | tlmm **111** | drive2, bias-pull-up |
  | `nfc_enable_active` | tlmm **110** + **83** | drive2, bias-pull-up（suspend bias-disable） |
  | `nfc_clk_req_active` | tlmm **7** | drive2, bias-pull-up（suspend bias-disable） |
- 原厂未在主 DTB 暴露 `nxp,nxp-nci-i2c` 兼容节点（走 OPlus 私有驱动）；
  移植主线 `nxp-nci` + `nxp-nci_i2c` + `nci` 时需自建节点，I2C 总线/地址建议实机
  `i2cdetect` 核对（K40 同芯片为 i2c-0 @ 0x28，仅作参考，不可直接照搬）。

## 2. 指纹 — Goodix 光学屏下
- `dtbo.img` `goodix_fp`（`compatible = "goodix,goodix_fp"`，entry27 fragment@65）：
  `goodix,gpio_irq = <&tlmm 23 1>`（中断 GPIO 23 高有效）、
  `goodix,gpio_reset = <&tlmm 68 0>`、`ldo-config = <3300000 3300000 150000>`（3.3V / 150mA）。
  SKU 字符串 `goodix_optical_G3S` / `G5` / `G6` 等。

## 3. IMU / 传感器（内核字符串）
- `boot.img` 内核镜像含 `LSM6DSM`、`ICM20690`、`BMi...`、`STK...` 等传感器驱动字符串；
  原厂通过 Hexagon SSC/SLPI 接入，主 DTB 无标准 `iio` 节点。
  可参考 K40-fnOS V3.2.0 的 SLPI + `hexagonrpcd` + `iio-sensor-proxy` 路径，
  但 sensor 映射配置（`.json`/`ssc-*.conf`）需按 Find X3 实机重新抓取。

## 4. 摄像头
- `boot.img` DTB 有 6 个 CSIPHY：`ac6a000 / ac6c000 / ac6e000 / ac70000 / ac72000 / ac74000`
  （`qcom,csiphy-v1.2.1`）与 2 个 CCI：`ac4f000`、`ac50000`（`qcom,cci`）。
- `dtbo.img` 有 `qcom,cam-sensor0..6`、`qcom,camera-flash*` 等 OPlus 私有节点，
  但**四摄 sensor 型号不出现在 boot.img / dtbo.img 明文字符串中**（位于 vendor 内核模块 /
  独立 sensor 固件配置），需从 `vendor.img` 或实机 `media-ctl`/`v4l2` 探测确认。

## 5. 音频 / 基带 / Type-C（与 K40 同平台，可复用框架）
- 音频：`wcd938x_codec` + `wsa881x_0211..0214`（`dtbo.img`），
  `qcom,pm8150l@5/qcom,leds@d300` 为 `qcom,qpnp-flash-led-v2`；
  `goodix` 之外还有 `wcd938x_reset_active/sleep` pinctrl。
- 基带：`qcom,mdm0` / `qcom,ext-sdx55m`（SDX55M），与 K40 同平台。
- Type-C：`i2c@884000/fsa4480@42`（`qcom,fsa4480-i2c`，`fsa4480,hs-det-gpio = <&tlmm 11 0>`），
  `dtbo.img` entry27 `fragment@45` 补 `qcom,usbplug-cc-gpio = <&tlmm 65 0>`。

## 6. 对隔壁 P2 的建议顺序
1. 先做音频（WCD9380/WSA881x 同 K40）与基带（SDX55M 同 K40），复用 V3.2.0 框架风险最低；
2. NFC 已有 SN100T + 明确 GPIO（111/110/83/7），可试主线 `nxp-nci_i2c`；
3. 摄像头需先确认 sensor 型号/CCI 地址，暂不宜照搬 K40 四摄 DTS；
4. IMU 依赖 SLPI 配置，待基带/DSP 链路稳定后再接。
