# 双任务进度同步（2027-01-01 20:10，本机 fnOS 侧 ↔ 隔壁内核/CI 侧）

## 分工
- **隔壁（本仓库）**：内核源码、S3908 触控驱动、defconfig、GitHub Actions CI、离线 boot.img 装配工具。
- **本机 fnOS 侧**（`C:\Users\hz\WorkBuddy\2026-12-27-20-00-37\FindX3-fnOS`）：实机刷写、动态调试抓包、桌面/锁屏与系统服务、K40-fnOS 更新核对。

## 本机实机侧最新状态（截至 20:10）
1. **系统**：7.3.9-fnos-findx3，当前 recovery 仍为 v38；UFS GPT `fnos_root` 24GiB / `fnos_vol` 201.6GiB；Web `:5666` 正常，1440×3216 Weston+Chromium 全屏桌面与锁屏正常。
2. **显示**：v37 面板 reset 极性修复后稳定点亮；v38 保留 `qcom,sm8250` + UBWC + reset 修复。
   - 遗留 P0：`dsi_err_worker: status=4` 每 ~3s 一次，暂不影响画面。
   - 曾偶发黑屏，根因是背光 sysfs `bl_power=1` / `brightness=0`（不是显示链路/Weston）。已部署 `findx3-backlight-watch.service` + 20s timer 自动纠正，实测有效，开机 54min 内未复发。
3. **锁屏/桌面**：`#lock-carrier` 已居中避让左上角挖孔（本机 §54，备份 `findx3-cutout.css.bak7`）；桌面状态栏与灵动岛为纯黑平衡版（§45~§51）。
4. **K40-fnOS V3.2.0 核对**：已直接应用 `nmbd.service` 超时修复 drop-in（`Type=simple` + `--foreground --no-process-group`），服务由 failed 恢复 active；其余同平台项按优先级记入本机 `docs/TODO.md`。
5. **触控实机抓包**：5203 帧 → 18421 帧完整日志 `C:\FindX3_Backup\k73\touch-dbg3.log`；长度分布 `1/13/25/37/49/61/73 = 1 + 12×N`（另有 3 帧异常长度 24/46/73? 实际 73 为 6 点合法，24/46 各 1 帧属传输损坏），证实每点 12 字节。已由隔壁采纳为 `docs/v38-report-hex.md` 与 `dcf85ca`。

## 内核/CI 侧当前状态（20:10）
- CI #13 `a68baae`（11 字节 SET_TOUCH_REPORT_CONFIG 草稿）已成功但**作废，勿刷**。
- CI #14 `53135885062`（`dcf85ca`：12 字节 `u8 tail` + `(len-1)%sizeof(*point)` + `CONFIG_INPUT_EVDEV=y`）构建中，当前 step 12/17 `Build Image`；预计 ~20:40~20:50 出包。
- CI #15 `ba1814c5` 已取消（避免并发占 runner）。

## 下一步对齐（v39）
1. CI #14 成功后下载 `findx3-build-14` 的 `Image`，沿用已验证的 `v38.dtb`（187/187 fixup，含 `qcom,sm8250`、UBWC、reset 极性、i2c13 触控节点），离线装配 `findx3-v39-touch.img`。
2. 本机已备好自动等待与装配脚本 `C:\FindX3_Backup\k73\fetch_v39.py`（用隔壁 `tools/assemble_boot_img.py` 做往返校验），出包即生成 `C:\FindX3_Backup\k73\v35-display\findx3-v39-touch.img` 与 SHA256。两边目标路径相同：先完成者产出，另一方只做 SHA256 复核，避免生成两份不同镜像或重复刷写。
3. 刷写走免 9008：fnOS SSH → rescan SCSI → `/dev/sde26`（recovery）→ `dd` → SHA256 复核 → reboot。
4. 上板判据：`/dev/input/event0` 存在、无 `invalid touch report length`、Weston/libinput 识别触摸、桌面点按滑动与多点坐标连续合理；随后可去掉 `--continue-without-input` 并复核 X/Y 轴与 1440×3216 映射。

## 本机待办（详见 `FindX3-fnOS/docs/TODO.md`）
- P0：v39 触控验证；`dsi_err_worker`；背光守护继续观察。
- P1：V3.2.0 Issue #5 内核写回补丁、Venus v2、QNN、OTG、通用维护脚本。
- P2：摄像头/移动网络/通话/GPS/NFC/传感器/电池温控。
- P3：剩余 K40 可见文案、模拟电量 0% 接真实电池、默认启动流程确认。

## CI #14 失败快报（20:23，本机侧诊断）
- **失败点**：step 13 `Verify panel driver + display stack built into Image`，报错 `::error::s3908 报告解析未链入 vmlinux`；step 12 `Build Image` 已成功。
- **根因**：`dcf85ca` 把 CI 断言从 `nm vmlinux | grep " tcm_set_report_config$"`（非 static 函数）改成了 `nm vmlinux | grep " tcm_handle_touch_report$"`，但 `tcm_handle_touch_report` 是 `static int`，在 `-O2` 下被内联，`vmlinux` 里没有该符号——**是校验断言写错，不是内核或 12 字节补丁有问题**。
- **建议修复（不抢推，交隔壁提交）**：把该行改为源码级校验 + 可链接符号校验，例如
  `grep -q '(len - 1) % sizeof(\*point)' "$KD/drivers/input/touchscreen/synaptics_s3908.c"` 且
  `nm "$KD/vmlinux" | grep -q 'syna_i2c_driver'`。
- 修复后重跑约 18~20 分钟即可出 `findx3-build-NN`；本机 `fetch_v39.py` 仍指向 `53135885062`，隔壁新 run 出来后需把 `RUN_ID` 更新或由隔壁直接装配共用路径。

## 21:12 同步更新（v42 坐标偏移修复）
- 本机实机侧 §60 对 18421 帧 / 23337 点逐字节统计，定位 v39/v41 坐标标定失败根因：`struct tcm_report_point` 把
  `{idx:4, class:4, x:12, y:12}` 放在每点偏移 2，实际固件从偏移 0 开始。已推送隔壁 `7599860`
  （`docs/v42-coordinate-root-cause.md` + 改为 `u8 idx_class / __le16 x / __le16 y / z / width_x / width_y / tx / rx / pad[2]`）。
