# P2 摄像头 sensor 线索（F.21 vendor.img 离线扫描 + 主线驱动盘点）

> 2027-01-02 18:55 离线整理，未接触设备。对应 `docs/p2-hardware-inventory.md` 中
> 「四摄 sensor 型号不在 boot.img/dtbo.img 明文中」的遗留项。

## 1. 官方规格（OPPO Find X3 / PEDM00）

- 后置四摄：
  - 5000 万像素广角主摄：**Sony IMX766**（1/1.56"，f/1.8，OIS）
  - 5000 万像素超广角：**Sony IMX766**（1/1.56"，f/2.2，110.3°，自由曲面镜片）
  - 1300 万像素长焦：f/2.4（5× 混合变焦；vendor 侧对应 `s5k3m5` 库）
  - 300 万像素显微镜头：f/3.0，60×（vendor 侧对应 `gc5035` 配置名）
- 前置：3200 万像素（vendor 侧对应 `imx615` 库）

来源：OPPO 新闻稿（2021-03-11）与官方支持页（Find X3 Pro 页面，Find X3 标准版
同为 IMX766 双主摄 + 13MP 长焦 + 3MP 显微）。

## 2. vendor.img 扫描证据

脚本：`C:/FindX3_Backup/k73/scan_camera_vendor.py`（流式 64 MiB 块，11.19 GB 全扫，
约 9.5 分钟）。命中（次数 / 上下文）：

- `com.qti.sensor.*` 动态库清单（`so[58..61]`）：
  `odm/lib64/camera/com.qti.sensor.imx615.so`、
  `com.qti.sensor.s5k3m5.so`、`com.qti.sensor.imx616.so`、`com.qti.sensor.imx766.so`
- `camera_unit_config` / `camera_unit_feature_config` protobuf 相邻字符串含
  `gc5035 imx615 imx616 imx686 imx686_uw imx766 imx766_uw`（厂商相机配置集，
  可能混有同系列其它机型配置）
- 其它高频字符串：`imx471`(37)、`imx586`(36)、`imx766`(35)、`imx689`(30)、
  `hi846`(26)、`s5k3m5`(25)，其中多数是通用 HAL/算法库里的传感器名表，不能直接
  当作本机 BOM。

结论（按官方规格 + vendor 库清单交叉）：本机四摄/前摄大概率为
**IMX766（广角）+ IMX766（超广角）+ S5K3M5（长焦）+ GC5035（显微）+ IMX615（前摄）**，
最终需以设备 `/odm/lib64/camera/` 实际 `.so` 与 `/odm/etc/camera/` 配置为准。

## 3. 主线 7.3.9（pin `5d069c44…`）驱动盘点

`drivers/media/i2c/` 文件名匹配：

| 传感器 | 用途 | 主线驱动 | 备注 |
|---|---|---|---|
| IMX766 | 广角 + 超广角主摄 | **无** | 需移植 sensor 驱动（CCS/LMAC） |
| S5K3M5 | 长焦 13MP | `s5k3m5.c` 已有 | 可用 |
| GC5035 | 显微镜 3MP | `gc5035.c` 已有 | 可用 |
| IMX615 | 前摄 32MP | **无** | 需移植 |
| IMX616 / IMX686 | 同系列其它机型 | 无 | 本机未必使用 |

- 平台侧：`drivers/media/platform/qcom/camss/camss.c` 支持 `qcom,sm8250-camss`，
  CAMSS/CSID/CSIPHY/CCI 框架存在；`findx3_defconfig` 需开启 `CONFIG_MEDIA_CONTROLLER`、
  `CONFIG_VIDEO_QCOM_CAMSS`、对应 sensor 驱动与 `CONFIG_VIDEO_V4L2_SUBDEV_API` 等。
- 结论：摄像头 P2 的主要缺口不是平台，而是 **IMX766 / IMX615 sensor 驱动**
  与 DTB 的 CSIPHY（6 个）→ CCI（2 条）→ sensor 映射；K40-fnOS 的 libcamera
  软 ISP 路线可复用，但先把 sensor 驱动与 I2C 探测打通才有意义。

## 4. 下一步（待实机阶段）

1. 在 ColorOS 备份/vendor 分区确认 `/odm/lib64/camera/com.qti.sensor.*.so` 实际清单
   与 `/odm/etc/camera/*.xml|json` 中 cam id ↔ sensor 映射，锁定 BOM。
2. 实机 `i2cdetect` 扫 CCI 两条总线定位每个 sensor 的 7 位地址与 CCI master。
3. 评估 IMX766 / IMX615 驱动移植（优先 IMX766 主摄）；S5K3M5/GC5035 可先用现有驱动验证
   CAMSS 链路。
