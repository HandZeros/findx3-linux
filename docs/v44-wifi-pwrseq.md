# v44：QCA6390 Wi-Fi 上电修复（2027-01-01）

## 现象与根因

设备 `/lib/firmware/ath11k/QCA6390/hw2.0/` 固件齐全（`amss.bin`、`board-2.bin`、`m3.bin`），
`CONFIG_ATH11K=y`、`CONFIG_ATH11K_PCI=y`、`CONFIG_QRTR_MHI=y`、`CONFIG_MHI_BUS=y` 均已生效，
但 `CONFIG_PCI_PWRCTRL_PWRSEQ` 实际被 omnipha 默认 `CONFIG_PCI_PWRCTRL_GENERIC=m` 拉成 `=m`（详见下文修正），
`lspci` 只见 PCIe0/1 Root Complex 与 SDX55，
无 `17cb:1101` QCA6390 端点，故无 `wlan0`。

两个缺失环节：
1. `CONFIG_POWER_SEQUENCING_QCOM_WCN=m`，而 CI 使用 `SKIP_MODULES=1`（只换 Image + DTB，
   不打包 modules），因此 `pwrseq-qcom-wcn` 从未加载，QCA6390 的 PMU 上电时序无人执行。
2. `device/sm8250-oppo-findx3.dts` 里 `qca639x: qca639x` 是占位节点
   （`compatible = "qcom,qca6390"`，`#power-domain-cells = <0>`，且 `wlan_en_active` 为 `output-low`），
   既无 `qcom,qca6390-pmu` 驱动绑定，也无 `pci17cb,1101` 的 pwrseq consumer 节点。

## 从 ColorOS F.21 线刷包提取的参考（用户要求优先核对原厂资产）

`C:\FindX3_Backup\firmware\findx3_9008_v13_F21.7z` → `boot.img` DTB
`/soc/qcom,cnss-qca6390@b0000000`（kona v2.1）解析结果：

| 原厂属性 | phandle 解析出的 PMIC 轨 | 电压配置 |
|---|---|---|
| `wlan-en-gpio` | `<&tlmm 20 0>` (active high) | — |
| `qcom,bt-en-gpio` | `<&tlmm 21 0>` (active high) | — |
| `pinctrl-0` | `cnss_wlan_en_active`：gpio20, drive 16, **output-high**, bias-pull-up | — |
| `pinctrl-1` | `cnss_wlan_en_sleep`：gpio20, drive 2, output-low, bias-pull-down | — |
| `vdd-wlan-aon-supply` | `regulator-pm8150-s6` | 0.95 V |
| `vdd-wlan-dig-supply` | `regulator-pm8009-s2` | 0.95 V → 0.94 V |
| `vdd-wlan-io-supply` | `regulator-pm8150-s4` | 1.8 V |
| `vdd-wlan-rfa1-supply` | `regulator-pm8150-s5` | 1.9 V |
| `vdd-wlan-rfa2-supply` | `regulator-pm8150a-s8` | 0.9 V |
| `wlan-ant-switch-supply` | `regulator-pm8150a-l5` | 1.8 V |
| `qcom,cmd_db_name` | `smpf2` | — |

`dtbo.img` 的 `bt_qca6390`（`qca,qca6390`）另给出 `qca,wl-reset-gpio = tlmm 20`、
`qca,bt-reset-gpio = tlmm 21`，与下行 CNSS 节点一致。
线刷包无独立 `.ko`（原厂 `CONFIG_CNSS2=y` 内建于 boot.img 内核），但原厂 DTB 的
**供电轨映射与 GPIO 极性**正是主线 pwrseq 需要的精确依据。

同平台模板：`C:\FindX3_Backup\k40fnos\dl\ksrc\arch\arm64\boot\dts\qcom\sm8250-xiaomi-alioth.dts`
（`qca6390-pmu` 节点 + `&pcieport0 { wifi@0 { compatible = "pci17cb,1101"; ... } }`）。

## 主线 7.3.9 已具备的组件（无需回移驱动）

