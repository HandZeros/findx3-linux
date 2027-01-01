# findx3-linux

OPPO Find X3（PEDM00 / OP4E5D / 项目 20061，骁龙 870 SM8250-AC）主线 Linux 移植的
**CI 与内核基线升级通道**。

> 主项目（方案、bring-up 日志、真机操作授权）在本地 `findx3-fnos` 仓库
> （参见其 `HANDOFF.md` 与 `docs/bringup-log.md`）。本仓库不承担真机操作，只做三件事：
> 1. **GitHub Actions 云端编译**——绕开"WorkBuddy 沙箱拦截 wsl.exe、编译只能人肉跑 .bat"的瓶颈，
>    每次推送自动产出 dtb / Image / initramfs / boot-fnos-test.img；
> 2. **内核基线升级实验**——CI 默认用 omnipha/linux-qualcomm-sm8250
>    （pmOS sm8250 树的后续，7.3.9，锁定提交 `5d069c4`），与主项目的 pmOS 7.2.0 同源可对比；
> 3. **零刷写离线实验工具**（tools/overlay-dryrun.sh），针对当前卡点
>    "ABL 强制套 stock dtbo、/__symbols__ 为空 → 0/172 fixup 失败"。

## 仓库内容

```
device/sm8250-oppo-findx3.dts    # 真参数 DTS（源自 findx3-fnos B2）+ B4 面板 DSI/panel/pinctrl 节点
kernel/panel-s6e3hc3/            # B4：S6E3HC3 主线面板驱动骨架（CI 注入内核树编译）
kernel-configs/findx3_defconfig  # 固化配置（B1 G0b PASS 的 88 项零偏差版）+ S6E3HC3=y
initramfs/                       # B3 救援 initramfs（USB NCM 172.16.42.1 + telnetd + 按键记录）
boot/build_boot.sh               # header v2 打包（自研 mkbootimg.py，原厂 boot 往返校验过）
tools/mkbootimg.py|fdt.py|tty.py # 主项目工具链（fdt.py 修正了非对齐 FDT 的 padding 对齐 bug）
tools/scan_dtbo.py               # 从原厂 dtbo 解析显示 overlay（面板供电/GPIO/pinctrl 事实来源）
tools/overlay-dryrun.sh          # 离线枚举 stock dtbo entry27 __fixups__ 缺失 label（本地跑，勿提交备份镜像）
docs/                            # panel-s6e3hc3.md（B4 面板笔记）、params-from-dtbo.md、PLAN/facts
.github/workflows/build.yml      # CI 流水线（含面板驱动注入 + dtb/驱动双校验）
```

## CI 产物用法

1. Actions 最新成功构建 → 下载 `findx3-build-N` 产物
2. `fastboot boot out/boot-fnos-test.img`（**只临时启动，不刷任何分区**；失败断电回 Android）
3. telnet 172.16.42.1 进救援 shell，按主项目 `docs/validation.md` 的 G1 验证

## 卡点根因的演进（以主项目 bring-up-log 第二十四~二十六节为准）

- ~~早期假设~~：ABL 套 stock dtbo 时主线 DTB `/__symbols__` 为空 → overlay fixup 失败。
  **已被实测推翻**：v12-symbols（187 stub 符号、dryrun 187/187）上板后 init 仍未运行；
  v12-stockkernel（原厂内核 + 原厂 DTB#9）也失败，且"卡 logo"与"闪 logo"表现不同
  （cmdline 的 `reboot=panic_warm` 差异）→ 两个内核都起来了、死在同一处。
- **修正后的根因**：唯一成功过的镜像 `p10_guarded_stock.img` 带有**完整 recovery_dtbo
  （10,132,617 B）与完整 28-FDT dtb 段（14,168,714 B）**；v12 删掉了这两段、并把
  initramfs 撑到 142.7 MiB。旧结论"ABL 忽略镜像内 recovery_dtbo"是错的。AVB 已排除
  （解锁态不校验 recovery 分区哈希）。
