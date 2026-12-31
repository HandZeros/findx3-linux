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

## 当前卡点与 CI 内置对策

bring-up 日志（2026-12-31 第二十三节）确认：主线 DTB 缺 `/__symbols__`，ABL 套 stock
dtbo（entry27）时 172 个 fixup 全部失败。CI 已内置对策：

- dtb 用 `DTC_FLAGS_sm8250-oppo-findx3 += -@` 编译（产出自带 `/__symbols__`）
- 构建后校验 `/__symbols__` 存在，缺失即构建失败
- 本地用 `tools/overlay-dryrun.sh <our.dtb> <stock-dtbo.img>` 枚举 entry27 引用而
  我们 DTS 缺失的 label 清单，在 DTS 里补同名标签，直到缺失 = 0

## 风险红线（与主项目一致）

- 前三阶段绝不 `fastboot flash` 任何分区，只 `fastboot boot`
- 阶段 3 起写 userdata（sda11）会清空手机数据，执行前需单独授权与备份确认
- 专有固件、EFS、分区镜像一律不入库

## 资料来源

- 主项目 findx3-fnos（方案 / bring-up 日志 / 工具 / 真参数 DTS）
- omnipha/linux-qualcomm-sm8250（内核基线升级通道，pmOS sm8250 后续树）
- oppo-source/android_kernel_modules_and_devicetree_oppo_sm8250（原厂面板 DTS：S6E3HC3）
- roymecat/android_kernel_oppo_sm8250-findx3（原厂 4.19 内核，项目 20061）