omnipha/linux-qualcomm-sm8250 @ `5d069c44` 自带：
- `drivers/power/sequencing/pwrseq-qcom-wcn.c`（`of_match`: `qcom,qca6390-pmu`，
  8 路 `vddio/vddaon/vddpmu/vddrfa0p95/vddrfa1p3/vddrfa1p9/vddpcie1p3/vddpcie1p9`，
  `wlan-enable-gpios`、`bt-enable-gpios`，`pwup_delay=60ms`、`gpio_enable_delay=100ms`）
- `drivers/pci/pwrctrl/pci-pwrctrl-pwrseq.c`（`of_match`: `pci17cb,1101`，
  `validate_device` 检查 `vddaon-supply`，`devm_pwrseq_get(dev, "wlan")`）
- `drivers/net/wireless/ath/ath11k/pci.c`（`QCA6390_DEVICE_ID = 0x1101`，固件目录
  `ath11k/QCA6390/hw2.0/*`）

此前 TODO 中「omnipha 7.3.9 缺 `drivers/power/sequencing/`」的判断有误，实际只是配置
`=m` 且未打包模块。

## 本次改动（commit `5fcea0e`）

- `kernel-configs/findx3_defconfig`：
  `CONFIG_POWER_SEQUENCING=y`、`CONFIG_POWER_SEQUENCING_QCOM_WCN=y`，
  并显式固定 `CONFIG_QRTR=y`、`CONFIG_QRTR_MHI=y`、`CONFIG_MHI_BUS=y`。
- `device/sm8250-oppo-findx3.dts`：
  - `qca639x` → `qca6390_pmu: qca6390-pmu`，按原厂 F.21 映射 8 路 `vdd*-supply`，
    加 `wlan-enable-gpios = <&tlmm 20 GPIO_ACTIVE_HIGH>`、
    `bt-enable-gpios = <&tlmm 21 GPIO_ACTIVE_HIGH>` 与 `regulators { ldo0..ldo9 }`；
  - `wlan_en_active` pinctrl 改 `output-high`（对齐原厂 `cnss_wlan_en_active`）；
  - 删 `&pcie0_phy` 的 `power-domains = <&qca639x>`（pwrseq PMU 非 genpd）；
  - 新增 `&pcieport0 { wifi@0 { compatible = "pci17cb,1101"; ... } }` 9 路 PMU 输出 supply；
  - `&uart6 bluetooth` 改用 PMU 输出 supply，去掉 `power-domains = <&qca639x>`。
- `.github/workflows/build.yml`：DTB 校验 `qcom,qca6390-pmu` + `pci17cb,1101`；
  Image 校验 `CONFIG_POWER_SEQUENCING_QCOM_WCN=y` 与 `pwrseq-qcom-wcn.o`。

## 23:05 追加修正：PCI pwrseq consumer 必须内建（CI #22 已拦下）

omnipha 7.3.9 `arch/arm64/configs/defconfig` 中 `CONFIG_PCI_PWRCTRL_GENERIC=m`，
它 `select PCI_PWRCTRL_PWRSEQ` + `select PCI_PWRCTRL`（均为无 prompt 的隐藏 tristate），
因此 `findx3_defconfig` 未覆盖时 `CONFIG_PCI_PWRCTRL_PWRSEQ=m`，
`drivers/pci/pwrctrl/pci-pwrctrl-pwrseq.o` 只会编成模块；而 CI 设 `SKIP_MODULES=1`
只替换 Image + DTB，模块不会进 rootfs。结果 `&pcieport0 { wifi@0 { compatible = "pci17cb,1101"; } }`
虽有 DTS 节点，却没有驱动在 PCI 端点 probe 前调用 `pwrseq_power_on("wlan")`，QCA6390 仍不会上电。

修正（commit 紧随 `5fcea0e`）：
- `kernel-configs/findx3_defconfig` 追加 `CONFIG_PCI_PWRCTRL=y`、
  `CONFIG_PCI_PWRCTRL_PWRSEQ=y`、`CONFIG_PCI_PWRCTRL_GENERIC=y`；
