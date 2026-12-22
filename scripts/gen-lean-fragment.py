#!/usr/bin/env python3
"""Generate the reviewable K40S munch lean kernel config fragment."""
import re

cfg = open("artifacts/enhancement-round/live-94.config").read().splitlines()
enabled = {}
for line in cfg:
    m = re.match(r"CONFIG_(\w+)=([ym])$", line)
    if m:
        enabled[m.group(1)] = m.group(2)

out = [
    "# K40S munch lean-config overlay (applied after k40s-enhancement.fragment).",
    "# Keep all hardware classes used on munch and common external peripherals,",
    "# drop irrelevant SoC/platform drivers, obsolete busses, ACPI/EFI/TPM and",
    "# niche HID vendor modules. External drivers are loaded on demand as modules.",
    "",
]


def dis(name, why=None):
    if why:
        out.append("# " + why)
    out.append("# CONFIG_" + name + " is not set")


def mod(name):
    out.append("CONFIG_" + name + "=m")


out.append("# --- phones/SoCs other than SM8250: clocks, pinctrl, interconnect ---")
for n, v in enabled.items():
    if (n.startswith("CLK_") and n != "CLK_GFM_LPASS_SM8250"):
        dis(n)
    if n.startswith("PINCTRL_") and n not in (
        "PINCTRL_MSM",
        "PINCTRL_SM8250",
        "PINCTRL_QCOM_SPMI_PMIC",
        "PINCTRL_LPASS_LPI",
        "PINCTRL_SM8250_LPASS_LPI",
    ):
        dis(n)
for n in [
    "IPQ_GCC_5210", "IPQ_GCC_9650", "SM_CAMCC_8750", "SM_DISPCC_8750",
    "SM_GCC_8750", "SM_GPUCC_8750",
]:
    dis(n)
mod("SM_CAMCC_8250")
mod("SM_VIDEOCC_8250")
dis("INTERCONNECT_QCOM_MAILI")

out.append("")
out.append("# --- unused legacy busses/controllers and other board devices ---")
for n in [
    "SERIAL_8250", "SERIAL_AMBA_PL011", "SERIAL_XILINX_PS_UART",
    "SERIAL_FSL_LPUART", "SERIAL_FSL_LINFLEXUART", "SERIAL_MSM",
    "SPI_CADENCE_QUADSPI", "SPI_DESIGNWARE", "SPI_PL022", "SPI_QUP",
    "I2C_DESIGNWARE_CORE", "I2C_DESIGNWARE_PLATFORM", "I2C_RK3X",
    "I2C_QCOM_CCI", "GPIO_ALTERA", "GPIO_DWAPB", "GPIO_MB86S7X",
    "GPIO_PL061", "GPIO_XGENE", "GPIO_MAX77620", "GPIO_BD9571MWV",
    "MFD_BD9571MWV", "MFD_AXP20X", "MFD_AXP20X_I2C", "MFD_HI6421_PMIC",
    "MFD_MAX77620", "MFD_MT6397", "MFD_ROHM_PWRBUTTON", "MFD_ROHM_BD718XX",
    "MFD_WCD934X", "LEDS_LM3692X", "LEDS_PCA9532", "LEDS_PWM", "LEDS_SYSCON",
    "LEDS_TRIGGER_TIMER", "LEDS_TRIGGER_PATTERN", "POWER_RESET_XGENE",
    "POWER_RESET_SYSCON", "MTD", "ATA", "SATA_AHCI", "SATA_AHCI_PLATFORM",
    "SATA_SIL24", "FPGA", "PCI_EPF_TEST", "STAGING", "STAGING_MEDIA",
    "HW_RANDOM_TPM", "HW_RANDOM_CN10K", "CRYPTO_DEV_CCREE",
    "CRYPTO_DEV_HISI_SEC2", "CRYPTO_DEV_HISI_QM", "CRYPTO_DEV_HISI_ZIP",
    "CRYPTO_DEV_HISI_HPRE", "NET_9P", "NET_9P_FD", "NET_9P_VIRTIO",
    "NFS_FS", "NFSD", "CIFS", "SMB_SERVER", "SMBFS", "GNSS", "GNSS_SERIAL",
    "GNSS_MTK_SERIAL", "CAN_FLEXCAN",
]:
    dis(n)

out.append("")
out.append("# --- board PMIC/RTC/regulator drivers for other platforms ---")
for n in [
    "RTC_DRV_DS1307", "RTC_DRV_HYM8563", "RTC_DRV_MAX77686",
    "RTC_DRV_PCF85363", "RTC_DRV_M41T80", "RTC_DRV_RX8581",
    "RTC_DRV_RV3028", "RTC_DRV_RV8803", "RTC_DRV_DS3232", "RTC_DRV_PCF2127",
    "RTC_DRV_EFI", "RTC_DRV_PL031", "REGULATOR_AXP20X", "REGULATOR_BD718XX",
    "REGULATOR_BD9571MWV", "REGULATOR_FAN53555", "REGULATOR_HI6421V530",
    "REGULATOR_MAX77620", "REGULATOR_MAX8973", "REGULATOR_MP8859",
    "REGULATOR_MT6358", "REGULATOR_MT6397", "REGULATOR_PCA9450",
    "REGULATOR_PF8X00", "REGULATOR_PFUZE100", "REGULATOR_PWM",
    "REGULATOR_ROHM", "REGULATOR_TPS65132", "REGULATOR_VCTRL",
    "REGULATOR_QCOM_SMD_RPM",
]:
    dis(n)
