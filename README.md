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

## 🏁 里程碑（2027-01-01 12:30）：fnOS 已在 Find X3 上线运行

主项目第二十九~三十七节：分区（fnos_root 24G + fnos_vol 201.6G）→ K40-fnOS V3.1.0
rootfs 部署 → **fnOS 完整启动：SSH :22 + Web :5666 中文登录页在线**，品牌已改写为
findx3。引导链 = K40 内核 Linux 7.2.2-alioth + 自研 Find X3 DTB + 原厂 recovery_dtbo，
recovery 分区 + BCB 维持开机自启（ColorOS 暂不可达，F.21 线刷包可整体恢复）。

### 内核格局（当前）

| 内核 | 状态 |
|---|---|
| **K40 7.2.2-alioth（生产中）** | fnOS 运行其上，rootfs modules 开箱即配 |
| 自研 7.2.0-fnos-findx3 | 曾完整验证（v18/v19/v21），已被 K40 链替代 |
| omnipha 7.3.9（本仓库 CI） | **升级/参考通道**：编译产物 Image/dtb/modules 全套现成；阶段 4 写 S6E3HC3 面板驱动时，树内有 cph2207 的 panel-amb655x 范式可参考 |

### 剩余工作（主项目清单）

1. fnos_vol 存储池 Web 初始化（用户操作）
2. Wi-Fi (QCA6390/ath11k) 实测——固件已在 rootfs 内（ath11k/QCA6390/hw2.0 ✓）
3. S6E3HC3 面板驱动（屏幕点亮，阶段 4，最大工作量）——**骨架已开工**，见下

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