- CI 校验追加 `CONFIG_PCI_PWRCTRL_PWRSEQ=y` 与
  `test -f "$KD/drivers/pci/pwrctrl/pci-pwrctrl-pwrseq.o"`；
- 已取消基于 `5fcea0e` 的 CI #22（`53155293915`），避免产出无效 v44 镜像或并发占 runner。
  `fetch_v44.py` 的 `HEAD` 同步更新为 `34a4633`。

## 23:25 v44 镜像装配：必须用 187-stub DTB，不能用 CI 源码 DTB

CI #23（`53156146606`，head `34a4633`）16m 全绿，Image-v44 `63,158,784 B`
（`dbb37a6163d92f157c364890b11adf03c8dabc58888ec5a6236f396a0a495638`）。
但直接拿 CI 产物 `sm8250-oppo-findx3.dtb`（171,910 B，614 符号）做 ABL overlay dry-run 发现：
stock `dtbo.img` entry27 需要 187 个 `__fixups__` label，CI 源码 DTB **缺 174 个**
（主线 label 命名与 ColorOS 原厂不同），ABL 套 overlay 会大面积失败，屏幕/触控都会挂。

因此新增 `tools/merge_wifi_dtb.py`：以实机已验证的 `v38.dtb`（187/187 fixup、195 符号、
B4 显示 + B5 触控）为基底，从 CI 主线 DTB 读取 `qca6390-pmu`（含 10 路 ldo）、
`pci17cb,1101` `wifi@0`、`wlan_en_active`（`output-high`）、`uart6 bluetooth` 的真值属性，
重映射 phandle 后合并（新分配 65738–65748，移除占位 `/qca639x` 与两处 `power-domains`），
保持 `/__symbols__` 195 项、显示/触控链路逐字节不变。

- `v44.dtb`：`146,992 B`，1239 节点、474 phandle、195 符号，**187/187 fixup、缺失 0**，
  sha256 `d65e4fbb032f22c266b0468aa297b55fe4b64c5051b558167e33c8b08e21bf18`。
- 顺带修复 `tools/overlay-dryrun.sh` 对 Find X3 原厂 `dtbo.img` 的解析：
  大端表头 4B magic `0xd7b7ab1e`，条目为 `(size, offset)` 而非 `(offset, size)`。
- 最终镜像 `C:/FindX3_Backup/k73/v35-display/findx3-v44-wifi.img`：
  `85,917,696 B`，sha256 `a7e8a7094e7645715226f344ea4c0e4ee917a2e448477b86c4044e327bdd7d06`
  （header os_version@44 对齐 v39）= `findx3-v39-touch.img` 基底 + CI #23 Image + `v44.dtb`。
  **离线装配，未刷写**；`fetch_v44.py` 已同步改为先合并再装配，避免覆盖成源码 DTB 版本。

## 验证步骤

CI 产物装配为 `findx3-v44-wifi.img`（**同时替换 kernel 与新 DTB**，不再沿用 v38.dtb），
免 9008 经 fnOS SSH 刷 `/dev/sde26` 后检查：
1. `lspci -nn` 出现 `17cb:1101`；
2. `dmesg | grep -iE 'pwrseq|ath11k|qca6390'` 无 probe deferral / 固件加载错误；
3. `ip link` 出现 `wlan0`，`nmcli device wifi list` 可扫描。

## 实机调试结果（v45 / v46，Wi-Fi 已可用）

`a7e8a709` 经 9008 刷入后不再跳 logo、fnOS 正常启动，但 `lspci` 无 `17cb:1101`。
逐层解除两个 probe 阻塞（commit `113f124`）：

1. **v45（供电）**：`qcom-rpmh-regulator 18200000.rsc:regulators-0: smps2: could not find
   RPMh address for resource smpf2`。`/sys/kernel/debug/cmd-db` 只有 `smpa* / smpc* / ldoa* / ldoc*`，
   **无 `smpf2`**（Find X3 无 PMIC-f 的 RPMh 资源），故 `vddpmu-supply = <&vreg_s2f_0p95>`
   永远无法注册，导致 `qca6390-pmu` deferred probe。
   改为 `&vreg_s6a_0p95`（0.95V，pm8150-s6，已注册为 `regulator.33`）。
   `v45.dtb` sha256 `6e254b3c935b43fb9c9f4ba5ba610500f7f1808aad8c5db43edf9217b06a1019`，
   镜像 `b616f3169bd5a199…` 经 SSH 刷 `/dev/sde26` 校验通过。
