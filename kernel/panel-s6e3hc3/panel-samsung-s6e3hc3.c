// SPDX-License-Identifier: GPL-2.0-only
/*
 * Samsung S6E3HC3 1440x3216 DSC command-mode DSI panel.
 *
 * Found on OPPO Find X3 (PEDM00 / OP4E5D, project 20061), driven in vendor
 * kernels by "dsi-panel-oplus20061-samsung-1440-3216-dsc-cmd".
 *
 * Bring-up skeleton:
 *  - 120 Hz timing only (sdc_wqhd_120)
 *  - vendor init/exit sequence taken from the OPPO 4.19 panel DTSI
 *  - DSC 1.1, 2 slices of 720x67, 8 bpc / 8 bpp, block prediction on
 *  - DCS backlight (0x51, 11-bit, max 2047)
 *  - panel supplies: vddio 1.8V, vout 1.28V, vdd 3.2V
 *
 * The model is the mainline panel-samsung-amb655x driver (same vendor
 * framework, same SoC family / msm DSI host, already proven on sm8250).
 */

#include <linux/backlight.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/mod_devicetable.h>
#include <linux/module.h>
#include <linux/regulator/consumer.h>

#include <video/mipi_display.h>

#include <drm/display/drm_dsc.h>
#include <drm/display/drm_dsc_helper.h>
#include <drm/drm_mipi_dsi.h>
#include <drm/drm_modes.h>
#include <drm/drm_panel.h>
#include <drm/drm_probe_helper.h>
#include <drm/drm_crtc.h>

/* Encode signed 6-bit range_bpg_offset (negative values wrap to two's complement). */
#define DSC_BPG_OFFSET(x)	((u8)((x) & DSC_RANGE_BPG_OFFSET_MASK))

struct s6e3hc3 {
	struct drm_panel panel;
	struct mipi_dsi_device *dsi;
	struct drm_dsc_config dsc;
	struct regulator_bulk_data *supplies;
	struct gpio_desc *reset_gpio;
};

/* Vendor supply order: vddio (1.8V), vout (1.28V), vdd (3.2V). */
static const struct regulator_bulk_data s6e3hc3_supplies[] = {
	{ .supply = "vddio" },
	{ .supply = "vout" },
	{ .supply = "vdd" },
};

/*
 * DSC configuration decoded from the vendor PPS of the 120 Hz timing
 * (qcom,mdss-dsi-on-command 0x9E payload in the OPPO panel DTSI).
 */
static const struct drm_dsc_config s6e3hc3_dsc_120 = {
	.dsc_version_major = 1,
	.dsc_version_minor = 1,
	.line_buf_depth = 9,
	.bits_per_component = 8,
	.convert_rgb = true,
	.slice_count = 2,
	.slice_width = 720,
	.slice_height = 67,
	.simple_422 = false,
	.pic_width = 1440,
	.pic_height = 3216,
	.rc_tgt_offset_high = 3,
	.rc_tgt_offset_low = 3,
	.bits_per_pixel = 8 << 4,
	.rc_edge_factor = 6,
	.rc_quant_incr_limit1 = 11,
	.rc_quant_incr_limit0 = 11,
	.initial_xmit_delay = 512,
	.initial_dec_delay = 706,
	.block_pred_enable = true,
	.first_line_bpg_offset = 15,
	.initial_offset = 6144,
	.rc_model_size = 8192,
	.flatness_min_qp = 3,
	.flatness_max_qp = 12,
	.initial_scale_value = 32,
	.scale_decrement_interval = 10,
	.scale_increment_interval = 1673,
	.nfl_bpg_offset = 466,
	.slice_bpg_offset = 292,
	.final_offset = 4336,
	.vbr_enable = false,
	.mux_word_size = 48,
	.slice_chunk_size = 720,
	.rc_buf_thresh = {
		14, 28, 42, 56, 70, 84, 98, 105, 112, 119, 121, 123, 125, 126
	},
	.rc_range_params = {
		{ 0,  4, DSC_BPG_OFFSET(2) },   { 0,  4, DSC_BPG_OFFSET(0) },
		{ 1,  5, DSC_BPG_OFFSET(0) },   { 1,  6, DSC_BPG_OFFSET(-2) },
		{ 3,  7, DSC_BPG_OFFSET(-4) },  { 3,  7, DSC_BPG_OFFSET(-6) },
		{ 3,  7, DSC_BPG_OFFSET(-8) },  { 3,  8, DSC_BPG_OFFSET(-8) },
		{ 3,  9, DSC_BPG_OFFSET(-8) },  { 3, 10, DSC_BPG_OFFSET(-10) },
		{ 5, 10, DSC_BPG_OFFSET(-10) }, { 5, 11, DSC_BPG_OFFSET(-12) },
		{ 5, 11, DSC_BPG_OFFSET(-12) }, { 9, 12, DSC_BPG_OFFSET(-12) },
		{ 12, 13, DSC_BPG_OFFSET(-12) },
	},
	.native_422 = false,
	.native_420 = false,
};