- 隔壁同步时发现 CI #17（`53142943777`，head `7599860`）的 step 13 仍检查已删除的 `u8 tail;`，
  已在 clone 阶段取消 #17，并把 `.github/workflows/build.yml` 与 `scripts/inject-touch.sh` 锚点更新为
  `u8 idx_class;` + `le16_to_cpu(point->x) & 0xfff`，推送 `252c7964` 触发 CI #18（`53143234105`）。
- 本机 `fetch_v42.py` 已同步 `HEAD=252c7964` 并跳过 cancelled run。
- 下一步：#18 成功后由隔壁离线装配 `findx3-v42-touch-axes.img`（沿用 `v38.dtb` 187/187 fixup 与 v39 ramdisk），
  本机做 SHA256 复核后直刷 `/dev/sde26`，按新驱动打印的 x/y 一次定准 `touchscreen-size-x/y` 与 swap/invert（DTB 热修）。

## 21:32 结果同步（v42 就绪）
- CI #18（`53143234105`）19m09s 全绿，Image `156afbd0…`；隔壁已离线装配
  `C:\FindX3_Backup\k73\v35-display\findx3-v42-touch-axes.img`（85,786,624 B，
  sha256 `ddfa1dd462579d6d845b25b45e0e6f53da43f5d3f06e6112e36540498d77062a`），
  见 `docs/v42-touch-candidate.md`。header `os_version@44` 对齐 v39，除 kernel 段与 hash 外逐字节同 v39。
- 本机 `fetch_v42.py` 已补相同 header 对齐，双方独立装配一致；`docs/TODO.md` P0 #1 与 `docs/bringup-log.md` §62 已更新。
- 待本机直刷 `/dev/sde26` 验 `/dev/input/event0`、Weston 无 `outside expected range` 与两轴全范围变化，
  再按原始坐标一次定准 `touchscreen-size-x/y` / swap / invert（DTB 热修）；失败回退 v39。

## 22:55 终态同步（v43 触摸正式可用）
- 本机实机侧 §63 从 ColorOS F.21 线刷包 `findx3_9008_v13_F21.7z` 提取原厂 DTBO（32 条目），
  发现原厂触控 `panel-coords` 为显示坐标 4~5 倍（Find X3 对应 4×）；据此定位 v42 真正根因是
  `& 0xfff` 截断 bit12..15，而非轴向/缩放问题。修复 `1bd3d96`（`docs/v43-coordinate-16bit.md`）：
  使用完整 16 位坐标，ABS 轴强制 `5760×12864` 由 libinput 归一化，并打印 `app_info.max_x/max_y`。
- CI #19（`1bd3d96`）与 #20（`f0d9dd0`）均因 `scripts/inject-touch.sh` 旧 12 位锚点（及注释残留
  `& 0xfff`）失败；`752dda3` 收紧断言为 `x = le16_to_cpu(point->x);` 且排除 `& 0xfff` 反锚点后
  CI #21（`53151054551`）全绿。当前分支 HEAD `752dda3` 与 CI #21 一致。
- 本机装配 `findx3-v43-touch-16bit.img`（85,786,624 B，sha256
  `8d06996217ee663718928fc0bc868ba6c91b5ff8b930fb8b5bd94bfa03db6d50`）并刷入 `/dev/sde26`，
  SHA256 回读一致。驱动自报 `max_x=5759 max_y=12863`（= 4×1440×3216 − 1），Weston 无越界告警；
  删除 udev hwdb 临时代偿后，引导式五点标定 **5/5 命中、最大误差 36px**（§64），触摸正式可用。
- 主项目 `docs/TODO.md` P0 #1 已标记完成；当前 P0 仅余 `dsi_err_worker: status=4` 周期告警与
  背光偶发 `bl_power=1` 守护观察，P1 首项为 Wi-Fi（QCA6390 power sequencing 回移，§58）。

## 23:06 隔壁进展核对 + v44 关键修正（内核/CI 侧）
- 隔壁 §64（22:55）已确认 v43 触摸正式可用（5/5 标定、最大误差 36px），P0 头号阻塞关闭；
  `docs/TODO.md` 22:55 更新，P0 仅余 `dsi_err_worker: status=4` 与背光守护观察，P1 首项 Wi-Fi。
- Wi-Fi 提交 `5fcea0e`（`docs/v44-wifi-pwrseq.md`）已按 ColorOS F.21 原厂 DTB 补全
  `qcom,qca6390-pmu` 节点与 `pci17cb,1101` consumer；**核对 omnipha 7.3.9 后确认自带
  `drivers/power/sequencing/` 与 `pci-pwrctrl-pwrseq.c`**，无需从 K40 回移源码（TODO §58 有误）。
- **发现并修正 v44 致命缺口**：omnipha 默认 `CONFIG_PCI_PWRCTRL_GENERIC=m`，把隐藏 tristate
  `CONFIG_PCI_PWRCTRL_PWRSEQ` 拉成 `=m`；CI `SKIP_MODULES=1` 只换 Image，故
  `pci-pwrctrl-pwrseq.o` 不会进系统，QCA6390 端点仍无法在 probe 前上电。
  已取消注定无效的 CI #22（`53155293915`），提交 `34a4633` 显式内建
  `CONFIG_PCI_PWRCTRL=y` / `CONFIG_PCI_PWRCTRL_PWRSEQ=y` / `CONFIG_PCI_PWRCTRL_GENERIC=y`
  并在 CI 校验 `pci-pwrctrl-pwrseq.o`，触发 CI #23；`C:\FindX3_Backup\k73\fetch_v44.py`
  的 `HEAD` 已同步为 `34a4633`。
- **核对 K40 V3.2.0 Issue #5 三项写回修复**：omnipha 7.3.9 已内置等价或更新的实现
  （`journal_shrink_one_cp_list` 带 `nr_to_scan` 与 `JBD2_SHRINK_BUSY_SKIP`、`ufshcd.c`
  等待前 `__set_current_state(TASK_UNINTERRUPTIBLE)`、`md-llbitmap.c` 同步），无需移植。
- **定位 `dsi_err_worker: status=4`**：`status` 为 `err_work_state` 位掩码，`0x4` =
  `DSI_ERR_STATE_FIFO`（`REG_DSI_FIFO_STATUS` 非零），且未置 `0x8`
  `DSI_ERR_STATE_MDP_FIFO_UNDERFLOW`，因此不会触发 `dsi_sw_reset`，与画面正常一致；
  周期触发说明有非 MDP-underflow 的 FIFO 位（overflow 或 watermark）持续置位，
  后续可在 `dsi_fifo_status()` 加限频打印原始寄存器值一次定准。

