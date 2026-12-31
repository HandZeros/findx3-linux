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
device/sm8250-oppo-findx3.dts    # 真参数 DTS（源自 findx3-fnos B2，原厂 dtb/dtbo entry27 提取）
kernel-configs/findx3_defconfig  # 固化配置（B1 G0b PASS 的 88 项零偏差版）
initramfs/                       # B3 救援 initramfs（USB NCM 172.16.42.1 + telnetd + 按键记录）
boot/build_boot.sh               # header v2 打包（自研 mkbootimg.py，原厂 boot 往返校验过）
tools/mkbootimg.py|fdt.py|tty.py # 主项目工具链
tools/overlay-dryrun.sh          # 离线枚举 stock dtbo entry27 __fixups__ 缺失 label（本地跑，勿提交备份镜像）
docs/                            # params-from-dtbo.md（参数提取记录）、PLAN/facts（独立调研存档）
.github/workflows/build.yml      # CI 流水线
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

## 里程碑（2027-01-01 00:00 更新）

**主线内核已在真机完整跑通**（主项目 bring-up-log 第二十八/二十九节）：

- v17：主线 7.2.0 内核 + **原厂 4.19 DTB** → 死。证明主线内核必须配主线 DTB。
- **v18：主线 7.2.0 内核 + 自研主线 DTB + v16 initramfs + 原厂 recovery_dtbo → 完整跑通**：
  COM5 ACM shell、UFS 全枚举（sda1..sda11）、8GB 内存正确、RNDIS 172.16.42.1 在线、
  ABL 选中自研 DTB（dtb_idx=0）。DTB 修正参数取自本仓库 `docs/params-from-dtbo.md`。
- **v19（当前基准）**：修复 ramoops 重复注册（-EEXIST），pstore 可用，8 核在线、
  cpufreq 工作、gadget acm+rndis 正常、devtmpfs 在（misc 可写）。复位 13s 出 RNDIS+ACM。
- v17→v18 的唯一差别就是 DTB；overlay stub 符号注入路线确认有效。

### 遗留问题（优先级序，来自主项目盘点）

1. 显示 -110：S6E3HC3 面板驱动未写（最大工作量项）
2. remoteproc 固件缺失：adsp/cdsp/slpi .mbn 需从原厂 vendor 分区提取
3. wlan/bt 节点缺失：芯片待确认后补 DTS
4. simple-framebuffer -ENOMEM：cont_splash 保留属性需按原厂核对
5. PMIC/SPMI -5：只影响 PMIC 型号识别，供电正常
6. cpufreq-dt -17：备用驱动注册冲突，qcom-cpufreq-hw 实际工作

### CI 的下一阶段角色

- **modules.tar.gz 已加入产物**（rootfs 写入 /lib/modules 用）
- 主项目进入 rootfs 阶段（B8：userdata 拆 fnos_root + fnos_vol）后，若试用 7.3.9 基线，
  本仓库的 Image/dtb/modules 三件套可直接组装进 p10 模板镜像

## 风险红线（与主项目一致）

- 前三阶段绝不 `fastboot flash` 任何分区，只 `fastboot boot`
- 阶段 3 起写 userdata（sda11）会清空手机数据，执行前需单独授权与备份确认
- 专有固件、EFS、分区镜像一律不入库

## 资料来源

- 主项目 findx3-fnos（方案 / bring-up 日志 / 工具 / 真参数 DTS）
- omnipha/linux-qualcomm-sm8250（内核基线升级通道，pmOS sm8250 后续树）
- oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250（原厂面板 DTS：S6E3HC3）
- roymecat/android_kernel_oppo_sm8250-findx3（原厂 4.19 内核，项目 20061）
