#!/bin/busybox sh
# Live experiment from the first ACM+RNDIS boot: Windows bound the Microsoft
# driver to RNDIS at MI_02 but reported CM_PROB_FAILED_START. Linux's gadget
# documentation notes Windows RNDIS issues when it is not the first function.
# Recreate RNDIS first and ACM second, with a fresh product ID/serial so Windows
# does not reuse the ACM binding cached for the previous MI_00 layout.
set -x
G=/sys/kernel/config/usb_gadget/g1
cd "$G" || exit 1
echo "" > UDC
sleep 1
rm -f configs/c.1/acm.usb0 configs/c.1/rndis.usb0
rmdir functions/acm.usb0
rmdir functions/rndis.usb0
echo 0x0106 > idProduct
echo munch-7310-net-first > strings/0x409/serialnumber
echo "K40S Linux 7.3.10 RNDIS first + ACM" > strings/0x409/product
mkdir functions/rndis.usb0
echo RNDIS > functions/rndis.usb0/os_desc/interface.rndis/compatible_id
echo 5162001 > functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id
echo 34:c9:f0:11:40:d1 > functions/rndis.usb0/host_addr
echo 34:c9:f0:11:40:d0 > functions/rndis.usb0/dev_addr
ln -s functions/rndis.usb0 configs/c.1/rndis.usb0
mkdir functions/acm.usb0
ln -s functions/acm.usb0 configs/c.1/acm.usb0
sleep 1
echo "=== functions/order ==="
ls -la configs/c.1
cat functions/rndis.usb0/os_desc/interface.rndis/compatible_id
echo
cat functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id
echo
echo a600000.usb > UDC
sleep 3
echo "=== state ==="
cat UDC
ls -la /dev/ttyGS0 /sys/class/net
/bin/busybox setsid -c /bin/busybox sh -i </dev/ttyGS0 >/dev/ttyGS0 2>&1 &