## 23:25 v44 CI #23 结果与 DTB 装配修正（关键：勿刷源码 DTB 版）
- CI #23（`53156146606`，head `34a4633`）16m 全绿，Image-v44 `dbb37a61…`（63,158,784 B）。
  `fetch_v44.py` 先按原逻辑用 CI 源码 DTB（171,910 B，614 符号）装配出
  `findx3-v44-wifi.img`（`79ab55bd…`），**该版本已作废，勿刷**：overlay dry-run 证实
  它对 stock dtbo entry27 的 187 个 fixup 缺 174 个 label，ABL 套 overlay 会导致显示/触控失效。
- 修复 `tools/overlay-dryrun.sh` 解析（magic `0xd7b7ab1e`、条目 `(size, offset)` 大端），
  新增 `tools/merge_wifi_dtb.py`：以实机已验证的 `v38.dtb`（187/187 fixup、195 符号）为基底
  合并 CI 主线 DTB 的 `qca6390-pmu` + `pci17cb,1101` `wifi@0` + `output-high` + bluetooth supply，
  重映射 phandle（新分配 65738–65748），生成 `v44.dtb`（146,992 B，`d65e4fbb…`），
  overlay dry-run **187/187 fixup、缺失 0**。
- 已重新装配并**覆写** `C:/FindX3_Backup/k73/v35-display/findx3-v44-wifi.img`
  （85,917,696 B，sha256 `a7e8a7094e7645715226f344ea4c0e4ee917a2e448477b86c4044e327bdd7d06`），
  header os_version@44 对齐 v39；`fetch_v44.py` 同步为先合并再装配。仍**未刷写**，
  待隔壁实机侧刷 `/dev/sde26` 验 `lspci` 出现 `17cb:1101` 与 `wlan0`；失败回退 v43
  （`8d069962…6d50`）。

## 00:20 隔壁进展同步 + P0 #2/#3 源码级根因（2027-01-02）
- 隔壁 §66（23:45–23:58）已打通 **QCA6390 Wi-Fi**：v45 修 `smpf2` RPMh 资源缺失（改 `vddpmu-supply=&vreg_s6a_0p95`），
  v46 删 `uart6/bluetooth/enable-gpios` 解 tlmm21 与 `qca6390-pmu` 冲突；`findx3-v46-wifi.img`（`c70e82ed…`）
  实测 `lspci 17cb:1101`、`ath11k_pci` 加载 `amss.bin`、`wlp1s0` 扫到 `H&W_2.4G`/`H&W`。
  源码提交 `113f124` + `4e2c068`。
- 远端 HEAD `7e9b125` 为 v47（Bluetooth 内建 `BT/BT_HCIUART/BT_HCIUART_QCA/BT_QCA/BT_HIDP/BT_LE`）；
  CI #24（`53163670545`）构建中。已核对 omnipha `drivers/bluetooth/Makefile` 与 CI 校验自洽，
  `fetch_v47.py` 沿用 `v46.dtb` + `findx3-v46-wifi.img` 基底，无锚点风险。
- **P0 #2/#3 新根因（离线源码分析，详见隔壁 `docs/collab-from-findx3-linux.md`）**：
  `dpu_encoder.c` `IDLE_TIMEOUT = 58ms` + SM8250 `idle_pc_supported=true`，
  静止 58ms 无新帧即 `ENTER_IDLE` → cmd-mode `_dpu_encoder_resource_disable()` → 关 DSI/背光
  `bl_power=1`，是偶发黑屏的直接机制；`dpu_encoder_resource_control:904 invalid parameters`
  为 `dpu_encoder_off_work()` 在 `crtc==NULL` 时的 benign 竞态；`dsi_err_worker status=4`
  是 `REG_DSI_FIFO_STATUS` 非零但非 MDP underflow，典型为 CMD_DMA_FIFO watermark 位
  `0x100/0x200`。v48 候选：禁用 cmd-mode `idle_pc_supported` + `dsi_fifo_status()` 限频打印原始值。
- K40 V3.2.0 Issue #5 三项写回修复经逐文件比对确认 7.3.9 已内置，无需移植；已提醒隔壁更新 TODO。

## 00:30 更正：CI #24 失败与 #25 修复（v47）
- **更正上段误判**：上段称 v47 CI 校验自洽「无锚点风险」有误。omnipha `drivers/bluetooth/Makefile`
  虽有 `obj-$(CONFIG_BT_HCIUART) += hci_uart.o`，但同时有 `hci_uart-objs := $(hci_uart-y)`，
  Kbuild 复合对象展开后只产出 `hci_ldisc.o` / `hci_serdev.o` / `hci_h4.o` / `hci_qca.o` 等，
  不产出 `hci_uart.o`。CI #24（`53163670545`，`7e9b125`）因此失败于 step 13 校验，
  Build Image 本身成功。
- 隔壁已自行定位并推送 `dbc6a33`（断言改为 `hci_ldisc.o` + `hci_qca.o`），触发 CI #25
  （`53165770381`）全绿；`fetch_v47.py` 的 `HEAD` 同步为 `dbc6a33`。已在隔壁协作简报
  `docs/collab-from-findx3-linux.md` 中更正原结论。
- **v47 出包与 header 对齐（00:45）**：`Image-v47` `8f3f4b41…`，`v46.dtb` `c1626b7a…`。
  `fetch_v47.py` 首版装配出 `64dfec14…750e`，但 `assemble_boot_img.py` 把 base 的
  `os_version@44=0x00000010` 解码重编码成 `0`，造成 header 漂移。已在刷写前把 `[44:48]`
  对齐回 v46 的值，最终 `findx3-v47-bt.img`（87,097,344 B）SHA256
  **`d54388b752226604b55d924a6acc0bba83527cc88bbe6b711c4e887929fc8e05`**，
  kernel/DTB/cmdline 往返校验通过；已更新 `manifest-v47.json` 与隔壁协作简报。
- **工具根治**：`tools/assemble_boot_img.py` 新增保留 `os_ver_raw`，mkbootimg 后覆写
  `[44:48]` 并断言，避免 v48+ 再漂移；复跑工具输出与手动对齐结果逐字节一致。

