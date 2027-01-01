# v35 显示候选镜像（离线装配，未刷写）

> 状态：**离线产物，未上板**。按用户要求，本仓库不操作实机；等隔壁 `FindX3-fnOS` 空出设备后，由主项目侧决定刷写时机。

## 为什么需要合并而不是直接换 DTB

| DTB | `/__symbols__` | stock dtbo entry27 fixup | 显示链路 |
|---|---|---|---|
| v22（v34 现役） | 187 个 `/oplus_overlay_stubs` | **187 / 187** | 无 panel 节点，dsi/phy/dispcc disabled |
| CI #7 `sm8250-oppo-findx3.dtb` | 603 个真实符号 | **12 / 187**（缺 175） | 完整 S6E3HC3 链路 |

ABL 会对主 DTB 套原厂 dtbo entry27；直接换 CI #7 的 DTB 会缺 175 个 fixup。因此用 `tools/merge_display_dtb.py` 以 v22 DTB 为基底，只移植 B4 显示链路的最小改动。

## 镜像构成

| 段落 | 来源 | SHA256 / 说明 |
|---|---|---|
| Kernel | CI `findx3-build-7` 的 `Image`（`5d069c4`，62,962,176 B） | `c43977abc64ef5684e060d5986bd4dba4043ec2845e8b53926295b23b62f8411`；内置 `CONFIG_DRM_MSM=y`、`CONFIG_DRM_PANEL_SAMSUNG_S6E3HC3=y`、`drm_dsc_pps_payload_pack` |
| Ramdisk | `FindX3-fnOS/out/v34-initramfs.cpio.gz` | `186fa29603a33d27b48250069515553f0eb2bd65409d966b7a387052e30fb88d`（v34 干净启动版） |
| DTB | v22 + B4 显示链路合并（145,168 B） | `870b7e1d2c267d92f3918d90c35deae4ae53c3b9e0c92509755385091ed28b54` |
| recovery_dtbo | v34 模板（原厂） | 与 v34 一致 |
| cmdline | `console=tty0 loglevel=5 panic=10` | 与 v34 一致 |

- 产物：`C:/FindX3_Backup/k73/v35-display/findx3-v35-display-candidate.img`（= `findx3-fnos-boot.img`）
- 大小：85,721,088 B（< AVB 区 99,024,896 B 上限）
- SHA256：`dd7545ec0cd459f020ee811324acff1228b6ead5fa4f9ca48a9c247025fdbeed`

## 合并细节（`tools/merge_display_dtb.py`）

- 新增 8 个节点：`panel@0` + `port/endpoint` + 5 个 `panel-*-state` pinctrl 节点
- 补 rsc regulator phandle：`ldo14`=65723、`ldo2`=65724、`ldo11`=65725；按 B4 调整 `vout` 1.28V、`vdd` 3.2V
- `dsi@ae94000` / `phy@ae94400` / `clock-controller@af00000`(dispcc) → `status = "okay"`，补 `vdda-supply`/`vdds-supply`，`port@1/endpoint` 补 `data-lanes` + `remote-endpoint`
- `/chosen/framebuffer@9c000000` → `status = "disabled"`
- `/__symbols__` 保留全部 187 stub 符号，追加 8 个不冲突的真实显示符号（195 个）；`panel_vout_suspend` 与已有 stub 重名，已跳过（不影响 `panel-vout-suspend-state` 节点自身）
- 所有 10 个新 phandle（65723–65732）引用闭合性已逐项校验

## 校验结果

- `tools/overlay_dryrun.py --idx 27`：**187 / 187 可解析，缺失 0**
- 序列化后往返解析：1224 节点、459 phandle、195 符号，panel 与 regulator 属性全部符合 B4
- `mkbootimg.py` 段落回验：kernel/ramdisk/recovery_dtbo/dtb 与 header 尺寸字段全部一致

## 上板清单（等隔壁空出设备后）