2. **v46（GPIO21）**：`platform qca6390-pmu: deferred probe pending:
   pwrseq-qcom_wcn: Failed to get the Bluetooth enable GPIO`。
   `/sys/kernel/debug/pinctrl/f100000.pinctrl/pinmux-pins` 显示 `pin 21 (GPIO_21): GPIO f100000.pinctrl:567`
   已被占用；扫 DTB 发现 `&uart6/bluetooth` 的 `enable-gpios = <&tlmm 21 0>` 与
   `qca6390-pmu/bt-enable-gpios` 争抢同一 GPIO。
   删除 BT 节点的 `enable-gpios`（保留 pinctrl 与 PMU ldo supply），由 pwrseq 独占 tlmm21。
   `v46.dtb` sha256 `c1626b7ac1cc47b472528a2c61c3e157a486d5f498dd2f54589b85146ef68a8b`，
   195 符号 / 187 fixup / 显示触控属性逐项不变。
   镜像 `findx3-v46-wifi.img` sha256 `c70e82edc5098ccd84b8ea56b956aadaeabc2db54fe15099931fd633a554a555`。

实测：
- `lspci -nn`：`0000:01:00.0 Network controller [0280]: Qualcomm Technologies, Inc QCA6390 Wireless Network Adapter [17cb:1101] (rev 01)`
- `dmesg`：`ath11k_pci 0000:01:00.0: qca6390 hw2.0`、`mhi mhi1: Loaded firmware ath11k/QCA6390/hw2.0/amss.bin (3628672 bytes)`、
  `ath11k_pci 0000:01:00.0 wlp1s0: renamed from wlan0`；无 QCA6390 相关 deferred probe。
- `nmcli -t -f DEVICE,TYPE,STATE device`：`wlp1s0:wifi:disconnected`、`p2p-dev-wlp1s0:wifi-p2p:disconnected`。
- `nmcli device wifi list ifname wlp1s0` 扫到 `H&W_2.4G`（signal 89）、`H&W`（signal 75）及隐藏 SSID。

## v47：蓝牙打通（BT/HCIUART/QCA/HIDP/LE 内建 + BDADDR 自动配置）

- **内核**：`findx3_defconfig` 将 `CONFIG_BT` / `BT_HCIUART` / `BT_HCIUART_QCA` /
  `BT_HIDP` / `BT_LE` 由 `=m` 改为 `=y`（CI 只换 Image 不打包模块，原先从未加载）。
  CI 断言修正为 `drivers/bluetooth/hci_ldisc.o` 与 `hci_qca.o`（KC 7.3.9 直接编译在
  `drivers/bluetooth/` 下，无 `hci_uart/` 子目录），run `53165770381` 成功。
- **DTB**：沿用实机验证的 `v46.dtb`（187/187 fixup、195 符号），无需改动；主线
  `hci_qca.c` 对 `qcom,qca6390-bt` 走 `devm_pwrseq_get("bluetooth")`，正好复用
  v46 中由 `qca6390-pmu` 独占的 tlmm21。
- **镜像**：`findx3-v47-bt.img` sha256 `64dfec144bc279ddf0344e0aee1f17c46562b555308cb334ad32f33117fc750e`，
  经 SSH 刷 `/dev/sde26` 回读校验通过。
- **用户态**：apt 安装 `bluez`（5.66-1+deb12u3），移走 rootfs 中旧版
  `bluetooth.ko.zst` / `hci_uart.ko.zst` 避免 `duplicate symbol __hci_cmd_send`。