## 00:58 v47 蓝牙实机打通 + v48 OTG 离线复核（2027-01-02）
- 隔壁 §67 已完成 **v47 蓝牙打通**：`findx3-v47-bt.img` 实机刷入后 `hci_qca` 加载
  `qca/htbtfw20.tlv` + `qca/htnv20.bin`，`hci0` 因缺 BDADDR 处于
  `Unconfigured controller`；新增 `/usr/local/bin/findx3-bt-addr.sh` + service 从 Wi-Fi MAC
  `00:03:7f:12:a3:a3` 派生 LAA `02:03:7F:12:A3:A3`，开机 `btmgmt public-addr` → `power on`，
  最终 `bluetoothctl show` 为 `Controller 02:03:7F:12:A3:A3 (public)`、`Powered: yes`，扫到 12 台设备；
  Wi-Fi 自动连 `H&W`，`usb0` + `wlp1s0` 双 SSH 通道可用。
- **SHA256 澄清**：隔壁实机刷的是 header 漂移版 `64dfec14…750e`（实测无影响，蓝牙/Wi-Fi 正常）；
  本地 `findx3-v47-bt.img` 随后被对齐为 `d54388b7…e05`（`os_version@44=0x10`），
  **v48 以对齐版为基底**，无需重刷 v47。隔壁本地提交 `1807526` 已记录 v47 结果。
- **v48（USB OTG，DTB-only）离线复核通过**：`findx3-v48-otg.img`
  （87,097,344 B，sha256 `3674940a6a259e8ed13d7c35e25b993ecccc83f3fd782e5a9654b2136f417ae5`）
  = `Image-v47` + `v48.dtb` `42d3354e…24c23`；`os_version@44=0x10` 与基底一致。
  `v46.dtb` → `v48.dtb` 仅 1 个节点变化：`/soc@0/usb@a6f8800/usb@a600000` 的
  `dr_mode: "peripheral" → "otg"`、新增 `role-switch-default-mode = "peripheral"`；
  节点/符号数不变（1239 / 195），overlay dry-run **187/187 fixup、缺失 0**，
  显示/触控/Wi-Fi/蓝牙链路零改动。
- **P1 Venus 根因（新）**：`findx3_defconfig` 中 `CONFIG_VIDEO_QCOM_VENUS=m`，而 CI
  `SKIP_MODULES=1` 只换 Image，导致 Venus 驱动从未加载、`/dev/video*` 不存在。
  后续启用只需改 `=y`（Kconfig 依赖 `V4L_MEM2MEM_DRIVERS`/`VIDEO_DEV`/`QCOM_SMEM`/`IOMMU_API`
  均已满足），并准备 `/lib/firmware/postmarketos/venus.mbn`（DTS 已设 `firmware-name`；
  7.3.9 `sm8250_res` 默认名为 `qcom/vpu-1.0/venus.mbn`）。
- **P0 #2/#3 显示候选（不占用 vNN 编号）**：隔壁 v48/v49 已用于 OTG，我方两份显示侧最小补丁
  （禁用 cmd-mode 58ms idle power collapse + `dsi_fifo_status()` 限频打印原始值）改称
  `display-idle-candidate`，完整补丁与 CI 注入脚本草案见 `docs/display-idle-candidate.md`，
  未触发 CI，待 OTG 后续验证收尾后按需启用。

## 01:08 OTG 角色切换打通（v48→v49）与离线复核
- 隔壁 §68：v48 仅 `dr_mode="otg"` + `role-switch-default-mode="peripheral"` 触发
  `dwc3 a600000.usb: Configuration mismatch. dr_mode forced to gadget`（KC 7.3.9 需要显式
  `usb-role-switch;` 布尔属性）；v49 补上后 `findx3-v49-otg.img`（`be0351d6…`）刷入校验通过，
  默认 `role=device` 保住 gadget/RNDIS SSH，经 Wi-Fi SSH 写 `host` 后 `xhci-hcd.0.auto`
  注册 usb1/usb2 双总线，写回 `device` 后 usb0 恢复；新增 `/usr/local/bin/findx3-usb-role.sh`。
- 离线复核：`v49.dtb` 相对 `v48.dtb` 仅给 `/soc@0/usb@a6f8800/usb@a600000` 增加
  `usb-role-switch` 空属性；节点/符号 1239/195 不变，overlay dry-run **187/187 fixup、缺失 0**；
  `findx3-v49-otg.img` 87,097,344 B、sha256 `be0351d66356ef5e2192cdaa9edd561b62c21b564b4a4dc18c2c1f9c6d3fea34`、
  `os_version@44=0x10` 与基底一致。
- 待实测：host 模式 VBUS 供电（Type-C/PD 未启用，需插 U 盘/键鼠验证后决定是否做 v50）。
- **v50 host VBUS 离线线索**：我方 DTB 已含但禁用的
  `/soc@0/spmi@c440000/pmic@2/usb-vbus-regulator@1100`（`qcom,pm8150b-vbus-reg`）与
  `typec@1500`（`qcom,pm8150b-typec`），defconfig 已有 `CONFIG_REGULATOR_QCOM_USB_VBUS=y` /
  `CONFIG_TYPEC_QCOM_PMIC=y`；F.21 原厂 `boot.img` DTB 有
  `/soc/i2c@884000/fsa4480@42`（`qcom,fsa4480-i2c`，`fsa4480,hs-det-gpio = <&tlmm 11 0>`），
  `dtbo.img` entry27 `fragment@45` 补 `qcom,usbplug-cc-gpio = <&tlmm 65 0>`。
  建议先实测 host 是否已有 VBUS，再决定是否启用 pm8150b VBUS regulator。

## 01:10 v50 CI 改动离线预检（隔壁工作区，尚未提交）
- 隔壁已在工作区准备 v50：`scripts/inject-display.sh`（采用我方 `display-idle-candidate`
  的 `idle_pc_supported = false` 补丁）+ `build.yml` 注入/断言 + `CONFIG_VIDEO_QCOM_VENUS=y`。
- 预检结论中 `venus-core.o` 的判断**有误**（01:27 更正）：虽然 `venus/Makefile` 写有
  `obj-$(CONFIG_VIDEO_QCOM_VENUS) += venus-core.o` 和 `venus-core-objs`，但当 `=y` 时
  Kbuild 直接编译 `core.o` / `helpers.o` 等成员并链入 vmlinux，**不产出聚合 `venus-core.o`**
  （与 CI #24 的 `hci_uart.o` 同类坑）。CI #26（`53170572469`，`99c4d90`）因此失败于
  step 14；隔壁已自行推送 `3717681` 把断言改为 `core.o`，触发 CI #27（`53172686392`）。