out.append("# RTC on munch is the PM8150 PMIC (module is loaded by udev).")
mod("RTC_DRV_PM8XXX")

out.append("")
out.append("# --- firmware/ACPI/EFI/TPM not used on this Android-DT boot device ---")
for n in ["ACPI", "EFI", "TCG_TPM"]:
    dis(n)

out.append("")
out.append("# --- unused Qualcomm coprocessor drivers (keep ADSP/CDSP audio path) ---")
for n in [
    "QCOM_Q6V5_MSS", "QCOM_WCNSS_PIL", "QCOM_WCNSS_CTRL", "QCOM_PAS_TEE",
    "QCOM_IPA", "QCOM_RMTFS_MEM", "QCOM_LMH", "QCOM_FASTRPC",
]:
    dis(n)

out.append("")
out.append("# --- unused display bridges / sound codecs / camera sensors ---")
for n in [
    "DRM_DISPLAY_CONNECTOR", "DRM_I2C_NXP_TDA998X", "DRM_LONTIUM_LT8912B",
    "DRM_LONTIUM_LT9611", "DRM_LONTIUM_LT9611UXC", "DRM_NWL_MIPI_DSI",
    "DRM_PARADE_PS8640", "DRM_SII902X", "DRM_SIMPLE_BRIDGE",
    "DRM_THINE_THC63LVD1024", "DRM_TI_SN65DSI86", "DRM_I2C_ADV7511",
    "DRM_I2C_ADV7511_AUDIO", "DRM_I2C_ADV7511_CEC", "DRM_SIMPLEDRM",
    "DRM_SYSFB_HELPER", "SND_SOC_FSL_ASRC", "SND_SOC_FSL_SAI",
    "SND_SOC_FSL_MICFIL", "SND_SOC_FSL_EASRC", "SND_SOC_FSL_UTILS",
    "SND_SOC_LPASS_CPU", "SND_SOC_LPASS_PLATFORM", "SND_SOC_LPASS_APQ8016",
    "SND_SOC_APQ8016_SBC", "SND_SOC_WM_ADSP", "SND_SOC_AW88395_LIB",
    "SND_SOC_AW88261", "SND_SOC_CS35L41_LIB", "SND_SOC_CS35L41",
    "SND_SOC_CS35L41_SPI", "SND_SOC_CS35L41_I2C", "SND_SOC_HDMI_CODEC",
    "SND_SOC_WSA881X", "SND_SOC_LPASS_WSA_MACRO",
    "SND_SIMPLE_CARD", "SND_AUDIO_GRAPH_CARD", "SND_SOC_SDCA_OPTIONAL",
    "VIDEO_QCOM_CAMSS", "VIDEO_CAMERA_SENSOR", "VIDEO_CCS", "VIDEO_CCS_PLL",
    "VIDEO_HI846", "VIDEO_OV13B10", "VIDEO_OV8856", "VIDEO_CAMERA_LENS",
]:
    dis(n)

out.append("")
out.append("# --- unused sensors / generic PHY/host controller drivers ---")
for n in [
    "IIO_ST_SENSORS_I2C", "IIO_ST_SENSORS_SPI", "IIO_ST_SENSORS_CORE",
    "IIO_ST_LSM6DSX", "IIO_ST_LSM6DSX_I2C", "IIO_ST_LSM6DSX_SPI",
    "IIO_ST_MAGN_3AXIS", "IIO_ST_MAGN_I2C_3AXIS", "IIO_ST_MAGN_SPI_3AXIS",
    "PHY_QCOM_QMP_COMBO", "PHY_QCOM_QMP_PCIE_8996", "USB_XHCI_PCI",
    "USB_XHCI_PCI_RENESAS", "USB_EHCI_HCD", "USB_EHCI_PCI",
    "USB_EHCI_HCD_PLATFORM", "USB_OHCI_HCD", "USB_OHCI_HCD_PCI",
    "USB_OHCI_HCD_PLATFORM", "USB_MUSB_HDRC", "USB_DWC3_PCI",
    "USB_DWC3_HAPS", "USB_DWC3_OF_SIMPLE", "USB_DWC3_GENERIC_PLAT",
    "USB_DWC2", "USB_CHIPIDEA", "USB_ISP1760", "USB_HSIC_USB3503",
    "USB_CONN_GPIO", "USB_NET_CDC_SUBSET", "USB_NET_BELKIN",
    "USB_NET_ARMLINUX",
]:
    dis(n)