- **关键坑**：固件加载成功后 `hci0` 仍是 `Unconfigured controller`，
  `btmgmt config` 报 `missing options: public-address`（F.21 线刷包 `bluetooth.img`
  与 `persist.img` 为通用镜像，无本机唯一 BDADDR），BlueZ 因此拒绝接管。
  安装 `/usr/local/bin/findx3-bt-addr.sh` + `findx3-bt-addr.service`，从设备 Wi-Fi MAC
  `00:03:7f:12:a3:a3` 派生本地管理地址 `02:03:7F:12:A3:A3`，开机执行
  `btmgmt --index 0 public-addr` → `power on` → 重启 `bluetooth.service`。
- **实测**：重启后 `bluetoothctl show` 显示 `Controller 02:03:7F:12:A3:A3 (public)`、
  `Powered: yes`、`hci0` 为主控制器；`bluetoothctl scan on` 扫到 12 台设备（含
  `DESKTOP-LVUFF4E`、midea 等）；`dmesg` 加载 `qca/htbtfw20.tlv` + `qca/htnv20.bin`，
  `QCA setup on UART is completed`。Wi-Fi 同步自动连接，双 SSH 通道（usb0 + wlp1s0）可用。

## v48 → v49：USB OTG / Host 角色切换打通（DTB-only）

- **F.21 线刷包参考**：`boot.img` DTB `/soc/ssusb@a600000/dwc3@a600000` 为
  `dr_mode="drd"`、`maximum-speed="super-speed-plus"`、`usb-phy=<&hsphy &ssphy>`；
  `i2c@884000/fsa4480@42` 提供 `fsa4480,hs-det-gpio`。同平台 K40-fnOS V3.2.0
  选择 `dr_mode="peripheral"` + `high-speed` + 仅 HS PHY（不走 USB3 SS PHY）。
- **v48（`dr_mode="otg"` + `role-switch-default-mode="peripheral"`）**：内核报
  `dwc3 a600000.usb: Configuration mismatch. dr_mode forced to gadget`，角色切换未注册。
  查 K40 同源 KC 7.3.9 `drivers/usb/dwc3/core.c:96` 与 `drd.c:550`：必须显式带
  `usb-role-switch;` 布尔属性，否则 `dr_mode=OTG` 被强制回退 gadget。
- **v49（补 `usb-role-switch;`）**：`v49.dtb` `9f40b0a8fb78a525df9ce1059a9eb0edb9a2e0ec773621a03221f0645519918a`
  （`tools/patch_usb_otg_dtb.py` 可从 v46.dtb 逐字节复现，195 符号、其余属性全部不变），
  实机镜像 `findx3-v49-otg.img` `be0351d66356ef5e2192cdaa9edd561b62c21b564b4a4dc18c2c1f9c6d3fea34`。
  - 默认 `role=device`，`/sys/class/usb_role/a600000.usb-role-switch` 出现，gadget/RNDIS SSH 保住。
  - 经 Wi-Fi SSH（`192.168.2.125`）写 `host`：`xhci-hcd xhci-hcd.0.auto` 注册 usb1/usb2
    （`Host supports USB 3.1 Enhanced SuperSpeed`），`/sys/bus/usb/devices/` 出现
    `usb1`、`usb2` 及 root hub；写回 `device` 后 UDC 与 `usb0` 恢复，双 SSH 通道正常。
  - 新增 `/usr/local/bin/findx3-usb-role.sh {host|device|show}`。
- **待实测**：host 模式下 VBUS 供电（原厂 `qcom,typec@1500` 在 smb5 下，主线
  `qcom,pm8150b-typec` 仍 disabled；需用户插 U 盘/键鼠后确认是否要启用 Type-C/PD
  与 VBUS supply 的 v50）。
- **命名说明**：本 v49 是实机 USB OTG 版，与隔壁 `docs/v49-display-candidate.md`
  的显示侧候选补丁编号独立；实机 v47/v48/v49 镜像为 `os_version@44=0` 版，
  功能实测正常（隔壁工具已修复该 header 漂移，后续镜像以对齐版为基底）。

## v50：显示 idle_pc 修复 + Venus 内建（固件待补）

