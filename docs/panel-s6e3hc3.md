# B4：S6E3HC3 面板驱动骨架（2027-01-01）

> **状态（2027-01-01 14:05）**：CI 构建 #7 全绿 —— 面板驱动与完整 msm 显示栈已内置进 Image
> （`drivers/gpu/drm/msm` 113 个对象进 vmlinux），dtb 含 panel 节点；产物 `findx3-build-7`
> （231.4 MB）待上板验证（见第 3 节）。

目标：给 OPPO Find X3（PEDM00 / 项目 20061，SM8250）点亮三星 **S6E3HC3** 1440×3216
DSC 命令模式 DSI 面板写主线驱动。本文件记录骨架的硬件事实来源、器件接线、代码覆盖范围、
上板验证清单与已知风险。

## 1. 硬件事实（全部来自原厂资料，非猜测）

| 项目 | 值 | 来源 |
|---|---|---|
| 面板 | Samsung S6E3HC3，1440×3216，4-lane，cmd mode + DSC 1.1 | 原厂面板 DTSI `dsi-panel-oplus20061-samsung-1440-3216-dsc-cmd.dtsi`（oppo-source 仓库 `19805/`） |
| 时序（120 Hz） | 1440×3216，hfp 100 / hbp 48 / hpw 12，vbp 500 / vfp 500 / vpw 20，clockrate 1452 MHz | 同上 `timing@sdc_wqhd_120` |
| DSC | 2 slice × 720×67，slice-per-pkt 2，8 bpc / 8 bpp，block pred on，PPS 89 字节 | 同上 `qcom,mdss-dsc-*` 与 `0x9E` PPS |
| 物理尺寸 | 71 × 157 mm | 同上 `qcom,mdss-pan-physical-*-dimension` |
| 亮度 | DCS 0x51 11-bit（0x7FF），0x53 = 0x28 | 同上 on-command |
| reset gpio | **TLMM 75**（低有效） | stock dtb `pmx_sde/sde_dsi_active` → `gpio75` |
| vout gpio | **TLMM 8** | stock dtb `pmx_sde/panel_vout_active` → `gpio8` |
| TE / VSYNC | **TLMM 66**（`mdp_vsync`） | 原厂 dtbo `qcom,dsi-display-primary:qcom,platform-te-gpio` = 66 |
| te-esd / vddr-aod-en | TLMM 109 / 139（ESD/AOD 用，骨架未接） | 原厂 dtbo `qcom,mdss_dsi_oplus20061_*:qcom,platform-panel-te-esd-gpio` / `...vddr-aod-en-gpio` |
| vddio | **1.8 V** → `pm8150_l14`（`vreg_l14a_1p8`） | 原厂 dtbo `__fixups__`: `pm8150_l14 -> qcom,dsi-display-primary:vddio-supply` |
| vout | **1.28 V** → `L2C`（`pm8150a_l2`，`vreg_l2c_1p2`） | 同上 `L2C -> vout-supply`；原厂 supply 表 min/max = 1 280 000 µV |
| vdd | **3.2 V** → `pm8150a_l11`（`vreg_l11c_3p2`） | 同上 `pm8150a_l11 -> vdd-supply`；原厂 OPPO supply 表 = 3 200 000 µV |
| 供电顺序 | 原厂 supply 表顺序：vddio → vout → vdd | 原厂 `dsi_panel_pwr_supply` 表项 0/1/2 |
| 复位序列 | `<1 10>, <0 5>, <1 10>` ms | 原厂面板 DTSI `qcom,mdss-dsi-reset-sequence` |

解析工具：`tools/scan_dtbo.py`（`fdt.py` 修正了非 4 字节对齐 FDT 的 padding 对齐 bug），
可直接从 `C:/FindX3_Backup/partitions/dtbo.img` 复现上述 dtbo 字段。

## 2. 本次改动清单

### 2.1 新驱动 `kernel/panel-s6e3hc3/panel-samsung-s6e3hc3.c`
- 模型：主项目已实测的 `panel-samsung-amb655x.c`（同厂框架、同 SoC、同 msm DSI host 命令模式路径）。
- compatible：`samsung,s6e3hc3`；Kconfig `DRM_PANEL_SAMSUNG_S6E3HC3`（由 CI 注入内核树）。
- 覆盖：120 Hz 单时序、DSC、三段供电、复位、原厂 on/off 命令序列（原样翻译自原厂 120 Hz
  `qcom,mdss-dsi-on-command`）、DCS 11-bit 背光（max 2047）。
- 未覆盖（下一阶段）：90/60 Hz 与 ADFR 动态切帧、AOD/LP1、ESD 读回自检、亮度曲线/DC 调光、
  OPPO 私有 pxlw 软 iris 等。

### 2.2 DTS `device/sm8250-oppo-findx3.dts`
- 新增 `&mdss_dsi0`（`vdda-supply = vreg_l9a_1p2`）+ `panel@0` 节点 + `&mdss_dsi0_out`
  （4 lane）+ `&mdss_dsi0_phy`（`vdds-supply = vreg_l5a_0p88`）。