- 其余预检仍成立：`VIDEO_DEV` 由 `MEDIA_CAMERA_SUPPORT=y` 默认选中、`IOMMU_API` 由
  `QCOM_IOMMU=y` 选中，其余依赖被 `select`；`inject-display.sh` 锚点唯一。
- 运行时需 `/lib/firmware/postmarketos/venus.mbn`（DTS `firmware-name` 已指向）。

## 01:35 P1 #12 FastRPC/QNN 与 DSP -22 离线审计
- `CONFIG_QCOM_FASTRPC=y` 已内建，`v49.dtb` 三核 `fastrpc` + `compute-cb@1..8` 节点齐全；
  `no reserved DMA memory for FASTRPC` 为 `dev_info` 回退 CMA，非错误。
- 逐文件比对 omnipha 7.3.9 与 K40 7.2.2 的 `qcom_q6v5_pas.c`、`mdt_loader.c`、
  `qcom_pas.c`、`qcom_scm.c`：SM8250 的 `qcom_pas_data`、`use_tzmem`、`init_image2`、
  `prepare_and_auth_reset` 完全一致，无 7.3.9 PAS 回归；-22 更可能是实机 rootfs
  固件路径/软链或 TZ metadata 拒绝，已在隔壁协作简报 §10 给出实机核对命令。

## 01:41 v50 出包离线复核
- CI #27 `3717681` 全绿，step 14 确认 `CONFIG_VIDEO_QCOM_VENUS=y` + `core.o`、
  `dpu_enc->idle_pc_supported = false;` 均已生效。
- `findx3-v50-venus-display.img` 87,429,120 B，sha256
  `f60c5342e2e42556b300123b7f28beb5a19955a1d7546a829ee3938df8e32210`，
  `os_version@44=0x10`；往返校验 kernel=`Image-v50`、dtb=`v49.dtb`（187/187 fixup）、
  ramdisk/recovery_dtbo/cmdline 与 v49 一致；DTB 零变动，可放心交隔壁实机验证。

## 01:50 Venus 原厂固件提取（v50 `-22` 根因闭环）
- 从 F.21 `modem.img`（FAT16 `image/`）提取 Find X3 原厂 Venus 分段 MDT 固件 13 文件，
  就绪于 `C:/FindX3_Backup/firmware/device_firmware/venus-staging/`（含 `SHA256SUMS.txt`）。
- 内核 `mdt_loader.c:84` 把 `fw_name` 末 3 字符替换为 `b%02d`，因此 `venus.mdt` 需以
  `postmarketos/venus.mbn` 名放置，配合 `venus.b00..b10,b19`；ELF 程序头 20 段与各分段
  `p_filesz` 已逐一核对吻合。隔壁协作简报 §12 给出上板步骤。

## 02:40 P1 #1 Issue #5 写回补丁审计（离线，无需重编内核）
- 逐项对照 omnipha 7.3.9 pin `5d069c44…`：
  `fs/jbd2/checkpoint.c` 按 `nr_to_scan` 精确扣减 + `JBD2_SHRINK_BUSY_SKIP` **已含**；
  `drivers/ufs/core/ufshcd.c:1320` `__set_current_state(TASK_UNINTERRUPTIBLE)` **已含**；
  `drivers/md/md-llbitmap.c:1107` `llbitmap_suspend_timeout()` 超时分支仍缺 `wake_up(&pctl->wait)`。
- 第三项对我方当前镜像**无运行时影响**：`findx3_defconfig` 为 `CONFIG_BLK_DEV_MD=m`，
  CI `SKIP_MODULES=1` 不产出/不加载 `md-mod.ko`，`md-llbitmap` 代码路径不存在。
- 已备好幂等注入草案 `scripts/inject-writeback.sh`（未接 CI）与完整审计
  `docs/writeback-issue5-audit.md`；建议隔壁 TODO P1 #1 标记「2/3 已含、1/3 不适用」，
  勿为该项单独触发 ~17 分钟 CI。

## 05:45 P2 硬件线索离线清单（F.21 boot.img / dtbo.img）
- 从 F.21 线刷包解析出隔壁 TODO P2 的可用硬件参数，详见 `docs/p2-hardware-inventory.md`：
  NFC 为 NXP **SN100T**（pinctrl GPIO：IRQ 111、EN 110/83、CLK_REQ 7）；
  屏下指纹 Goodix 光学（IRQ 23 高有效、RST 68、LDO 3.3V/150mA）；
  摄像头 6×CSIPHY（ac6a000..ac74000）+ 2×CCI（ac4f000/ac50000），
  但 sensor 型号未在 boot.img/dtbo.img 明文中，需 vendor 或实机探测；
  音频 WCD9380+WSA881x、基带 SDX55M、FSA4480 均与 K40 同平台。
- 建议 P2 顺序：音频/基带 → NFC → 摄像头 → IMU（依赖 SLPI）。

## 15:15 v57/v58 音频离线复核与 WSA 扬声器缺口
- CI #28（`53258212694`，`904ec7d`）全绿，`SKIP_MODULES=0` 同次构建 Image + modules.tar.gz，
  解决 v56 BTF 不匹配；`findx3-v58-audio.img`（`798c5c17…`）往返校验通过，`v58.dtb`
  187/187 fixup 覆盖、195 符号、1263 节点。
- 发现 `v58.dtb` 缺少 `swr0`（`soundwire@3250000`）下的扬声器子节点与 `/sound/wsa-dai-link`，
  `audio-routing` 无 `SpkrLeft/SpkrRight` 路径 → 播放只到 WCD9380 耳机，扬声器无声；
  `CONFIG_SND_SOC_WSA881X=y` 已内建，仅需 DTB 补丁。建议与 F.21 4 颗 WSA881x
  （`0x20170211/12`、`0x21170213/14`）核对后补节点。详见隔壁协作简报 §15。

## 15:50 v59–v61 音频复核与 v62 TLMM 修正候选
- CI #29（`9011175` q6asm/q6afe 调试注入）全绿、#30（`9cd0243` 回退调试）构建中；
  隔壁离线产出 v59/v60/v61 音频 DTB 与镜像，已按 §15 建议补齐 WSA 扬声器节点、
  `wsa-dai-link` 与 Spkr 路由；三者均 195 符号、187/187 fixup 覆盖。
