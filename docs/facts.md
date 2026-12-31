# Find X3 硬件事实与资料索引（facts.md）

采集时间：2026-12-31。来源：adb 实测 + 仓库/源码核对。更新此文件时注明来源。

## 本机实测（adb）

- 设备：`90323b65`，product/model = **PEDM00**，device = **OP4E5D**，厂商 OPPO
- 板平台：kona；SoC：**SM8250**（骁龙 870，SM8250-AC）
- Android 13（TP1A.220905.001），ColorOS **V13.0.0**，指纹 `OPPO/PEDM00/OP4E5D:13/.../R.f294cf_1-1`
- `ro.boot.verifiedbootstate=orange`（BL 已解锁），`ro.boot.flash.locked=0`
- `ro.boot.project_name=20061`（官方源码中的项目号）
- 无 root：shell 用户，SELinux Enforcing；/dev/block/sde*、/proc/device-tree/soc、model 均不可读
- 内存 8GB（MemTotal ≈ 7.7G）
- 分区（by-name，A-only 无 A/B）：
  - boot → sde11；dtbo → sde19；vbmeta → sde18；recovery → sde26；abl → sde8
  - super → sda10（动态分区 system/vendor/product 等）；userdata → sda11
  - persist → sda2；modem → sde4；oplusreserve1-5 → sdf13-17；oplus_sec → sde27
  - modemst1/2 → sdf4/5；fsg/fsc → sdf6/7（modem NV）

## 屏幕（原厂面板 DTS 已定位并核对）

- 面板：**三星 S6E3HC3**，`dsi-panel-oplus20061-samsung-1440-3216-dsc-cmd`
  - 位置：oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250
    分支 `oppo/sm8250_s_12.1`
    `vendor/qcom/proprietary/devicetree-4.19/19805/dsi-panel-oplus20061-samsung-1440-3216-dsc-cmd.dtsi`
    （注意：文件放在 19805 目录但命名 oplus20061，即 Find X3 面板）
  - 属性：dsi_cmd_mode、24bpp、4-lane、burst_mode、DSC、
    reset-seq <1 10>,<0 5>,<1 10>、物理尺寸 71×157mm
- 主线无现成 S6E3HC3 驱动 → 阶段 4 需要自写 panel driver
  （参考 cph2207 的 panel-amb655x 集成与 omnipha #20 背光做法）

## Fingerprint（指纹）

- `vendor/oplus/secure/biometrics/fingerprints/bsp/prebuilt/project/20061/goodix_optical`
  → 汇顶**光学屏下指纹**（goodix optical），主线无驱动预期。

## omnipha 仓库关键事实

- defconfig：`arch/arm64/configs/omnipha_sm8250_defconfig`（clang/LLVM/LLD 23.x 构建）
- OPPO 参考板：`arch/arm64/boot/dts/qcom/sm8250-oppo-cph2207.dts`
  - USB-only bring-up：USB2 peripheral（HS PHY @0x88e3000，供电 pm8150 L5/L12/L2）
  - 内存保留/轨电压取自其原厂 DTB12/DTBO26 —— **Find X3 需要用自己的原厂 dtbo 重做**
- cph2207 实测（7.3.9）：fastboot boot 启动、Debian 13 rootfs 于 /dev/sda11、
  USB NCM gadget 18d1:d001 + SSH 172.16.42.1、Wi-Fi QCA6390/ath11k、
  GPU Adreno 650、面板 AMB655X、触摸 S6SY792、
  红：电池电量计/充电（PM8150B 节点缺失，#25）；未测：BT/modem/GNSS/NFC/音频/相机
- Find X3 的 Wi-Fi 芯片尚未确认（待查原厂 DTS wlan/bt 节点）

## 相关仓库索引

- omnipha/linux-qualcomm-sm8250 —— 主线内核树（本次底座）
- omnipha/ports —— 设备数据库（无 findx3 条目；有 oppo-cph2207）
- omnipha/images / builder / recipes —— 镜像定义与 pmbootstrap fork（Debian 目标用户态）
- oppo-source/android_kernel_oppo_sm8250（分支 oppo/sm8250_s_12.1）—— 官方 4.19 内核
- oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250 —— 官方 DT/模块
- roymecat/android_kernel_oppo_sm8250-findx3 —— 4.19 转载，含
  `arch/arm64/boot/dts/vendor/20061/`（提交 4aae898 "add support 20061"）
- MomoYuuki/android_device_oppo_findx3 —— LineageOS 设备树（可提取 blobs 清单/固件清单）

## 待确认（TODO）

- [ ] Find X3 原厂 DTB/DTBO 编号与内存保留（需 OTA 包或 root 导出 dtbo）
- [ ] Wi-Fi/BT 芯片型号
- [ ] 触摸 IC 型号（goodix/focaltech/synaptics？）
- [ ] 充电 IC（Find X3 是 65W 双电芯 SuperVOOC，原厂 oplus_charge 节点）
- [ ] 音频 codec（ Find X3 Neo 无参考；待查）