static inline struct s6e3hc3 *to_s6e3hc3(struct drm_panel *panel)
{
	return container_of_const(panel, struct s6e3hc3, panel);
}

static int s6e3hc3_reset(struct s6e3hc3 *ctx)
{
	/* Vendor: qcom,mdss-dsi-reset-sequence = <1 10>, <0 5>, <1 10>; */
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	usleep_range(10000, 11000);
	gpiod_set_value_cansleep(ctx->reset_gpio, 0);
	usleep_range(5000, 5100);
	gpiod_set_value_cansleep(ctx->reset_gpio, 1);
	usleep_range(10000, 11000);

	return 0;
}

static int s6e3hc3_on(struct s6e3hc3 *ctx)
{
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };

	/* Vendor PPS (DCS 0x9E) for the 120 Hz timing, 89 bytes payload. */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x9e,
				     0x11, 0x00, 0x00, 0x89, 0x30, 0x80, 0x0c, 0x90,
				     0x05, 0xa0, 0x00, 0x43, 0x02, 0xd0, 0x02, 0xd0,
				     0x02, 0x00, 0x02, 0xc2, 0x00, 0x20, 0x06, 0x89,
				     0x00, 0x0a, 0x00, 0x0f, 0x01, 0xd2, 0x01, 0x24,
				     0x18, 0x00, 0x10, 0xf0, 0x03, 0x0c, 0x20, 0x00,
				     0x06, 0x0b, 0x0b, 0x33, 0x0e, 0x1c, 0x2a, 0x38,
				     0x46, 0x54, 0x62, 0x69, 0x70, 0x77, 0x79, 0x7b,
				     0x7d, 0x7e, 0x01, 0x02, 0x01, 0x00, 0x09, 0x40,
				     0x09, 0xbe, 0x19, 0xfc, 0x19, 0xfa, 0x19, 0xf8,
				     0x1a, 0x38, 0x1a, 0x78, 0x1a, 0xb6, 0x2a, 0xb6,
				     0x2a, 0xf4, 0x2a, 0xf4, 0x4b, 0x34, 0x63, 0x74,
				     0x00);
	mipi_dsi_msleep(&dsi_ctx, 11);

	/* DSC enable */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x9d, 0x01);

	/* Sleep out */
	mipi_dsi_dcs_exit_sleep_mode_multi(&dsi_ctx);
	mipi_dsi_msleep(&dsi_ctx, 10);

	/* TSP_VSYNC Fixed 120Hz Setting */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x22, 0xb9);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb9, 0x21);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x3a, 0xb9);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb9, 0x02);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf7, 0x0f);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);
	mipi_dsi_msleep(&dsi_ctx, 120);

	/* SDC ADFR 120hz */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x16, 0xf2);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf2, 0x1b, 0x50);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xbd, 0x21, 0x02);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x60, 0x00);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf7, 0x0f);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* SDC auto mode (min fps 10 Hz) */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xbd, 0x23);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x14, 0xbd);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xbd, 0x0b);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf7, 0x0f);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* Common setting: FQ_CON */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf2, 0x00, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* TE (vsync) on */
	mipi_dsi_dcs_set_tear_on_multi(&dsi_ctx, MIPI_DSI_DCS_TEAR_MODE_VBLANK);

	/* Resolution: CASET / PASET */
	mipi_dsi_dcs_set_column_address_multi(&dsi_ctx, 0, 1440 - 1);
	mipi_dsi_dcs_set_page_address_multi(&dsi_ctx, 0, 3216 - 1);

	/* Scaler setting */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xc3, 0x0c);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* Loading effect compensation */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x02, 0xb6, 0x1d);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x1d, 0x25);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* Brightness control: dimming */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x0d, 0x63);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x63, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x0c, 0x63);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x63, 0x20);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, MIPI_DCS_WRITE_CONTROL_DISPLAY,
				     0x28);
	/* WRDISBV: 11-bit brightness, 0x7FF = max */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, MIPI_DCS_SET_DISPLAY_BRIGHTNESS,
				     0x07, 0xff);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf7, 0x0f);

	/* OPEC on */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x52, 0x1f);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x1f, 0x02);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x54, 0x1f);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x1f, 0x01);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* ACL mode off */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, MIPI_DCS_WRITE_POWER_SAVE, 0x00);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	/* ELVSS dim off */
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0x5a, 0x5a);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xb0, 0x00, 0x0c, 0x63);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0x63, 0x00);
	mipi_dsi_dcs_write_seq_multi(&dsi_ctx, 0xf0, 0xa5, 0xa5);

	return dsi_ctx.accum_err;
}