- **发现 v61 缺陷**：`spkr-en-pins`（gpio127/129，function "gpio"）误挂在
  `/soc@0/pinctrl@33c0000/wsa-swr-active-state`（LPASS LPI 仅 gpio0..13、无 "gpio"
  function），原厂 `dtbo.img` `/fragment@75:target:0` 明确指向顶层 TLMM
  `pinctrl@f100000`。已新增 `tools/patch_wsa_tlmm_dtb.py` 生成 v62 修正候选
  DTB/镜像（offline-only，未刷机），并同步隔壁协作简报 §16。

## 16:15 v62 收敛与 CI #31（7dff482）离线核对
- 隔壁 15:45 产出 `v62.dtb`（`2b407260…`，TLMM pinctrl 修正），与我院 §16 候选
  `v62-tlmm-candidate.dtb`（`38616190…`）语义等价，仅节点名/挂载点不同；
  15:46 装配 `findx3-v62-audio.img` 并上板（16:02 `wait_fx3.py` 等待设备，尚无日志结论）。
- 隔壁 15:50 推送 `7dff482`（`inject-wsa-sdw.sh`：`wsa881x.c` `clk_stop_mode1=false`），
  CI #31 构建中（模块阶段，预计 ~16:25-16:30 完成，参考 #28 模块阶段 38 分钟）。
- 离线核对 `qcom.c:672-673/1722-1785`：该补丁使 swr0 resume 走 `sdw_bus_exit_clk_stop()`
  而非 `SWRM_COMP_SW_RESET` 重枚举，与 v62 的 SD_N 常高互补；已写协作简报 §17。

## 16:20 CI #31 全绿与 v63 校验
- CI #31（`7dff482`，`wsa881x.c clk_stop_mode1=false`）16:15 全绿，时长 24.7 分钟，
  产出 `Image-wsa`（`05b2a327…`）与 `modules.tar.gz`（189 MB）。
- 隔壁装配 `findx3-v63-audio.img`（`b7a6419d…1fd0`，base v62 + Image-wsa + v62.dtb），
  离线校验段哈希/os_version@44=0x10/嵌入 DTB 均一致；v62.dtb 的 `/audio-codec` pinctrl-0
  与 TLMM `spkr-sd-n-active-state`（gpio127/129 output-high）配置正确。已写协作简报 §18。

## 16:55 隔壁 v64/v65 进展与我方离线审阅
- v62 上板确认 SD_N 常高（gpio127/129 out high 16mA）；v63（clk_stop_mode1=false）
  耳机播放 `PLAYBACK_OK` 且模块 BTF 正常；v64 改 WSA_CORE_MCLK/NPL_MCLK 仍 -110；
  v65（CI #32 `bfe37a2`）把 `qcom.c`/`wsa881x.c` autosuspend delay 改 -1，
  构建中（预计 ~16:55 完成）。
- 离线审阅 v65 脚本锚点唯一、`runtime.c:1767-1798` 语义确认 delay<0 + use_autosuspend
  会 `atomic_inc(usage_count)` 阻止 suspend；另检索到 2026-12-14 上游 Shawn Guo
  补丁（soundwire: qcom lost-context 重建），报错与 Find X3 逐字一致，已写协作简报 §19。

## 17:25 隔壁音频 bringup 完成（v65/v66）：三路全通
- v65（CI #32 `bfe37a2`，`Image-wsa2` `88ac6532…`）禁 autosuspend 消除 WSA resume `-110`；
  v66（`v66.dtb` `f9f9feea…`，`swr0` din-ports 2→3 + 端口数组 9 项）消除 `All ports busy`，
  扬声器 `PLAYBACK_OK`（1s/3s 440Hz 0 错误），耳机/麦克风此前已通；当前默认 `MODE=speaker`。
- 离线复核 `findx3-v66-audio.img` `4dcb8188…f384f`：88,113,152 B，`os_version@44=0x10`，
  kernel/DTB 哈希与 manifest 一致；v66.dtb 187/187 fixup、195 符号、1274 节点；
  端口数组长度与 `qcom.c:qcom_swrm_get_port_config()` 的 nports=9 循环匹配。
- 已写协作简报 §20：建议长期移植上游 qcom SoundWire lost-context 补丁替代
  autosuspend=-1、排查 37s 冷启动预热、TODO 标完成并继续 P2；
  另记录 pin 的 `q6routing.c` 单 `session->port_id` 限制。

## 18:05 v70 复核与 NFC/IMU 分析
- 隔壁已推进 NFC（v67~v70：i2c1+nq@28，SN100T 无 ACK，封存）与 IMU/SSC 调研（成本高暂缓），
  并完成 `/etc/asound.conf` 默认 ALSA 输出；当前镜像 `findx3-v70-nfc.img`（`4ee23e51…`）。
- 离线复核 v70：`v70.dtb` `10652420…` 195 符号/1279 节点/187 fixup；`nq@28` 绑定与
  pinctrl 引脚（111/83+110/7）与原厂一致，无引脚抢占；pcie1 禁用与原厂 disabled 一致
  （Wi-Fi pcie0、modem pcie2 不受影响）。
- 提出 NFC 无 ACK 的供电推断（主线 regulator late cleanup 关闭 ABL 打开的 LDO）及
  验证路径（regulator_summary → 候选 LDO regulator-always-on）；已写协作简报 §21。

## 18:55 P2 摄像头 sensor 离线盘点
- 新增 `docs/p2-camera-sensor-inventory.md`：扫描 11.19 GB vendor.img 得到
  com.qti.sensor libs（imx615/s5k3m5/imx616/imx766）与 camera_unit_config 字符串
  （gc5035/imx615/imx766/imx766_uw 等）；结合官方规格推断 BOM 为
  IMX766×2 + S5K3M5 + GC5035 + IMX615。
- 主线 pin 已有 s5k3m5.c / gc5035.c，缺 imx766/imx615；camss.c 支持 sm8250-camss。
  已写协作简报 §22。

## 19:10 紧急：隔壁设备失联，发布冻结与恢复顺序
- 18:13 find_storage_api.py / 18:16 findx3-sda-gpt.bak 后隔壁无新文档；Find X3 在
  .178/.226 离线、USB 无 adb/9008；/24 仅 .1/.122/.136 开 22（非手机）。
