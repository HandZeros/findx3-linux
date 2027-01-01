# v33 mount-probe：7.3.9 挂 fnos_root 就冻结——定位探针

日期：2027-01-01 15:30（porting 任务）

## 1. 读回的 dbg32（15:22）说明了什么

sda12 里读回的 560 块（2,293,760 B）只有一处有效数据：block 8 起一份 dmesg dump（67KB），
末尾是：

```
[ 1.900125] fnos-init: fs-mounted
[ 1.900327] fnos-init: v32-sde-hide-skipped
[ 1.902449] fnos-init: v32: rootdev-set
[ 1.903282] fnos-init: v32: node-exists
[ 1.903553] fnos-init: v32: mounting        ← 最后一条
（block 48 起全零：下一次 0.5s 落盘没有发生）
```

结论：v32 已把边界压到 **`mount -t ext4 -o rw /dev/sda11` 这一句**：kmark 打完
`mount-rc=` 之后的内容再没出现，且连 dump 循环的下一轮（t≈2.4s）都没落盘
→ 不是 mount 返回失败，而是**整机在 <0.5s 内冻结**（与"卡几十秒后看门狗复位"一致）。

v32 的 dump 循环（`dmesg`→`dd to sda12`→`sync`，0.5s 间隔）本身也刷了一次盘，
但它写完的内容能被读回，说明那一笔写+sync 当时是成功的。

## 2. 还没被拆开的疑点

| 疑点 | 依据 |
|---|---|
| 是 mount(ext4) 本身，还是**读 sda11** 本身 | v31（没走到 mount，仅在找 root）也在 1.87s 后 <0.5s 冻结，而 "v31-rootdev" kmark 从未出现 |
| rw 挂载（日志重放/孤儿清理）还是 ro 也会死 | v32 只做了 rw 一次，未试 ro / noload |
| 是不是这张 fs 特有 | 未试挂其它 ext4 分区（persist=sda2 / cache=sda6 / metadata=sda7） |
| dump 循环的后台 dd+sync 是否参与 | v31/v32 都带后台 dump 循环，v29diag（v24 init + fnos_rescue=1，无盘 I/O）则全程存活 |

## 3. v33 探针（纯离线构建，未刷）

`porting/diag/v33-probe/findx3-minboot-uart.img`（83,894,272 B，
sha256 `adef040c55c8068d5ac3a5a58ea6d8eac24e9af32c8e5c262697dc30ae6af76b`）

与 v32 的单变量差异：**只有 init**——

- 去掉后台 dump 循环（不再有并发 dd/sync 写 sda12）
- 每一步"先写标记（含 sync）→ 做这一步 → 写结果（含 sync）"，顺序执行
- 全过也绝不 chroot，写完 `S8 ALL PASSED` 后 idle

步骤（probe.log @ sda12 0x8000）：

| 步骤 | 动作 | 目的 |
|---|---|---|
| S0 | 盘点设备节点与工具 | 排除 env 差异 |
| S1 | 原始读 sda2 / sda12 / sde4 各 4K | 对照组：其它分区/其它 LUN 读是否正常 |
| S2 | `mount -t ext4 -o ro` 试挂 sda2 / sda6 / sda7 | 对照组：7.3.9 能不能挂别的 ext4 |
| S3 | 读 sda11 超级块(1K@1024)，存到 sda12@512K | 原始读 sda11 是否就死；同时拿到 fs 特性 |
| S4 | 顺序读 sda11 64MB | 大块读是否正常 |
| S5 | `mount -t ext4 -o ro /dev/sda11` | 只读挂载（不重放日志） |
| S6 | `mount -t ext4 -o ro,noload /dev/sda11` | 跳过日志加载的只读 |
| S7 | `mount -t ext4 -o rw /dev/sda11` | 预期死点（日志重放/孤儿清理/配额/写路径） |

判读（看 probe.log 最后一个 `Sx begin` / 缺哪个 `Sx done`）：

| 挂死步 | 含义 | 下一步 |
|---|---|---|
| S1（读 sda2/sda12/sde4） | 7.3.9 起来后任何盘读都死 → UFS 驱动/DTB 供电/时钟 | 回到 DTB 与 ufs 节点比对 |
| S1 过、S3 死 | 只读 sda11（指定分区）死 → 分区边界/UFS LUN 区域问题 | 用 blkdev 读该 LBA 区间验证 |
| S4 死 | 大块顺序读死 → 吞吐/调频/IOMMU | 打 ufs 调频/IOMMU 线索 |
| S5 死 | ext4 fill_super（无日志）就死 | 看 S3 存下的 sb 特性 |
| S5/S6 过、S7 死 | **日志重放/孤儿清理/配额/写路径** 是凶手 | 7.2.2 救援里跑 e2fsck -fy 清干净再试；或 ro 挂 + 清日志 |
| S2 死 | 别的 ext4 也挂不了 → ext4 通用配置问题（非本 fs） | 对比 K40 7.2.2 .config 与 findx3_defconfig 的 ext4/jbd2/quota 项 |
| S8 全过 | 单变量就是"后台 dump 循环并发 I/O" | 去掉 dump 循环后直接上 v34 正常启动 |

读取：探针刷入后等 1–2 分钟（死了或 idle 都行），刷 v24 的 7.2.2 救援，
在 COM 里 `dd if=/dev/sda12 bs=4096 count=560 of=/tmp/d.bin`（或 nc/base64 回传），
PC 上 `python porting/diag/extract_probe.py d.bin`。

## 4. 不刷机也能做的等价实验（用现有 v29diag 镜像的 7.3.9 shell）

v29diag = 7.3.9 + v24-debug init + fnos_rescue=1 → 直接进 COM 救援 shell（已验证存活）。
在 shell 里逐条手敲（每条后看回显，挂死就停在挂的那条）：

```sh
# 1) 原始读对照
dd if=/dev/sda2  bs=4096 count=1 of=/dev/null; echo rc=$?
dd if=/dev/sda12 bs=4096 count=1 of=/dev/null; echo rc=$?
# 2) 只读挂载别的 ext4 分区（对照）
mkdir -p /mnt/t
mount -t ext4 -o ro /dev/sda2 /mnt/t; echo rc=$?; umount /mnt/t
# 3) 原始读 sda11（超级块）
dd if=/dev/sda11 bs=1024 skip=1 count=1 | od -An -tx1 | head -4; echo rc=$?
# 4) 只读挂载 fnos_root（不重放日志）
mount -t ext4 -o ro /dev/sda11 /mnt/t; echo rc=$?
# 5) ro,noload
mount -t ext4 -o ro,noload /dev/sda11 /mnt/t; echo rc=$?
# 6) rw（预期死在这里，放最后）
mount -t ext4 -o rw /dev/sda11 /mnt/t; echo rc=$?
```

判定逻辑同第 3 节表格。注意：shell 是交互式，若怕丢现场，先把每步结果
`echo ... > /mnt/log` 外加 `dd if=/mnt/log of=/dev/sda12 bs=4096 seek=8 conv=notrunc; sync`。
