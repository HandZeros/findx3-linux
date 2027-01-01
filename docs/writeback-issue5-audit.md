# P1 #1：K40-fnOS V3.2.0 Issue #5 写回稳定性补丁审计（离线，2027-01-02 02:40）

来源：隔壁 `docs/TODO.md` P1 #1 与 K40-fnOS V3.2.0 发布说明「内核 #16，集成 Issue #5
jbd2/ufshcd/md-llbitmap 写回修复」（持续大文件写入约 2 GiB 后失去响应并异常重启）。
对照基线：`omnipha/linux-qualcomm-sm8250` pin `5d069c442e8724d8987a2207741a25f22f7c60df`（7.3.9），
我方 `kernel-configs/findx3_defconfig` 与 CI `SKIP_MODULES=1`。

## 结论速览

| 补丁 | 7.3.9 是否已含 | Find X3 运行时影响 |
|---|---|---|
| `fs/jbd2/checkpoint.c`：`journal_shrink_one_cp_list()` 按 `nr_to_scan` 精确扣减、busy checkpoint 跳过继续扫描 | **已含** | 无需移植 |
| `drivers/ufs/core/ufshcd.c`：等待前 `__set_current_state(TASK_UNINTERRUPTIBLE)` | **已含** | 无需移植 |
| `drivers/md/md-llbitmap.c`：`llbitmap_suspend_timeout()` 超时路径补 `wake_up()` | **未含** | 当前 `CONFIG_BLK_DEV_MD=m` + `SKIP_MODULES=1` → `md-mod.ko` 不产出/不加载，实际不受影响；如需 built-in MD 再启用 |

## 逐项证据

### 1. `fs/jbd2/checkpoint.c` — 已含
`journal_shrink_one_cp_list(struct journal_head *jh, enum jbd2_shrink_type type,
unsigned long *nr_to_scan, bool *released)`：
- 循环内 `if (nr_to_scan) (*nr_to_scan)--;` 对每颗被扫描的 buffer 精确扣减；
- `ret = jbd2_journal_try_remove_checkpoint(jh); if (ret < 0) { if (type == JBD2_SHRINK_BUSY_SKIP) goto next; break; }`；
- 循环条件 `while (jh != last_jh && (!nr_to_scan || *nr_to_scan));`
与 K40 Issue #5 描述完全一致。

### 2. `drivers/ufs/core/ufshcd.c` — 已含
`ufshcd_devfreq_target()` 等待循环内第 1320 行：
```c
__set_current_state(TASK_UNINTERRUPTIBLE);
io_schedule_timeout(msecs_to_jiffies(20));
```
与 Issue #5 描述一致。

### 3. `drivers/md/md-llbitmap.c` — 未含（但当前不加载）
omnipha 7.3.9 第 1107–1120 行：
```c
static int llbitmap_suspend_timeout(struct llbitmap *llbitmap, int page_idx)
{
	struct llbitmap_page_ctl *pctl = llbitmap->pctl[page_idx];

	percpu_ref_kill(&pctl->active);

	if (!wait_event_timeout(pctl->wait, percpu_ref_is_zero(&pctl->active),
			llbitmap->mddev->bitmap_info.daemon_sleep * HZ)) {
		percpu_ref_resurrect(&pctl->active);
		return -ETIMEDOUT;
	}

	return 0;
}
```
超时分支 `percpu_ref_resurrect()` 后缺少 `wake_up(&pctl->wait);`，而
`llbitmap_raise_barrier()`（1096 行）正等待 `!percpu_ref_is_dying(&pctl->active)`；
调用者 `llbitmap_daemon_work()` 1372 行超时后仅 `pr_warn` + `continue`。
这正是 K40 的第三处修复点，但：
- `findx3_defconfig` 为 `CONFIG_MD=y`、`CONFIG_BLK_DEV_MD=m`；
- CI 设 `SKIP_MODULES=1`，仅替换 `Image`，不产出/不安装 `md-mod.ko`；
- 即内核中不存在 `md-llbitmap` 代码路径，Find X3 fnOS 亦未使用 mdadm 阵列。

## 现成补丁草案（未接 CI）
`scripts/inject-writeback.sh` 已写好锚点唯一、幂等的注入脚本，只补
`wake_up(&pctl->wait);`。**不建议为当前 v50 镜像触发 CI**（会浪费约 17 分钟且
运行时无收益）；若未来把 `CONFIG_BLK_DEV_MD=y` 内建，则在同一 CI 注入该脚本即可。

## 给隔壁的建议
TODO P1 #1 可标记为「7.3.9 已含 2/3，第三项 md-llbitmap 因模块未内建而不适用，
无需改动当前内核」。如仍要做大文件写入压测，关注 jbd2/ufshcd 侧即可。
