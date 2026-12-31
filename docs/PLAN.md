# OPPO Find X3（PEDM00 / OP4E5D / 项目 20061）主线 Linux 移植方案

> 参考项目：omnipha/linux-qualcomm-sm8250（Linux 7.3.x，SM8250/865+/870 主线内核树）
> 状态：方案制定于 2026-12-31。设备 BL 已解锁（verifiedbootstate=orange），无 root。

## 0. 核心结论

1. omnipha 仓库**没有** Find X3 的设备树。已实测能跑通的最近机型是
   **OPPO Find X3 Neo（CPH2207/hima，骁龙 865）**：`fastboot boot` 启动、Debian 13
   rootfs、USB NCM+SSH、Wi-Fi(QCA6390/ath11k)、GPU、屏幕(AMB655X 面板)、触摸均已完成。
2. 因此 Find X3 的移植 = 复用该仓库的 SoC 底座 + **为 findx3 编写新设备树**
   + 提取本机固件 + （难点）为三星 S6E3HC3 面板写主线驱动。
3. 好消息：BL 已解锁，可以用 `fastboot boot`（临时从内存启动，**不刷写任何分区**）
   反复测试内核，失败即断电回 Android，风险可控。

## 1. 设备事实（实测于 2026-12-31，详见 facts.md）

- 型号 PEDM00（国行 Find X3），设备代号 OP4E5D，社区代号 findx3，项目号 20061
- SoC：SM8250-AC（骁龙 870），Android 13 / ColorOS V13.0.0（PEDM00_11_F.21）
- 8GB RAM，UFS 3.1，A-only（单分区槽）布局：boot=sde11、dtbo=sde19、
  super=sda10（动态分区，Android 本体）、userdata=sda11（约 221G）
- 屏幕：三星 S6E3HC3，1440×3216，DSC，命令模式，4-lane DSI（原厂面板 DTS 已定位）
- 无 root：adb shell 无法读取块设备与 /proc/device-tree/soc

## 2. 关键资料（已就位或已定位）

| 资料 | 位置 | 用途 |
|---|---|---|
| 主线内核树 | `src/linux-qualcomm-sm8250`（omnipha，Linux 7.3.9） | SoC 底座、defconfig |
| 参考 DTS | `porting/reference/sm8250-oppo-cph2207.dts` | findx3 DTS 的模板（内存保留、USB 起步姿势） |
| OPPO 官方 4.19 内核（含 20061 DTS） | github.com/roymecat/android_kernel_oppo_sm8250-findx3（oppo-source 官方源码的转载） | 原厂内存映射、regulator、GPIO、面板时序 |
| OPPO 官方 DT/模块仓库 | github.com/oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250（分支 oppo/sm8250_s_12.1） | 面板 dtsi（S6E3HC3）、触摸、充电节点 |
| cph2207 实测状态 | omnipha 仓库 Documentation/cph2207/STATUS.md | bring-up 顺序与已知坑 |
| 本机原厂 boot/dtbo | 需从 ColorOS 完整 OTA 包提取（PEDM00_F.21 全量包）或通过 root/临时 recovery 导出 | 确认 Find X3 实际使用的 DTB/DTBO 编号与内容 |

## 3. 分阶段计划

### 阶段 0：准备与备份（只读，不改手机）
- [x] adb/platform-tools 就位；设备属性已采集
- [ ] 下载 PEDM00 完整 OTA 包并提取 boot.img / dtbo.img（不改机，仅做分析）
- [ ] 反编译原厂 dtbo，记录 Find X3 的 DTB/DTBO 编号、内存保留、轨电压、USB/面板/触摸节点
- [ ] 建议用户自行保留一份可回滚手段：ColorOS 全量包 + OPPO 线刷/9008 救砖工具（EDL 是最后保险）

### 阶段 1：编译环境
- 本机 WSL 被安全策略禁用，两条路：
  - 推荐：GitHub Actions（免费 x86_64 runner，LLVM 全套装好即用），产出 Image/dtb + boot.img
  - 或者：你在安全中心解禁 wsl.exe 后我本地装 Ubuntu-24.04 + clang/LLVM 编译
- 编译命令见 build.sh（omnipha_sm8250_defconfig + LLVM=1）

### 阶段 2：首次点亮（不刷机）
- 仿照 cph2207：先做 **USB-only DTS**（仅 USB2 peripheral + ramoops + 内存保留），
  配 initramfs 救援环境：USB NCM 网卡 + SSH（172.16.42.1）+ 固定网关
- `fastboot boot boot.img` 启动；adb/串口/ramoops 三路看日志
- 验收：Linux 起来、SSH 可连、UFS 挂载成功 → 转入阶段 3

### 阶段 3：Debian rootfs（清 userdata，需你确认后执行）
- Debian 13 arm64 rootfs 解到 userdata（sda11，ext4）——**会清空 Android 用户数据**
- initramfs 改为挂载 /dev/sda11 做 root；systemd + openssh-server
- 验收：重启可复现进入 Debian = usable-server

### 阶段 4：屏幕与触摸（工作量最大）
- 写 S6E3HC3 主线面板驱动（DSI 命令模式 + DSC + 背光），参考
  cph2207 的 panel-amb655x 集成方式与原厂 panel dtsi 的时序/上电序列
- 触摸 IC 待从原厂 DTS 确认后选型主线驱动
- UI：keel/phosh 或纯 XFCE，均可在 Debian 上装

### 阶段 5：其余外设（按需）
- Wi-Fi/BT：确认芯片（cph2207 是 QCA6390→ath11k）；固件从原厂 vendor 分区/OTA 提取
- 充电与电量计：PM8150B（cph2207 此项也是红的，omnipha #25，可蹭上游修复）
- GNSS、NFC、传感器、音频、modem：modem 是普遍难点（omnipha #15）

## 4. 风险与红线

- **不刷任何分区**是前三个阶段的红线；一切用 `fastboot boot`。
- OPPO 机型有 oplus_sec/防回滚机制，乱刷 super/vbmeta 可能导致不可回退——绝不动。
- 阶段 3 起 userdata 会写 ext4，先做完整 OTA 备份留底。
- Find X3 无 TWRP 官方维护的话，救砖依赖 9008（EDL）+ 深度测试线的授权，务必先留后路。

## 5. 你需要拍板的事

1. 目标形态：先做无屏 SSH 服务器（最快），还是必须屏幕+触摸+UI？
2. 阶段 3 会清空 userdata（照片/应用全没），接受吗？
3. 编译环境走 GitHub Actions 还是解禁 WSL？
4. 允许我下载 PEDM00 完整 OTA 包（约 4~5GB）用于提取原厂 boot/dtbo 吗？