out.append("")
out.append("# --- Keep ADSP PAS built in: loading it late races the VA/audio probe. ---")
out.append("# CDSP is disabled in DTS because FastRPC is unused; only ADSP firmware")
out.append("# is carried in the initramfs.")
out.append("CONFIG_QCOM_Q6V5_PAS=y")

out.append("")
out.append("# --- keep common USB peripheral classes available, load on hotplug ---")
mod("HID_LENOVO")
mod("HID_REDRAGON")
for n in [
    "USB_NET_CDCETHER", "USB_NET_CDC_NCM", "USB_NET_RNDIS_HOST",
    "USB_NET_AX8817X", "USB_NET_AX88179_178A", "USB_NET_RTL8152",
    "USB_NET_RTL8153_ECM", "USB_NET_SMSC75XX", "USB_NET_SMSC95XX",
    "USB_NET_DM9601", "USB_NET_MCS7830", "USB_NET_PLUSB",
    "USB_NET_PEGASUS", "USB_NET_RTL8150", "USB_NET_SR9800",
    "USB_NET_NET1080", "USB_NET_ZAURUS", "USB_NET_CDC_SUBSET_ENABLE",
    "USB_STORAGE", "USB_UAS", "USB_NET_AQC111", "USB_NET_CDC_MBIM",
    "USB_SERIAL_CH341", "USB_SERIAL_PL2303", "USB_SERIAL_XR",
    "USB_VIDEO_CLASS", "CAN_GS_USB", "CAN_PEAK_USB", "CAN_KVASER_USB",
    "CAN_MCBA_USB", "CAN_UCAN",
]:
    if n in enabled or n not in {
    }:
        mod(n)
out.append("CONFIG_MEDIA_USB_SUPPORT=y")
out.append("CONFIG_USB_VIDEO_CLASS_INPUT_EVDEV=y")

out.append("")
out.append("# --- drop niche HID vendor drivers; keep generic + mainstream input + HID sensors ---")
hid_keep = {
    "HID_SUPPORT", "HID", "HID_GENERIC", "HIDRAW", "HID_BATTERY_STRENGTH",
    "HID_PID", "HID_MULTITOUCH", "HID_LOGITECH", "HID_LOGITECH_DJ",
    "HID_LOGITECH_HIDPP", "HID_MICROSOFT", "HID_APPLE", "HID_ELAN",
    "HID_SONY", "HID_NINTENDO", "HID_STEAM", "HID_PLAYSTATION", "HID_RAZER",
    "HID_CORSAIR", "HID_HOLTEK", "HID_GOODIX_SPI", "HID_UCLOGIC",
    "HID_WACOM", "HID_XIAOMI", "HID_CHERRY", "HID_CHICONY", "HID_ITE",
    "HID_KENSINGTON", "HID_LENOVO", "HID_REDRAGON", "HID_SAITEK",
    "HID_SAMSUNG", "HID_SUNPLUS", "HID_U2FZERO", "HID_ALPS",
    "HID_SENSOR_HUB", "HID_SENSOR_ACCEL_3D", "HID_SENSOR_GYRO_3D",
    "HID_SENSOR_HUMIDITY", "HID_SENSOR_ALS", "HID_SENSOR_MAGNETOMETER_3D",
    "HID_SENSOR_INCLINOMETER_3D", "HID_SENSOR_DEVICE_ROTATION",
    "HID_SENSOR_CUSTOM_INTEL_HINGE", "HID_SENSOR_TEMP",
    "HID_SENSOR_IIO_COMMON", "HID_SENSOR_IIO_TRIGGER",
}
for n in sorted(enabled):
    if n.startswith("HID_") and n not in hid_keep:
        dis(n)

out.append("")
out.append("# --- optional/unused network QoS modules ---")
for n in [
    "NET_SCH_CBS", "NET_SCH_ETF", "NET_SCH_MQPRIO", "NET_SCH_MQPRIO_LIB",
    "NET_SCH_TAPRIO", "NET_SCH_INGRESS", "NET_CLS_BASIC", "NET_CLS_CGROUP",
    "NET_CLS_FLOWER", "NET_ACT_GACT", "NET_ACT_MIRRED", "NET_ACT_GATE",
]:
    if n in enabled:
        dis(n)

out.append("")
out.append("# --- external filesystems stay modular for hot-pluggable storage ---")
for n in ["BTRFS_FS", "F2FS_FS"]:
    if enabled.get(n) == "y":
        mod(n)
for n in ["XFS_FS", "EXFAT_FS", "NTFS3_FS", "FUSE_FS", "SQUASHFS", "EROFS_FS", "UDF_FS"]:
    if enabled.get(n) == "m":
        out.append("CONFIG_" + n + "=m")

out.append("")
out.append("# Keep the prior -munch-ubuntu modules tree intact for rollback.")
out.append('CONFIG_LOCALVERSION="-munch-ubuntu-lean"')

open("kernel/configs/k40s-lean.fragment", "w", newline="\n").write("\n".join(out) + "\n")
print("lines", len(out), "disables", sum(x.startswith("# CONFIG_") for x in out),
      "modules", sum(x.startswith("CONFIG_") and x.endswith("=m") for x in out))