- CI `53172686392`（head `3717681`）全绿：`scripts/inject-display.sh` 将
  `drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c` 中 `dpu_enc->idle_pc_supported`
  固定为 `false`（禁用 S6E3HC3 cmd-mode 58ms idle power collapse，P0 #3 根因），
  `CONFIG_VIDEO_QCOM_VENUS=y`（KC 7.3.9 目标文件为 `venus/core.o`，不是 `venus-core.o`）。
- `findx3-v50-venus-display.img` `f60c5342e2e42556b300123b7f28beb5a19955a1d7546a829ee3938df8e32210`
  = `Image-v50` `db8f7590…` + `v49.dtb` `9f40b0a8…`，经 SSH 刷 `/dev/sde26` 校验通过。
- **显示侧**：启动后 `bl_power=0`、`brightness=2047`，Wi-Fi/蓝牙/USB OTG
  默认 `device` 全部保持正常。`idle_pc_supported = false` 解决的是静止 58ms
  关 DSI/背光资源的偶发黑屏根因（需长时间观察确认）；`dsi_err_worker: status=4`
  仍每 ~8.7s 出现，属 `dsi_fifo_status()` CMD_DMA_FIFO 水位提示（0x100/0x200），
  不触发 `dsi_sw_reset`、不影响画面（短时 uptime 下计数为 0 曾造成误判）。
- **Venus 固件待补**：`qcom-venus aa00000.video-codec` probe 到
  `Direct firmware load for postmarketos/venus.mbn failed with error -2`（0.59s 时
  rootfs 未就绪），手工 unbind/bind 后固件可读但 `qcom_mdt_load` 返回 `-22`
  （`fail to load video firmware`）；试过 `qcom/vpu/` 下 6 个 SM8250 候选 ELF 均相同。
  DTS 保留内存 `/reserved-memory/memory@8e800000` 为 `0x500000`（5MB），
  `vpu20_p4.mbn` ELF span `0x4ff020`（≈5MB），MBN/PAS hash 校验未通过。
  本机原厂 `vendor`/`system` 分区已被 fnOS 替换，需后续获取原厂 MBN 格式 `venus.mbn`
  或适配 `qcom_mdt_load` 的固件格式；`/lib/firmware/postmarketos/venus.mbn` 已软链至
  `../qcom/vpu/vpu20_p4.mbn` 备用。`sync_state() pending due to aa00000.video-codec`
  会阻止 suspend，桌面常亮场景无影响。

## v50 Venus 固件闭环（实机打通，2027-01-02 11:48–12:00）

- **固件来源**：F.21 线刷包 `modem.img`（FAT16 `image/`）提取的 Find X3 原厂分段 MDT
  固件 13 文件（`venus.mbn` + `venus.b00..b10,b19`），就绪于
  `C:/FindX3_Backup/firmware/device_firmware/venus-staging/`（commit `fbc2db1`）。
  `mdt_loader.c:84` 把 `fw_name` 末 3 字符替换为 `b%02d`，故按 DTS
  `firmware-name = "postmarketos/venus.mbn"` 整组放入 `/lib/firmware/postmarketos/`。
  通过 `C:/FindX3_Backup/k73/deploy_venus.py`（paramiko SFTP + 逐文件 SHA256 校验）上板。
- **旧模块冲突**：与蓝牙同理，rootfs 残留 `drivers/media/platform/qcom/venus/*.ko.zst`、
  `videobuf2/*.ko.zst`、`v4l2-mem2mem.ko.zst`、`cec.ko.zst`，造成
  `videobuf2_common: exports duplicate symbol __SCK__tp_func_vb2_buf_done` 与
  `cec: exports duplicate symbol cec_allocate_adapter`；全部移至 `/root/media-modules-bak/`、
  `depmod -a`，并删除 `/etc/modules-load.d/k40-venus.conf`（K40 遗留模块加载项）。