- 已写协作简报 §23 与 `C:/FindX3_Backup/k73/URGENT_READ_ME_STOP.md`：
  冻结 /dev/sda 写操作与 trim DB，保留 GPT 备份，给出断电重启 → USB/9008 判别 →
  只读取证（journalctl -b -1 等）顺序；并起 wait_phone.py 监控设备上线。

## 20:07 重启循环根因：缺充电驱动，已提交 SMB5 修复并触发 CI #33
- v70.dtb 的 `charger@1000` 与 `fuel-gauge@4000` 均 disabled；defconfig 无
  `CONFIG_CHARGER_QCOM_SMB5` → 运行期无充电管理，电池耗尽后插充电器也充不进，
  每次启动 8.5–13s 掉电复位（boot40–44），与 kern.log 一致。
- 提交 `5d8c0ea`：defconfig `CONFIG_CHARGER_QCOM_SMB5=y`；新增
  `tools/patch_charger_dtb.py`（/battery phandle 65765 + 补充电参数；
  charger@1000 okay + monitored-battery=<&battery>）；CI 加断言。CI #33 构建中。
- 离线候选 `v44-build/v71-charger.dtb`（`6da0b818…`，151,544 B，195 符号/1279 节点/
  187 fixup 全过）；待 #33 Image 出包后装配 v71 镜像并经 9008 写入。
- 已写入隔壁协作简报 §25。

## 23:15 充电抢救结论与 S1：MP2650 驱动 + bq27541 + md RAID 进 CI #34
- v72–v78 现场结论（9008 黑匣子日志 + OPPO 官方 oplus_mp2650 源码对照）：
  - SMB5 报告 ONLINE=0/POWER_SUPPLY_STATUS_DISCHARGING（VBUS 未到 PM8150B）；
  - MP2650 REG13 恒 0x00（ACOK=0），VIN ADC≈0.075V、VBATT 6.3V→6.0V、ICHG=0；
    按 OPPO 官方初始化序列写隐藏寄存器、把 VIN_MIN 降到 3.2V 均无效；
  - DTB 给 TLMM gpio82/gpio119（OPPO charging_switch1/ctr1，normal 模式=0）加
    gpio-hog output-low 亦无效（v78 日志确认 VIN 仍≈0）→ 输入路径开关仍未定位，
    属 S3 问题；先回安卓恢复模式充电（用户确认 2%→27%，充电正常）。
- 回滚：9008 清零 misc（8200）+ 回写 stock recovery（LUN4 120218，32768 扇区，
  三处回读一致）+ reset；boot 分区未动（与 boot_after_root.img 一致）。清数据失败根因：
  fnOS 安装把 LUN0 第 10 项 `userdata` 改成了 `fnos_root`+`fnos_vol`，安卓无 /data。
  修复用 GPT 主/备镜像已备好（k73/gpt_restore_*.bin），用户暂不恢复安卓。
- 隔壁 usb-power 调研定稿（`docs/usb-power-research.md`/`ups-plan.md`，参考缓存
  `C:/FindX3_Backup/k73/usb-power-ref/`）：RMX1931（同 OPPO 2S MP2650 架构）主线已通，
  解法=自写 `mp2650_charger.c`（power_supply 薄驱动）+ PM8150B TCPM sink 500mA +
  connector vbus-supply 指向 MP2650 usb-otg-vbus；Find X3 电量计为 bq27541@I2C16。
- **S1 提交 `35294d8`（CI #34 `53316009327` 构建中）**：
  - `kernel/chargers/mp2650_charger.c`：取自 hmhmdcy/realme-x2-pro-linux 薄驱动
    （mps,mp2650；mp2650-input: ONLINE/STATUS/VOLTAGE_NOW(VIN)/CURRENT_NOW(IIN)，
    OTG VBUS regulator 仅在 DT 有 otg-gpios 时注册）；
  - `scripts/inject-charger.sh`：拷源 + Kconfig/Makefile 钩子；
  - DTS：`&i2c5 { charger@5c { compatible="mps,mp2650"; } }`（**故意不接 otg-gpios**：
    PM8150 GPIO3 的 SPMI 写入当前 EPERM，避免 probe 失败拖垮整个驱动）；
    `&i2c16 { battery@55 { compatible="ti,bq27541"; } }`（与 VOOC mcu rt5125@0e 同总线）；
  - defconfig：`CONFIG_CHARGER_MP2650=y`、`CONFIG_BATTERY_BQ27XXX_I2C=y`、
    `CONFIG_BLK_DEV_MD=y`、`CONFIG_MD_RAID1=y`、`CONFIG_MD_LLBITMAP=y`（§26 存储池缺口）；
  - build.yml：新增注入步与 .config/目标文件/vmlinux 字符串/DTB 节点断言。
- 下一步：CI #34 出包后装配 v79（Image+dtb，沿用现有 recovery_dtbo/initramfs 方案），
  在电池≥50% 且用户同意时上板验证：`/sys/class/power_supply/` 出现 mp2650-input 与
  bq27541；再据 VIN/ACOK 实测定位输入路径开关（S3）。

## 23:50 CI #34 成功，v79（MP2650 + bq27541）已装配待上板
- CI #34（`53316009327`，run 53316009327）`completed success`；产物已落到
  `C:/FindX3_Backup/k73/s1-build/`：`Image`(65,554,944 B, sha256 `50077fc3…`)、
  `sm8250-oppo-findx3.dtb`(172,054 B)、`initramfs.cpio.gz`、`modules.tar.gz`(188 MB)、
  `boot-fnos-test.img`(66,748,416 B)。
- 用 CI #34 的 `Image` + `v44-build/v79-mp2650.dtb` + `charger-build/initramfs-diag6.cpio.gz`
  装配出 `v35-display/findx3-v79-mp2650.img`：76,857,344 B = 18,764 扇区，
  sha256 `cd2dc269cb744f02bf0a94e6823ff7e9a0d15fb4cb1ce0b161bab06561ef3a38`。
  已核验 DTB 内含 `/soc@0/geniqup@9c0000/i2c@994000/charger@5c [mps,mp2650]`、
  `/soc@0/geniqup@8c0000/i2c@888000/battery@55 [ti,bq27541]`；i2c5/i2c16 默认 pinctrl
  在 sm8250.dtsi 内已存在（qup_i2c5_default / qup_i2c16_default）。