static int s6e3hc3_prepare(struct drm_panel *panel)
{
	struct s6e3hc3 *ctx = to_s6e3hc3(panel);
	struct device *dev = &ctx->dsi->dev;
	struct drm_dsc_picture_parameter_set pps;
	int ret;

	ret = regulator_bulk_enable(ARRAY_SIZE(s6e3hc3_supplies), ctx->supplies);
	if (ret < 0) {
		dev_err(dev, "Failed to enable regulators: %d\n", ret);
		return ret;
	}

	s6e3hc3_reset(ctx);

	ret = s6e3hc3_on(ctx);
	if (ret < 0) {
		dev_err(dev, "Failed to initialize panel: %d\n", ret);
		gpiod_set_value_cansleep(ctx->reset_gpio, 0);
		regulator_bulk_disable(ARRAY_SIZE(s6e3hc3_supplies), ctx->supplies);
		return ret;
	}

	drm_dsc_pps_payload_pack(&pps, &ctx->dsc);

	ret = mipi_dsi_picture_parameter_set(ctx->dsi, &pps);
	if (ret < 0) {
		dev_err(dev, "failed to transmit PPS: %d\n", ret);
		return ret;
	}

	return 0;
}

static int s6e3hc3_enable(struct drm_panel *panel)
{
	struct s6e3hc3 *ctx = to_s6e3hc3(panel);
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };

	/* Vendor post-on-backlight: DCS display on (0x29). */
	mipi_dsi_msleep(&dsi_ctx, 110);
	mipi_dsi_dcs_set_display_on_multi(&dsi_ctx);

	return dsi_ctx.accum_err;
}

static int s6e3hc3_disable(struct drm_panel *panel)
{
	struct s6e3hc3 *ctx = to_s6e3hc3(panel);
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };

	mipi_dsi_dcs_set_display_off_multi(&dsi_ctx);
	mipi_dsi_msleep(&dsi_ctx, 20);

	return dsi_ctx.accum_err;
}

static int s6e3hc3_unprepare(struct drm_panel *panel)
{
	struct s6e3hc3 *ctx = to_s6e3hc3(panel);
	struct device *dev = &ctx->dsi->dev;
	struct mipi_dsi_multi_context dsi_ctx = { .dsi = ctx->dsi };

	/* Vendor off-command: 0x28 wait 10ms, 0x10 wait 120ms. */
	mipi_dsi_dcs_enter_sleep_mode_multi(&dsi_ctx);
	mipi_dsi_msleep(&dsi_ctx, 120);
	if (dsi_ctx.accum_err)
		dev_err(dev, "Failed to un-initialize panel: %d\n", dsi_ctx.accum_err);

	gpiod_set_value_cansleep(ctx->reset_gpio, 0);
	regulator_bulk_disable(ARRAY_SIZE(s6e3hc3_supplies), ctx->supplies);

	return 0;
}

static const struct drm_display_mode s6e3hc3_120_mode = {
	/* 1600 * 4236 * 120 / 1000 = 813312 kHz (vendor clockrate 1452 MHz) */
	.clock = (1440 + 100 + 12 + 48) * (3216 + 500 + 20 + 500) * 120 / 1000,
	.hdisplay = 1440,
	.hsync_start = 1440 + 100,
	.hsync_end = 1440 + 100 + 12,
	.htotal = 1440 + 100 + 12 + 48,
	.vdisplay = 3216,
	.vsync_start = 3216 + 500,
	.vsync_end = 3216 + 500 + 20,
	.vtotal = 3216 + 500 + 20 + 500,
	.width_mm = 71,
	.height_mm = 157,
	.type = DRM_MODE_TYPE_DRIVER,
};

static int s6e3hc3_get_modes(struct drm_panel *panel,
			     struct drm_connector *connector)
{
	return drm_connector_helper_get_modes_fixed(connector, &s6e3hc3_120_mode);
}

static const struct drm_panel_funcs s6e3hc3_panel_funcs = {
	.prepare = s6e3hc3_prepare,
	.enable = s6e3hc3_enable,
	.disable = s6e3hc3_disable,
	.unprepare = s6e3hc3_unprepare,
	.get_modes = s6e3hc3_get_modes,
};