- **开机时序**：`qcom-venus` 在 0.65s probe，早于 rootfs 挂载，仍报一次 `-2/-22`；
  新增 `/usr/local/bin/findx3-venus-rebind.sh` + `findx3-venus-rebind.service`
  （`After=local-fs.target` / `WantedBy=local-fs.target`，检查 `/sys/bus/platform/devices/aa00000.video-codec`
  而非 driver 目录链接），开机 rebind 一次即加载分段固件。
- **实测**：重启后服务 `active`，`/dev/video0 = qcom-venus-encoder`、
  `/dev/video1 = qcom-venus-decoder` 自动出现；`ffmpeg -pix_fmt nv12 -c:v h264_v4l2m2m`
  26 帧 19.7× 实时、`hevc_v4l2m2m` 26 帧均成功（硬件对齐 384×256）。
  `mediasrv` 自带 `libavcodec.so.62` 含 `h264_v4l2m2m_encoder` /
  `hevc_v4l2m2m_encoder`，fnOS 媒体服务可直接用 Venus 硬件转码。
  `arm-smmu 15000000.iommu: Unhandled context fault ... cb=8` 每次 probe/bind 出现 1 次，
  不影响编码，属初始化阶段 benign 提示。

### 启动链顺带修复（同轮，2027-01-02 12:00–12:08）

- **`/` 属主修复**：fnOS rootfs 继承的 `/` 属主为 `1001:Users`，导致 `systemd-tmpfiles`
  报 `Detected unsafe path transition / (owned by 1001) → /var /run (owned by root)` 并跳过
  创建 `/run/nut`、`/var/log/unbound-dnsconfd` 等目录，`unbound-dnsconfd.service` 反复
  `status=73/CANTCREAT`。执行 `sudo chown root:root /` + `systemd-tmpfiles --create` 修复。
- **禁用 K40 遗留 UPS 驱动**：`nut-driver@k40ups.service` 找不到 `/run/nut/k40ups.dev`
  持续 auto-restart，把 `multi-user.target`（连带 `mediasrv`、Web :5666、桌面、Wi-Fi）
  全堵在 `start waiting`。`systemctl stop/disable nut-driver@k40ups.service` 后启动链放行。
- 重启后全功能复核：`QCA6390 [17cb:1101]` + `wlp1s0` 自动连 `H&W`（192.168.2.174）、
  `hci0` `02:03:7F:12:A3:A3 Powered: yes`、`/dev/video0/1` 自动就绪、
  `ffmpeg -pix_fmt nv12 -c:v h264_v4l2m2m` 编码成功、Web :5666 = 200。

## QNN / FastRPC / DSP 三核打通（2027-01-02 12:08–12:14）

- **固件来源**：同一批 F.21 `modem.img` 提取资产 `C:/FindX3_Backup/firmware/device_firmware/jsn/`
  中有 54 个原生分段 MDT 文件：`{adsp,cdsp,slpi}.mdt` + `.bNN`。
  按 `mdt_loader.c:84` 规则把 `*.mdt` 命名为 `*.mbn` 与 `*.bNN` 一起放入
  `/lib/firmware/postmarketos/`（替换原先指向 linux-firmware 通用 ELF 的软链，
  该 ELF 在 `qcom_q6v5_pas` 报 `-22`）。部署脚本 `C:/FindX3_Backup/k73/deploy_dsp.py`，
  54 文件逐项 SHA256 校验通过。
- **开机时序**：0.67s 首次 probe 早于 rootfs 挂载报 `-2`；新增
  `/usr/local/bin/findx3-dsp-start.sh` + `findx3-dsp-start.service`
  （`After=local-fs.target` / `WantedBy=local-fs.target`），依次拉起
  `remoteproc0=slpi`、`remoteproc1=cdsp`、`remoteproc2=adsp`。
- **实测**：重启后三核全部 `running`，`/dev/fastrpc-{adsp,cdsp,sdsp}` 出现，
  `qcom,apr` 注册 `aprsvc:service:4:3/4/7/8`，`k40-cdsp.service` 与
  `k40-qnn-face.service` active，`k40-qnn-classify.service` activating。
  Wi-Fi / BT / Venus / 显示 / 触控全部保持正常。