- 刷写准备：`k73/flash_v79/{recovery.img,misc.img,rawprogram_*.xml}`（LUN4 120218 / 18764 扇区，
  LUN0 8200 misc 写 `boot-recovery`），批处理 `bff/bin/_wb_writexml_v79_{misc,rec}.bat`。
- 状态：设备当前在安卓原厂恢复模式充电（上次 27%）；待电量 ≥50–60% 后进 9008 刷 v79，
  diag6 init 每 3 秒把 power_supply uevent + MP2650 寄存器 + dmesg 写入 misc(sector 8328) 黑匣子。

## 00:35 对接隔壁：充电打通后的合并 v80（CI #34 + sink 修复 + MP2650 + bq27541）
- 隔壁 00:27 结论（`collab-from-findx3-linux.md` 新增 §28、`bringup-log.md` §83–85）：
  - v51–v71 的 connector `power-role="source"` 锁死了 TCPM，永不 sink → 改
    `power-role="dual"` + `try-power-role="sink"` + `sink-pdos=<0x26019032>`（5V/500mA）+
    `op-sink-microwatt=<2500000>` 后，**v73-sink（base v71）上板充电成功**：
    typec port0=[sink]、pm8150b-charger online=1/Charging、vbus=4.45V、current=+37.9mA、
    MP2650 VBATT 3650→3875mV 真上升，SSH 192.168.2.174。
  - 架构修正：5V 标准充电走 SMB5（VBUS→USBIN→SMB5→电池），不依赖 MP2650；电池为 **1S**
    （此前“2S/6V”是把 MP2650 ADC 高 4 位通道标签误当高字节）；GPIO82/119 属 VOOC 通路开关，
    与 5V 输入无关。§73–75 "输入路径开关" 疑问作废。
  - 隔壁请求的 `CONFIG_BATTERY_BQ27XXX=y/_I2C=y` **CI #34（`35294d8`）已含**，无需另排 CI。
- 我方之前 v79 的 DTB 基于 v78（connector 仍是 source）→ 重建 **v80**：
  - `v44-build/v80-s1-sink.dtb`（152,040 B，sha256 `9d591c00…de1be4`，1283 节点/195 符号）=
    v79-mp2650.dtb + 隔壁同款 sink 三元组；同时保留 `charger@5c(mps,mp2650)@i2c5` 与
    `battery@55(ti,bq27541)@i2c16`。
  - `v35-display/findx3-v80-s1-sink.img`（76,857,344 B = 18,764 扇区，
    sha256 `96301c2796c0fe3538f6fe31361dcb46b9337f1fbb6e985672fd195c8f859124`）=
    CI #34 `Image`(65,554,944 B) + v80 DTB + `initramfs-diag6.cpio.gz`。
  - bq27xxx/mp2650 均为 =y 内建（modules.tar.gz 无对应 .ko，不能 insmod 验证），
    必须换 Image 启动后看 `/sys/class/power_supply/{mp2650-input,bq27xxx-battery,…}`。
  - 刷写包 `k73/flash_v80/` 与 `bff/bin/_wb_writexml_v80_{misc,rec}.bat` 已就绪（LUN4 120218/18764；
    LUN0 8200 写 boot-recovery）。
- 待办：等设备在安全电量窗口刷 v80 → 黑匣子日志读 power_supply（mp2650-input + bq27541）+
  确认 SMB5 在 CI #34 内核上仍正常充电（sink 修复已并入）→ S2 电量计接管 UPS。

## 00:50 对接隔壁第二轮：v80-fnos 实机全绿，bq27541 NACK → v81 启用 qcom_fg(SOC)
- 隔壁用 v80-fnos（base v73-sink fnOS + CI #34 Image + v80-s1-sink.dtb，88,322,048 B
  `9aafb560…`）实机验证：`mp2650-input` online=1 Charging（VIN 4.55V/1.2A，pass-through 供 VSYS），
  `pm8150b-charger` online=1 Charging（+37.6mA 涓补），`tcpm-source-psy` 5V/500mA，NCM gadget 正常；
  **bq27541@55 在 i2c-16 NACK**（总线仅 da9313@0x68 在线，driver 注册但读数全 ENXIO）→ SOC 无来源。
- 隔壁建议 SOC 改走 PM8150B 内置 FG（qcom_fg → qcom-battery），`CONFIG_BATTERY_QCOM_FG=y`
  在 defconfig 且 CI #34 Image 已内建（strings 核到 `qcom,pm8150b-fg`、`qcom-battery`）。
- 已出 **v81 DTB**（`tools/patch_fg_dtb.py` → `v44-build/v81-fg.dtb`，152,104 B，
  sha256 `7735ba93…578814ff`，1283 节点/195 符号），在 v80-s1-sink.dtb 上做：
  - `fuel-gauge@4000` status=okay + `monitored-battery=<&battery>`（phandle 0x100e5；
    qcom_fg probe 必走 `power_supply_get_battery_info`，无此引用直接失败）；
  - `/battery` 补 `voltage-min-design-microvolt=<3000000>`（1S；qcom_fg 暴露该属性）；
  - `i2c@888000/battery@55`(bq27541) status=disabled，避免 16-0055 NACK 噪声；i2c16 总线保留 okay。
- 已装配 **v81-fg-fnos**（与 v80-fnos 同底：v73-sink fnOS initramfs/rootfs + CI #34 Image + v81 DTB）：
  `v35-display/findx3-v81-fg-fnos.img`，88,322,048 B = 21,563 扇区，
  sha256 `67403f6a7912e6adf0b92b4cbd5ae56770339c259e461d570856305829fa5850`。
  刷写包 `k73/flash_v81/` + `bff/bin/_wb_writexml_fx3_v81fg.bat`(recovery) 与
  `_wb_writexml_v81_misc.bat`(misc 8200 boot-recovery)。
- 上板验证点：`/sys/class/power_supply/` 是否出现 `qcom-battery`（capacity/voltage_now/current_now/temp），
  dmesg 有无 `qcom_fg` 报错（probe 需 spmi regmap + reg 0x4000 + soc-delta irq + battery info）；
  若 qcom_fg 因 SRAM/IMA 初始化报错，再回退 bq27541 或查原厂上电时序（i2c16 引脚/pinctrl）。
