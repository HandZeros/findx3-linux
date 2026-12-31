# Find X3（PEDM00）下行参数提取记录（2026-12-28）

来源（全部来自本机备份，不依赖网络）：
- `C://FindX3_Backup//partitions//boot.img` 的 dtb 段（14,168,714 B，含 28 个 FDT，`ro.boot.dtb_idx=9`）
- `C://FindX3_Backup//partitions//dtbo.img`（25,165,824 B，dt_table_header 28 项，**本机 `ro.boot.dtbo_idx=27`**）
- 设备属性：`C://FindX3_Backup//meta//device_info.txt`

工具：`tools/fdt.py`（纯 stdlib 的 FDT 解析/拼接读取器，Windows 侧无 dtc 时用来读 dtb/dtbo）；
提取物在 `src/downstream/`（已被 .gitignore 忽略，不进仓库）：`boot_dtb.bin`。

## 0. 关键身份（纠正之前的误判）

| 项 | 值 | 说明 |
|---|---|---|
| `ro.boot.prjname` / `prj_version` | **20061** | 项目号 20061；之前文档里写的 19065 是另一块 1440×3168 屏的项目 |
| `ro.boot.dtbo_idx` / `dtb_idx` | **27** / 9 | 启动时实际加载 dtbo entry 27 —— 里面同时带 19065 与 20061 面板，本机用 **20061** |
| 面板 | Samsung **S6E3HC3**，`oplus20061_samsung_1440_3216_dsc_cmd`，10bit（`ro.lcd.backlight.samsung_tenbit`）| 1440×3216；物理 70×156 mm；vout gpio tlmm 8、te-esd gpio tlmm 109、vddr-aod-en gpio tlmm 139 |
| `ro.boot.console` | `ttyMSM0` | 原厂走 UART0（原生串口） |
| `ro.boot.usbcontroller` | `a600000.dwc3` | USB1 = a600000（主 USB），与 kebab 的 usb_1 一致 |

> 注：`ro.boot.project_codename=instantnoodle` 是 bootloader 里的历史字符串（一加 8），与机型无关，勿据此判断。

## 1. reserved-memory（原厂 boot dtb `/reserved-memory`，35 个子节点）

已照抄进 `dts/sm8250-oppo-findx3.dts`（带 reg 的静态洞区）：

| 节点（原厂名） | 起始 | 大小 | no-map |
|---|---|---|---|
| hyp_region | 0x80000000 | 0x600000 | 有（与主线 hyp_mem 一致） |
| xbl_aop_region | 0x80700000 | 0x160000 | 有（主线 xbl_aop_mem 一致） |
| reserved-memory@80860000 (cmd-db) | 0x80860000 | 0x20000 | 有（主线 cmd_db 一致） |
| smem_region | 0x80900000 | 0x200000 | 有（主线 smem_mem 一致） |
| removed_region | 0x80b00000 | 0xcd00000 | 有 |
| pil_camera_region | 0x8dc00000 | 0x500000 | 有 |
| pil_wlan_fw_region | 0x8e100000 | 0x100000 | 有 |
| pil_ipa_fw_region | 0x8e200000 | 0x10000 | 有 |
| pil_ipa_gsi_region | 0x8e210000 | 0xa000 | 有 |
| pil_gpu_region | 0x8e21a000 | 0x2000 | 有 |
| pil_npu_region | 0x8e300000 | 0x500000 | 有 |
| pil_video_region | 0x8e800000 | 0x500000 | 有 |
| pil_cvp_region | 0x8ed00000 | 0x500000 | 有 |
| pil_cdsp_region | 0x8f200000 | 0x1400000 | 有 |
| pil_slpi_region | 0x90600000 | 0x1500000 | 有 |
| pil_adsp_region | 0x91b00000 | 0x2500000 | 有 |
| pil_spss_region | 0x94000000 | 0x100000 | 有 |
| cdsp_secure_heap | 0x94100000 | 0x4600000 | 有 |
| cont_splash_region | 0x9c000000 | 0x2300000 | **无**（splash fb 要映射） |
| disp_rdump_region | 0x9c000000 | 0x800000 | 无 |
| dfps_data_region | 0x9e300000 | 0x100000 | 无 |
| **ramoops@0xB0000000** | 0xb0000000 | 0x400000 | **无**（原厂自带！） |
| kboot_uboot_logmem | 0x9fe00000 | 0x200000 | 有 |

