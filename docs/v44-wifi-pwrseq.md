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
  `fetch_v44.py` 的 `HEAD` 需同步更新为新提交 SHA。

## 验证步骤

CI 产物装配为 `findx3-v44-wifi.img`（**同时替换 kernel 与新 DTB**，不再沿用 v38.dtb），
免 9008 经 fnOS SSH 刷 `/dev/sde26` 后检查：
1. `lspci -nn` 出现 `17cb:1101`；
2. `dmesg | grep -iE 'pwrseq|ath11k|qca6390'` 无 probe deferral / 固件加载错误；
3. `ip link` 出现 `wlan0`，`nmcli device wifi list` 可扫描。