- **当前路线**：v13–v16 以 p10 镜像为模板逐字节继承 header/kernel/recovery_dtbo/28-DTB/
  cmdline，**只替换 ramdisk**（每次只动一个变量）验证交付通道；通道恢复后在同一结构上
  换入主线内核。
- CI 的 `-@` 符号表措施保留：它不是本路阻断点，但属于正确卫生，后续主线 DTS 套
  stock dtbo 的场景仍然需要。

## 🏁 里程碑（2027-01-01 16:20）：fnOS 已在 7.3.9 上运行（v33/v34）

主项目第四十五节：**fnOS 已在 omnipha 7.3.9 内核上成功启动**（v33 首次上线，v34 干净启动版
sha `121cca25…`；SSH 100s 开、Web ~4min 开、triminitd 2m38s，与 7.2.2 一致）。

**v25–v32「7.3.9 一挂就死」的真正根因（之前"ext4 mount 冻结"的判断是错的）**：

1. fnOS rootfs 是 Debian usrmerge（`/lib -> usr/lib`）。**7.3.9 的 modules.tar.gz 解包时把 `/lib` 从
   符号链接顶成了真目录** → `/lib/systemd/systemd` 消失 → `/sbin/init` 悬空 → 挂载成功后
   `exec chroot … /sbin/init` ENOENT → init 脚本结束 → **PID1 退出 → kernel panic → panic=10 →
   重启循环**（"卡几十秒再闪 logo"）。之前的 msm.ko / sde-delete / mount 冻结嫌疑全是误判
   —— mount(ro/noload/rw)、bind、tmpfs、后台 dump 循环在 7.3.9 救援 shell 里逐项实测都正常。
   修法：`/lib/modules/7.3.9-…` 搬到 `/usr/lib/modules/`，删假 `/lib`，`ln -s usr/lib /lib`。
   教训：往 fnOS rootfs 解 tar 后必须 `ls -ld /lib /bin /sbin` 查 usrmerge 链接。
2. v33 曾两次全黑：其重建 cpio 的 padding 算法漏了 110 字节头（`-(len(name))%4` 应为
   `-(110+len(name))%4`），init 之后条目整体错位 → 内核解包失步。修好后 97 条目全量回验。
3. 为什么 v32 看起来"死在 mount"：mount 其实成功，随后 chroot ENOENT → panic；
   **panic 一发生用户态即冻结**，0.5s 后该写的 dump1 永远没写出来，于是 dmesg 定格在
   `v32: mounting` 后无下文——被判读成 mount 冻结。（`docs/v33-mount-probe.md` 里的 7.3.9
   ext4 新机制分析仅作背景记录，探针镜像 v33-probe 已作废，无需刷写。）

### 内核格局（当前）

| 内核 | 状态 |
|---|---|
| **omnipha 7.3.9（现役，v43）** | fnOS 运行其上（v43：CI #21 Image + v38 DTB(187 stub) + v39 initramfs），显示与触摸已打通 |
| K40 7.2.2-alioth（上一代，保底） | v22~v32 时 fnOS 运行其上；modules 留在 rootfs 可回退 |
| 自研 7.2.0-fnos-findx3 | 曾完整验证（v18/v19/v21），已退役 |

### 7.3.9 上的遗留

1. remoteproc slpi/cdsp/adsp 全 offline（k40-cdsp 载 `postmarketos/cdsp.mbn` 报 -22，待查：
   7.2.2 靠 v21 initramfs 「只读挂 sde4 + 符号链接进 /lib/firmware/postmarketos」拉起三核，
   v34 init 只做 sde 隐藏、没有挂 modem 分区这一步；另注意 k40-scsi-rescan 会把 sde 扫回）
2. ~~屏幕/触摸~~ **已于 v43 打通**（见下方里程碑）；当前仅余 `dsi_err_worker: status=4` 周期告警与
   背光 `bl_power=1` 偶发黑屏（已由 `findx3-backlight-watch.timer` 兜底），不影响使用