1. 备用稳定版：v34 `121cca257aa5046e244c27dd47050ccaf7eb80e1a393746bfa93439a2258041b`（已验证 fnOS 上线）
2. 刷写：优先用隔壁已验证的 fnOS SSH 直刷 recovery 通道 `flash_from_fnos.py <img> [reboot]`（`/dev/sde26`，约 11.5s + 校验 4s）；或临时 `fastboot boot`
3. 验证：`dmesg | grep -i -E 's6e3hc3|msm_drm|dsi'` 看 panel probe；`ls -l /dev/dri/card0`；检查触摸设备节点
4. 首刷风险：面板驱动仍是骨架（120Hz 单时序 + 原厂 0x9E PPS），可能黑屏/花屏；如失败按 dmesg 调 `panel-samsung-s6e3hc3.c`，不影响 rootfs 与 v34 回退

## 上板结果（2027-01-01 17:04–17:50，隔壁 FindX3-fnOS §47/§48）

v35 已于 17:04 由隔壁刷入验证，并衍生出两个修正版，**屏幕已点亮**：

| 版本 | 改动 | 结果 |
|---|---|---|
| v35 `dd7545ec…` | 本镜像（CI #7 Image + 合并 DTB + v34 initramfs） | `/dev/dri` 不存在；`msm-mdss ... probe failed with error -22`，前一行 `Couldn't find UBWC config data for this platform!` |
| v36 `c2e1ebe9…` | 内嵌 DTBO entry27 root compatible 14 字节等长替换 `qcom,kona-mtp\0` → `qcom,sm8250\0\0\0` | UBWC 查表通过；`/dev/dri/card0`、`fb0: msmdrmfb`、`card0-DSI-1 = connected/1440x3216/enabled`、panel `samsung,s6e3hc3`，但写 `/dev/fb0` 测试条仍全黑 |
| v37 `fbe187fe…` | 内嵌 DTB `panel@0/reset-gpios` flag 1 字节 `GPIO_ACTIVE_LOW(1)` → `GPIO_ACTIVE_HIGH(0)` | `gpio75: out high` 释放复位，面板初始化与 PPS 无报错，**用户确认屏幕点亮** |

### 两个真根因（已固化进源码）

1. **UBWC root compatible 被 DTBO entry27 覆盖**：内核 `qcom_ubwc_config_get_data()` 按 root machine compatible 查表，SM8250 需 `qcom,sm8250`。ABL 套用 DTBO entry27 时把 root compatible 覆盖为 `qcom,kona-mtp` 等 → `-EINVAL` → MDSS probe -22。v36 等长补丁修正了内嵌 DTBO。
2. **面板复位极性**：原厂复位序列 `<1 10>,<0 5>,<1 10>` 是物理电平（高→低复位→高释放），驱动按 gpiod 逻辑值翻转，因此 DTS 必须标 `GPIO_ACTIVE_HIGH`。此前 `GPIO_ACTIVE_LOW` 使 `gpio75` 停在 `out low` 一直按住复位。已修正 `device/sm8250-oppo-findx3.dts` 第 656 行；`tools/merge_display_dtb.py` 也强制校正为 `GPIO_ACTIVE_HIGH(0)`。

### 当前遗留

- 触控未起：内核有 `CONFIG_INPUT_TOUCHSCREEN=y`、`CONFIG_TOUCHSCREEN_S6SY761=m`，但 `/sys/bus/i2c/devices/` 为空，DTS 尚无触控节点。线索：Samsung S6SY791 @0x48 或 Synaptics S3908 @0x4B（随批次），IRQ=GPIO39、RST=GPIO38。
- 开机默认 `fb0/blank=4`（POWERDOWN）、背光 409，需 unblank + 拉高 `ae94000.dsi.0/brightness` 到 2047 + `chvt 1`；可考虑做成开机自愈服务。
- `DSI PLL(0) lock failed` 早期一次告警；remoteproc slpi/cdsp/adsp 仍 offline（cdsp.mbn -22）。