ramoops 属性（取自备份 boot.img dtb/dtbo，已写进 dts）：`record-size=0x40000`、`console-size=0x40000`、`ftrace-size=0x40000`、`pmsg-size=0x200000`、`ecc-size=0`。

> **2026-12-30 真机 live DT 复核：与上表一致，无需修正。** `/proc/device-tree/reserved-memory/ramoops@0xB0000000` 逐字节（大端）读出：`reg = 00 00 00 00 b0 00 00 00 | 00 00 00 00 00 40 00 00` → 地址 `0xb0000000`、大小 `0x400000`（**4 MiB**）；`record-size = 00 04 00 00` = `0x40000`、`console-size`/`ftrace-size` 同为 `0x40000`、`pmsg-size = 00 20 00 00` = `0x200000`、`ecc-size = 0`、`devinfo-size = 00 00 10 00` = `0x1000`，节点无 `no-map`。交叉验证：`/sys/module/ramoops/parameters/{mem_size,record_size,console_size,ftrace_size,pmsg_size,device_info_size}` = `4194304 / 262144 / 262144 / 262144 / 2097152 / 4096`，`/proc/boot_dmesg` 有 `ramoops: attached 0x400000@0xb0000000, ecc: 0/0`。`devinfo-size` 是 OPPO 下游扩展，主线 ramoops 不识别，不写进 dts。
>
> 更正记录：本文件曾写过"真机只有 16 KiB（`0x4000`）/`0x400`/`0x2000`/`devinfo=0x100000`"，那是用 `od -An -tx4` 在小端主机上读大端属性导致的字节序误判，**该结论作废**。

未写进 dts 的动态洞区（原厂也无固定 reg，运行时由驱动分配）：adsp_region、sdsp_region、cdsp_region、mem_dump_region、sp_region、user_contig_region、qseecom_region、qseecom_ta_region、secure_display_region、cnss_wlan_region、linux,cma、mailbox_region。

与 kebab 对比：kebab 的洞区**地址与本机完全一致**（同源），差别仅在 kebab 把 cont_splash 标了 no-map 且没有 ramoops/kboot_logmem/dfps。

## 2. 按键（overlay entry 27 `fragment@65/gpio_keys`）

| 键 | gpios | 说明 |
|---|---|---|
| vol_up | phandle 0x09（pm8150_gpios）+ pin 6 + ACTIVE_LOW(1) | code 0x73 = KEY_VOLUMEUP，debounce 15ms，wakeup |
| vol_down | 同 phandle + pin 7 + ACTIVE_LOW(1) | code 0x72 = KEY_VOLUMEDOWN |

与 kebab 的 `pm8150_gpios 6/7` 一致 → 初稿的 gpio-keys 不用改。电源键走 `&pon_pwrkey`。

## 3. Wi-Fi / 蓝牙（QCA6391；原厂 `qcom,cnss-qca6390@b0000000` + overlay `bt_qca6390`）

| 项 | 值 |
|---|---|
| wlan-en-gpio | tlmm **20**（overlay 里 `qca,wl-reset-gpio` 也是 20） |
| bt-en-gpio | tlmm **21**（`qca,bt-reset-gpio` = 21；`qca,bt-sw-ctrl-gpio` = 124） |
| vdd-wlan-aon | pm8150 s6 → kebab `vreg_s6a_0p95` |
| vdd-wlan-dig | pm8009 s2 → kebab `vreg_s2f_0p95` |
| vdd-wlan-io | pm8150 s4 → kebab `vreg_s4a_1p8`（固定 1.8V） |
| vdd-wlan-rfa1 | pm8150 s5 → kebab `vreg_s5a_1p9` |
| vdd-wlan-rfa2 | pm8150l(pm8150a) s8 → kebab `vreg_s8c_1p3` |
| wlan-ant-switch | pm8150l l5 → kebab `vreg_l5c_1p8` |

→ kebab 的 `qca639x` 供电与 GPIO **都吻合**，初稿保留即可；`qcom,bt-en-gpio` 在 cnss 节点也有，与 21 一致。

## 4. 触控（overlay entry 27 `fragment@66`）