3. Wi-Fi（QCA6390 / ath11k）待回移 `drivers/power/sequencing/` + `qcom,qca6390-pmu` DTS（主项目 §58）
4. fnOS 侧 K40 残留服务清理（exim4/libvirtd/winbind/zramswap 等，与 7.2.2 相同）

## 🏁 里程碑（2027-01-01 22:55）：显示与触摸全部打通（v43）

主项目 §63~§64：v43 上板后 **触摸正式可用**，引导式五点标定 5/5 全部命中、最大误差 36px（1440×3216 上约 1%）。
`C:/FindX3_Backup/k73/v35-display/findx3-v43-touch-16bit.img`（85,786,624 B，
sha256 `8d06996217ee663718928fc0bc868ba6c91b5ff8b930fb8b5bd94bfa03db6d50`）= CI #21（`752dda3`）Image
+ v39 ramdisk/recovery_dtbo/cmdline + `v38.dtb`（187/187 fixup），已刷 `/dev/sde26`。

触控驱动 `kernel/touch/synaptics_s3908.c` 的关键演进（事实来源见 `docs/v38-report-hex.md`、
`docs/v42-coordinate-root-cause.md`、`docs/v43-coordinate-16bit.md`）：
- `CONFIG_INPUT_EVDEV=y`（绕开 `evdev.ko.zst` 的 BTF -22）
- 实机 18421 帧抓包：报告 `1 + 12×N`，每点 `idx_class / __le16 x / __le16 y / z / width_x / width_y / tx / rx / pad[2]`，
  偏移 0 起（v42 修正了 2 字节偏移）
- **v43 根因**：固件面板坐标为显示坐标的 4 倍（`5760×12864`），v42 的 `& 0xfff` 截断 bit12..15
  导致正中无响应与坐标折叠。现用完整 16 位坐标 + `touchscreen_parse_properties()` 后强制 ABS 轴
  `5760×12864` 由 libinput 归一化；驱动自报 `app_info max_x=5759 max_y=12863`，与
  `4×1440×3216 − 1` 分毫不差。已删除 udev hwdb 临时代偿。

### B4 面板驱动骨架（2027-01-01 起）

- 驱动 `kernel/panel-s6e3hc3/panel-samsung-s6e3hc3.c`（compatible `samsung,s6e3hc3`）：
  120 Hz 单时序 + DSC + 三段供电 + 原厂 on/off 序列 + DCS 11-bit 背光，模型同 `panel-samsung-amb655x`
- DTS：`&mdss_dsi0` + panel 节点 + pinctrl（reset=75、vout=8、TE=66），**`&dispcc` 改 okay**，
  simple-framebuffer 关掉让 msm DRM 独占显示；`vreg_l2c_1p2` 改 1.28 V、`vreg_l11c` 改 3.2 V（按原厂）
- CI 自动把驱动注入内核树编译，并校验 dtb 含 panel 节点、`panel-samsung-s6e3hc3.o` 已生成
- 接线事实、验证步骤、风险预案全部见 **`docs/panel-s6e3hc3.md`**
4. K40 特有服务裁剪（FT8756 触摸/CS35L41 功放等残留日志）

## 风险红线（与主项目一致）

- 前三阶段绝不 `fastboot flash` 任何分区，只 `fastboot boot`
- 阶段 3 起写 userdata（sda11）会清空手机数据，执行前需单独授权与备份确认
- 专有固件、EFS、分区镜像一律不入库

## 资料来源

- 主项目 findx3-fnos（方案 / bring-up 日志 / 工具 / 真参数 DTS）
- omnipha/linux-qualcomm-sm8250（内核基线升级通道，pmOS sm8250 后续树）
- oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250（原厂面板 DTS：S6E3HC3）
- roymecat/android_kernel_oppo_sm8250-findx3（原厂 4.19 内核，项目 20061）
