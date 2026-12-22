#!/bin/busybox sh
# Live configfs reconfiguration used from the ACM debug console on the first
# successful Linux 7.3.10 boot. Converts g1 from ACM-only to RNDIS + ACM,
# sets the Microsoft OS descriptor compatible IDs for the in-box Windows
# Remote NDIS Compatible Device driver, then rebinds and respawns the console.
set -x
G=/sys/kernel/config/usb_gadget/g1
cd "$G" || exit 1
echo "" > UDC
sleep 1
mkdir -p functions/rndis.usb0
echo RNDIS > functions/rndis.usb0/os_desc/interface.rndis/compatible_id
echo 5162001 > functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id
echo 34:c9:f0:11:40:d1 > functions/rndis.usb0/host_addr
echo 34:c9:f0:11:40:d0 > functions/rndis.usb0/dev_addr
echo 0xcd > os_desc/b_vendor_code
echo MSFT100 > os_desc/qw_sign
echo 1 > os_desc/use
ln -s functions/rndis.usb0 configs/c.1/
ln -s configs/c.1 os_desc/
sleep 1
echo "=== after config: dirs ==="
ls -l configs/c.1 os_desc
echo "=== compat id ==="
cat functions/rndis.usb0/os_desc/interface.rndis/compatible_id
echo
cat functions/rndis.usb0/os_desc/interface.rndis/sub_compatible_id
echo
echo a600000.usb > UDC
sleep 3
echo "=== gadget state ==="
cat UDC
ls -l /dev/ttyGS0 /sys/class/net
# Re-open the new ACM device after enumeration and spawn a root debug shell.
/bin/busybox setsid -c /bin/busybox sh -i </dev/ttyGS0 >/dev/ttyGS0 2>&1 &