static int s6e3hc3_bl_update_status(struct backlight_device *bl)
{
	struct mipi_dsi_device *dsi = bl_get_data(bl);
	u16 brightness = backlight_get_brightness(bl);
	int ret;

	dsi->mode_flags &= ~MIPI_DSI_MODE_LPM;

	ret = mipi_dsi_dcs_set_display_brightness_large(dsi, brightness);
	if (ret < 0)
		return ret;

	dsi->mode_flags |= MIPI_DSI_MODE_LPM;

	return 0;
}

static int s6e3hc3_bl_get_brightness(struct backlight_device *bl)
{
	struct mipi_dsi_device *dsi = bl_get_data(bl);
	u16 brightness;
	int ret;

	dsi->mode_flags &= ~MIPI_DSI_MODE_LPM;

	ret = mipi_dsi_dcs_get_display_brightness_large(dsi, &brightness);
	if (ret < 0)
		return ret;

	dsi->mode_flags |= MIPI_DSI_MODE_LPM;

	return brightness;
}

static const struct backlight_ops s6e3hc3_bl_ops = {
	.update_status = s6e3hc3_bl_update_status,
	.get_brightness = s6e3hc3_bl_get_brightness,
};

static struct backlight_device *
s6e3hc3_create_backlight(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	const struct backlight_properties props = {
		.type = BACKLIGHT_RAW,
		.brightness = 0x7ff,
		.max_brightness = 0x7ff,
	};

	return devm_backlight_device_register(dev, dev_name(dev), dev, dsi,
					      &s6e3hc3_bl_ops, &props);
}

static int s6e3hc3_probe(struct mipi_dsi_device *dsi)
{
	struct device *dev = &dsi->dev;
	struct s6e3hc3 *ctx;
	int ret;

	ctx = devm_drm_panel_alloc(dev, struct s6e3hc3, panel,
				   &s6e3hc3_panel_funcs,
				   DRM_MODE_CONNECTOR_DSI);
	if (IS_ERR(ctx))
		return PTR_ERR(ctx);

	ret = devm_regulator_bulk_get_const(dev,
					    ARRAY_SIZE(s6e3hc3_supplies),
					    s6e3hc3_supplies,
					    &ctx->supplies);
	if (ret < 0)
		return ret;

	ctx->reset_gpio = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ctx->reset_gpio))
		return dev_err_probe(dev, PTR_ERR(ctx->reset_gpio),
				     "Failed to get reset-gpios\n");

	ctx->dsi = dsi;
	mipi_dsi_set_drvdata(dsi, ctx);

	dsi->lanes = 4;
	dsi->format = MIPI_DSI_FMT_RGB888;
	dsi->mode_flags = MIPI_DSI_MODE_VIDEO_BURST |
			  MIPI_DSI_MODE_NO_EOT_PACKET |
			  MIPI_DSI_CLOCK_NON_CONTINUOUS | MIPI_DSI_MODE_LPM;

	ctx->panel.prepare_prev_first = true;

	ctx->panel.backlight = s6e3hc3_create_backlight(dsi);
	if (IS_ERR(ctx->panel.backlight))
		return dev_err_probe(dev, PTR_ERR(ctx->panel.backlight),
				     "Failed to create backlight\n");

	drm_panel_add(&ctx->panel);

	/* Panel is DSC-only: unconditionally enable compression. */
	ctx->dsc = s6e3hc3_dsc_120;
	dsi->dsc = &ctx->dsc;

	ret = mipi_dsi_attach(dsi);
	if (ret < 0) {
		drm_panel_remove(&ctx->panel);
		return dev_err_probe(dev, ret, "Failed to attach to DSI host\n");
	}

	return 0;
}

static void s6e3hc3_remove(struct mipi_dsi_device *dsi)
{
	struct s6e3hc3 *ctx = mipi_dsi_get_drvdata(dsi);
	int ret;

	ret = mipi_dsi_detach(dsi);
	if (ret < 0)
		dev_err(&dsi->dev, "Failed to detach from DSI host: %d\n", ret);

	drm_panel_remove(&ctx->panel);
}

static const struct of_device_id s6e3hc3_of_match[] = {
	{ .compatible = "samsung,s6e3hc3" },
	{ /* sentinel */ }
};
MODULE_DEVICE_TABLE(of, s6e3hc3_of_match);

static struct mipi_dsi_driver s6e3hc3_driver = {
	.probe = s6e3hc3_probe,
	.remove = s6e3hc3_remove,
	.driver = {
		.name = "panel-s6e3hc3",
		.of_match_table = s6e3hc3_of_match,
	},
};
module_mipi_dsi_driver(s6e3hc3_driver);

MODULE_AUTHOR("HandZeros");
MODULE_DESCRIPTION("DRM driver for Samsung S6E3HC3 QHD+ DSC cmd mode DSI panel (OPPO Find X3)");
MODULE_LICENSE("GPL");