- tlmm 新增 pinctrl：`panel_reset_default/suspend`（gpio75）、`panel_vout_default/suspend`（gpio8）、
  `panel_vsync`（gpio66，function `mdp_vsync`）。
- **`&dispcc` 由 disabled 改为 okay**：此前 USB-only 阶段关着，mdss 拿不到显示时钟，是 v19
  "`msm-mdss probe failed -110`" 的原因之一。
- **`framebuffer0` simple-framebuffer 置 disabled**，`stdout-path` 改 `serial0`，让 msm DRM
  独占显示；要退回 ABL splash 缓冲时把 `status` 改回 `okay` 即可。
- 稳压器按原厂值修正：`vreg_l2c_1p2` 1.2→**1.28 V**；`vreg_l11c_3p3` 3.296→**3.2 V**
  （标签改名 `vreg_l11c_3p2`）。

### 2.3 defconfig `kernel-configs/findx3_defconfig`
- 新增 `CONFIG_DRM_PANEL_SAMSUNG_S6E3HC3=y`。
- **`# CONFIG_QCOM_OCMEM is not set`**（关键修复，2027-01-01 构建 #6 失败后定位）：
  `QCOM_OCMEM` 在 `ARCH_QCOM` 上 `default m`，而 `DRM_MSM` 的依赖写作
  `depends on QCOM_OCMEM || QCOM_OCMEM=n`，OCMEM=m 时该表达式为 m，于是
  `CONFIG_DRM_MSM=y` 被 kconfig 静默降级为 `=m`（构建 #4 日志里 `LD [M] .../msm.ko` 可证）——
  **CI 的 Image 一直不含内置 msm 显示栈**，面板驱动以 `=y` 链接时报
  `undefined reference to drm_dsc_pps_payload_pack`（该符号在 drm_display_helper 模块里）。
  关掉 OCMEM 后 `DRM_MSM/DPU/DSI/DSI_7NM_PHY/DRM_DISPLAY_DSC_HELPER` 全部为 `=y` 进 Image。

### 2.4 CI `.github/workflows/build.yml`
- 新增 “Inject Find X3 panel driver” 步骤：调用 `scripts/inject-panel.sh`，把驱动拷进
  `drivers/gpu/drm/panel/` 并幂等追加 Kconfig/Makefile 条目（Kconfig 条目插在 `endmenu` 之前）。
- 新增两道校验：dtb 反编译必须含 `samsung,s6e3hc3` 与 `reset-gpios`；内核编译后必须满足
  `CONFIG_DRM_MSM/DPU/DSI/DSI_7NM_PHY/DRM_DISPLAY_DSC_HELPER/S6E3HC3` 全为 `=y`、
  `panel-samsung-s6e3hc3.o` 存在、`vmlinux` 里有 `s6e3hc3_probe`。

## 3. 上板验证清单（待主项目/你授权后）

1. `fastboot boot out/boot-fnos-test.img`（只临时启动）
2. 串口/ACM shell dmesg 检查：
   - `msm-mdss ae00000.display-subsystem` 不再 `-110`
   - `panel-s6e3hc3` 出现绑定日志、`drm` 注册成功（`/dev/dri/card0`）
   - `[drm] Initialized msm` 与 `fb0: msmdrmfb`
3. `/sys/class/backlight/*/brightness` 可调、`/dev/fb0` 存在；`cat /dev/urandom > /dev/fb0` 看花屏
4. 屏幕无反应的排查序：
   - dmesg 里 DSI 命令超时 / PHY PLL 未锁 → 检查 dispcc 与 `vdda/vdds`
   - 面板无背光但 DRM 正常 → 检查 0x51/0x53 写入、L11(3.2 V)/L2C(1.28 V) 实际电压
   - 花屏但时序锁上 → DSC PPS / slice 参数（先比对原厂 0x9E 89 字节）

## 4. 已知风险与预案

| 风险 | 说明 | 预案 |
|---|---|---|
| GPU 在 DTS 里是 disabled | msm DRM 默认单 DRM 设备同时含 GPU；无 GPU 时理论上 KMS-only 仍可绑定（`msm_drm_init` 懒加载 GPU） | 若 `msm` 绑定失败，试内核参数 `msm.separate_gpu_kms=1`，或启用 `&gpu` + zap 固件 |
| `dispcc` 打开后可能影响功耗/挂起 | 之前刻意关着 | 只影响显示相关时钟；异常时先只开 `mdss_dsi0` 引用的时钟即可 |
| 背光在 `prepare` 后由 DCS 直接拉满 0x7FF | 骨架为看屏优先 | 后续接入 backlight 渐变/DC 调光 |
| ESD/AOD、90/60 Hz 未实现 | 面板只跑 120 Hz 静态帧 | 先亮屏再逐项补 |
| `L2C`/`L11` 电压改动 | 按原厂面板 supply 表取值，与原 DTS 初稿（1.2 V / 3.296 V）不同 | 若引起其它外设异常（rail 共用），回退这两处只保留 1.2 V/3.296 V |
