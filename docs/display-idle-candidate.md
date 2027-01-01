# 显示侧候选修复（P0 #2 / #3，未推 CI；不占用 vNN 编号）

> 命名说明：隔壁已把 v48/v49 用于 USB OTG，因此本文件不占用 vNN 编号，统称
> **display-idle-candidate**。两份补丁相互独立，基于 omnipha 7.3.9 pin
> `5d069c442e8724d8987a2207741a25f22f7c60df`，已核对锚点唯一性；**尚未合入 CI**，
> 待隔壁 v48 OTG 实机验证结束后按需启用。

## 根因回顾

1. **偶发 `bl_power=1` / `brightness=0` 黑屏（P0 #3）**
   - `dpu_encoder.c` 中 `IDLE_TIMEOUT = 58ms`，SM8250 catalog `caps->has_idle_pc = true`，
     所以 `dpu_encoder_init()` 将 `dpu_enc->idle_pc_supported = true`。
   - 静止 58ms 无新帧即进入 `ENTER_IDLE` → cmd-mode `_dpu_encoder_resource_disable()`
     关闭 DSI 资源与背光；`findx3-backlight-watch.timer`（20s）能恢复，但属于治标。
2. **`[drm:dpu_encoder_resource_control:904] invalid parameters`**
   - 904 行条件为 `!drm_enc || !drm_enc->dev || !drm_enc->crtc`；
     `dpu_encoder_off_work()` 在 `crtc` 解绑后仍调用 `resource_control(ENTER_IDLE)`，
     属 benign 延迟关屏竞态，非背光关断原因，可只记录不修。
3. **`dsi_err_worker: status=4` 每 ~8.7s（P0 #2）**
   - `status` 是 `msm_host->err_work_state` 位掩码，`0x4 = DSI_ERR_STATE_FIFO`，
     由 `dsi_fifo_status()` 在 `REG_DSI_FIFO_STATUS` 非零时置位；未置 `0x8`
     `DSI_ERR_STATE_MDP_FIFO_UNDERFLOW`，因此不触发 `dsi_sw_reset`，与画面正常一致。
   - 1440×3216 DSC cmd-mode 下 `0x100/0x200`（CMD_DMA_FIFO RD/WR watermark reach）
     周期置位属正常水位提示，但需读一次原始寄存器值才能定准，避免掩盖真实错误。

## 补丁 1：禁用 cmd-mode 58ms idle power collapse

文件：`drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c`，`dpu_encoder_init()` 约 2647 行。

```diff
--- a/drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c
+++ b/drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c
@@ -2647,8 +2647,9 @@
 	DPU_DEBUG("dsi_info->num_of_h_tiles %d\n", disp_info->num_of_h_tiles);
 
 	if (disp_info->intf_type != INTF_WB)
-		dpu_enc->idle_pc_supported =
-				dpu_kms->catalog->caps->has_idle_pc;
+		/* Find X3 S6E3HC3 cmd-mode panel: disable 58ms idle power
+		 * collapse to avoid sporadic DSI resource disable / bl_power=1. */
+		dpu_enc->idle_pc_supported = false;
 
 	mutex_lock(&dpu_enc->enc_lock);
 	for (i = 0; i < disp_info->num_of_h_tiles && !ret; i++) {
```

- 效果：`ENTER_IDLE` 不再关 DSI/背光资源；不动 DTB、显示链路与 ABL 187/187 fixup。
- 代价：静止时 DSI 电源不断，功耗略增；对插电/桌面/FnOS 使用场景可接受。

## 补丁 2：`dsi_fifo_status()` 限频打印原始 FIFO 状态

文件：`drivers/gpu/drm/msm/dsi/dsi_host.c`，`dsi_fifo_status()` 约 1633 行。

```diff
--- a/drivers/gpu/drm/msm/dsi/dsi_host.c
+++ b/drivers/gpu/drm/msm/dsi/dsi_host.c
@@ -1633,6 +1633,8 @@
 
 	status = dsi_read(msm_host, REG_DSI_FIFO_STATUS);
 
+	pr_err_ratelimited("dsi_fifo_status: raw=0x%08x\n", status);
+
 	/* fifo underflow, overflow */
 	if (status) {
 		dsi_write(msm_host, REG_DSI_FIFO_STATUS, status);
```

- 只加打印、不改判定，避免掩盖真实错误；`pr_err_ratelimited` 在 `dsi_host.c` 上下文中可用
  （该文件已大量使用 `pr_err`）。
- 若实测 `raw` 恒为 `0x100`/`0x200` 的子集，可后续把纯 watermark 位从 error 判定中排除，
  彻底消除 `dsi_err_worker` 周期告警。

## 启用方式（CI 注入脚本草案，未落盘到 scripts/）

在 `.github/workflows/build.yml` 的 `Inject Find X3 Synaptics S3908 report-config fix`
之后加一步，运行以下脚本（或把两份补丁内联为 `patch -p1`）：

```bash
#!/usr/bin/env bash
set -euo pipefail
KD="${1:?kernel dir}"
cd "$KD"
python3 - <<'PY'
from pathlib import Path

p = Path("drivers/gpu/drm/msm/disp/dpu1/dpu_encoder.c")
s = p.read_text(encoding="utf-8")
old = ("\tif (disp_info->intf_type != INTF_WB)\n"
       "\t\tdpu_enc->idle_pc_supported =\n"
       "\t\t\t\tdpu_kms->catalog->caps->has_idle_pc;\n")
new = ("\tif (disp_info->intf_type != INTF_WB)\n"
       "\t\t/* Find X3 S6E3HC3 cmd-mode panel: disable 58ms idle power\n"
       "\t\t * collapse to avoid sporadic DSI resource disable / bl_power=1. */\n"
       "\t\tdpu_enc->idle_pc_supported = false;\n")
assert s.count(old) == 1, "dpu_encoder anchor mismatch"
p.write_text(s.replace(old, new), encoding="utf-8")

p2 = Path("drivers/gpu/drm/msm/dsi/dsi_host.c")
s2 = p2.read_text(encoding="utf-8")
old2 = '\tstatus = dsi_read(msm_host, REG_DSI_FIFO_STATUS);\n\n\t/* fifo underflow, overflow */\n'
new2 = ('\tstatus = dsi_read(msm_host, REG_DSI_FIFO_STATUS);\n\n'
        '\tpr_err_ratelimited("dsi_fifo_status: raw=0x%08x\\n", status);\n\n'
        '\t/* fifo underflow, overflow */\n')
assert s2.count(old2) == 1, "dsi_host anchor mismatch"
p2.write_text(s2.replace(old2, new2), encoding="utf-8")
PY
```

CI 校验建议（沿用 v43/v47 的字符串校验方式，避免 static inline 无符号问题）：
`strings "$KD/vmlinux" | grep -q "dsi_fifo_status: raw=0x"`。

## 装配注意

- DTB 必须继续沿用已验证的 `v46.dtb` / `v48.dtb`（187/187 fixup、195 符号），
  **不要换 CI 源码 DTB**（缺 174 个 ABL `__fixups__` label，会跳 logo 重启）。
- 镜像只替换 kernel 段，header `os_version@44` 用 `tools/assemble_boot_img.py`（已修复保留原始字）对齐基底。