| 节点 | 芯片 | i2c 地址 | IRQ / RST |
|---|---|---|---|
| `s6sy791_19065@48` | Samsung **S6SY791**（`sec-s6sy791`） | 0x48 | GPIO 39 / GPIO 38 |
| `synaptics20061@4B` | Synaptics **S3908**（`synaptics-s3908`） | 0x4B | GPIO 39 / GPIO 38 |

- 两者都声明支持项目 0x4e5d/0x4e5e(20061/20062)，按批次混用；**总线号待确认**（dtbo fragment 的 target phandle 在未合并的 overlay 里是 0xffffffff，需实机或板级 dts 才能定）。
- 供电：`vdd_2v8-supply`（2.88V，对应 l13a 3.0V 档）、`vcc_1v8-supply`；`irq-gpio`/`reset-gpio` 与 kebab 的 ts pinctrl（38/39）一致。

## 5. 充电 / 电量（overlay entry 27，B6 用）

| 节点 | 器件 |
|---|---|
| `mp2650-charger@5c`、`nu1619-charger@61`、`chgpump-charger@19` | 主/副充电泵（B6 再看要不要碰） |
| `qcom,smb1390@10` / `_slave@18`、`halo,hl6111r@25` | PMIC 侧充电泵/开关 |
| `bq27541-battery@55`、`da9313-divider@68` | 电量计 + 分压 |
| `aw8697_haptic@5A` | 线性马达（可不做） |

## 6. regulator 对照（原厂 dtb `/soc/rsc@18200000/rpmh-regulator-*` vs 初稿 kebab 值）

抽了 UFS/USB/Wi-Fi 相关档位（hex→V）：

| kebab 名 | kebab min/max | 原厂 min/max | 结论 |
|---|---|---|---|
| vreg_l2a_3p1 | 3.072 / 3.072 V | 0x2ee000 3.072 V | 一致（USB hsphy 3.3V） |
| vreg_l3a_0p9 | 928 / 932 mV | 0xe2900/0xe38a0 | 一致 |
| vreg_l5a_0p88 | 880 mV | 0xd6d80 | 一致 |
| vreg_l6a_1p2 | 1.2 V | 0x124f80 | 一致 |
| vreg_l9a_1p2 | 1.2 V | 0x124f80 | 一致 |
| vreg_l12a_1p8 | 1.8 V | 0x1b7740 | 一致 |
| vreg_l13a_ts_3p0 | 3.008 V | 0x2de600 | 一致（触控/面板 2.88V 档） |
| vreg_l14a_1p8 | 1.8–1.88 V | 0x192d50–0x1cafc0（1.65–1.88 V） | 区间略窄，可用 |
| vreg_l16a_2p7 | 2.704–2.96 V | 0x2e2480–0x326a40（3.024–3.304 V） | **不一致**，kebab 值偏低，等确认用途后再改 |
| vreg_l17a_3p0（UFS vcc） | 2.856–3.008 V | 0x261600–0x2de600（2.496–3.008 V） | max 一致，min 范围原厂更宽 |
| vreg_l18a_0p92 | 0.8–0.912 V | 0xc3500–0xe09c0（0.8–0.92 V） | 一致 |
| vreg_s2f_0p95 | 0.9–0.952 V | 0x7d000–0x10c8e0（0.512–1.1 V） | 区间被收窄，可用 |
| vreg_s5a_1p9 | 1.904–2.0 V | 0x1bd500–0x1f20c0（1.82–2.04 V） | 可用 |
| vreg_s6a_0p95 | 0.92–1.128 V | 0x927c0–0x113640（0.6–1.128 V） | max 一致 |
| vreg_s8c_1p3 | 1.352 V | 0x124f80–0x155cc0（1.2–1.4 V） | 可用 |

结论：**没有会挡 B3 上电的矛盾**；`l16a` 是唯一明显偏差，先记 TODO。

## 7. 仍缺 / 需实机确认

- RAM 容量（8/12GB）：`ro.boot.ddr_size` 不存在，先按 8GB 写
- 触控 i2c 总线号
- debug uart 是否引出（原厂 console=ttyMSM0，但板子是否只留测试点？）
- 面板 DSI/背光（B4 做）：S6E3HC3 1440×3216 DSC cmd mode，vout GPIO8，TE/ESD GPIO109，vddr-aod-en GPIO139
