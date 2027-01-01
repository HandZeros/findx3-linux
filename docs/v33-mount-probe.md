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

## 5. 关键观察：一直挂不上可能是因为 fs 从来没干净过

7.2.2（v22）跑 fnOS 之后每次都是 9008 强刷/复位，**从未正常 umount 关机**
→ fnos_root 的日志一直是 dirty（有未提交事务，挂载时必须 journal replay）。
7.3.9 死掉的那一步恰好落在 rw 挂载的恢复路径候选上。

### 5.1 零刷入验证（当前若仍在 v24 的 7.2.2 救援 shell 里，可直接做）

```sh
# 1) 让 7.2.2 重放日志并把 fs 干净卸载
mount -t ext4 -o rw /dev/sda11 /mnt/fnos; echo mount rc=$?
ls /mnt/fnos | head -5
sync
umount /mnt/fnos; echo umount rc=$?
# 2) 顺手把 fnos_root 超级块带出来解码（1024B，base64 约 1.4KB）
dd if=/dev/sda11 bs=1024 skip=1 count=1 2>/dev/null | busybox base64
```

- 第 1 步成功走完 = fs 现在 clean（`needs_recovery=0`）。
- 随后刷 v33 探针（或任何 7.3.9 镜像）：
  - **S7 rw 挂载变成 rc=0** → 实锤 7.3.9 的 **journal replay / 恢复路径** 有 bug；
    干净 fs 可以进 fnOS（下一步：直接用 7.3.9 正常镜像启动验证；长期办法是正常关机保持 clean，或上报 / 修 replay 路径）
  - **S7 仍死** → 不是日志恢复，回看 S5/S6：若 ro 就死则是 ext4 fill_super/读路径；若 ro 过、noload 过、rw 死，则是孤儿清理/配额/写路径
- 第 2 步的 base64 贴出来即可用 `python3 -c` 解码成 sb.bin，用 `tools/extract_probe.py` 的思路解特性
  （重点看：orphan_file / metadata_csum_seed / fast_commit / quota / orphan_present / needs_recovery）

### 5.2 若 fs 上确实有 orphan_file / 大量孤儿

7.3.9 新引入的 `ext4_put_ea_inode`（延迟 iput，`s_ea_inode_work` 延迟工作）、
`mmb`（挂 inode address_space 的 metadata buffer 跟踪，`ext4_handle_dirty_metadata`）
和 `s_writepages_rwsem`，代码里自带多条 "mount 期间 !SB_ACTIVE 时 iput →
write_inode_now → s_writepages_rwsem 与活动 jbd2 handle 死锁" 的修复注释；
说明这条路径在 7.3.x 里是刚改过、还在冒死锁的阶段。
若 5.1 证明是恢复路径问题，优先怀疑点就是这里（replay / orphan 清理期间某个
iput / write_inode_now 落到 s_writepages_rwsem 上）。

## 6. 判定表（合并 5.1 之后）

| 清日志后 S7 | S5(ro) | 结论 |
|---|---|---|
| 过 | 过 | journal replay 路径 bug；干净 fs 可用 7.3.9；后续：正常关机 + 报 bug |
| 死 | 过 | 非恢复路径，rw 专属路径；看 S6 (ro,noload) 与孤儿/配额 |
| 死 | 死 | fill_super 读路径或更底层（对照 S1/S3/S4 结果） |

## 7. POSTMORTEM（2027-01-01 16:20，以主项目 bring-up-log §45 为准）

**本探针的出发点（"7.3.9 死于 ext4 挂载"）是错的，v33-probe 已作废，不要再刷。**

真实根因有两条：
1. fnOS rootfs 是 usrmerge（`/lib -> usr/lib`），7.3.9 的 modules.tar.gz 解包把 `/lib`
   顶成了真目录 → `/lib/systemd/systemd` 没了 → `/sbin/init` 悬空 → chroot 时 ENOENT
   → init 脚本跑完 → PID1 退出 → kernel panic → panic=10 重启循环。
2. v33 重建 cpio 时 padding 漏算 110 字节头，条目错位 2 字节，内核解包失步（已修）。

v32 之所以"停在 v32: mounting"：mount 其实成功了，随后 chroot ENOENT → panic；
**panic 一发生用户态立刻冻结**，0.5s 后的 dump1 无机会写 → 只剩 "mounting" 前的内容，
被误读成 mount 冻结。7.3.9 救援 shell 里 mount(ro/noload/rw)/bind/tmpfs/dump 循环实测全正常。

教训：**"最后一条 kmark 之后 0.5s 没 dump" 不能区分"硬锁死"与"panic/重启"**——panic 冻住用户态
的效果一模一样。以后靠 dmesg 落盘定位时，要么把落盘循环改成 panic_notifier / pstore，
要么在 dmesg 里加一行防重 `echo p > /proc/sysrq-trigger` 之外的独立见证（如
`panic_print=0x1ff` 打开 panic 打印 + console 截屏）。

第 3~6 节保留作为推理过程记录（含 7.3.9 ext4 metadata_bhs / s_writepages_rwsem 新机制的源码对比，
若日后真遇到挂载死锁可复用）。
