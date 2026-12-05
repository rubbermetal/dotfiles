#!/bin/sh
# Install USB automount: udev rule + systemd template service + mount script. Run as root.
#
#   sudo ./install.sh              install (or update) and reload udev and systemd
#   sudo ./install.sh --uninstall  remove the files (drives already mounted stay mounted)
set -e
HERE=$(dirname -- "$(readlink -f -- "$0")")
[ "$(id -u)" -eq 0 ] || { echo "run as root: sudo $0 $*" >&2; exit 1; }
if [ "$1" = --uninstall ]; then
    rm -f /etc/udev/rules.d/99-usb-automount.rules /etc/systemd/system/usb-automount@.service /usr/local/sbin/usb-automount
else
    install -m 755 "$HERE/usb-automount" /usr/local/sbin/usb-automount
    install -m 644 "$HERE/usb-automount@.service" /etc/systemd/system/usb-automount@.service
    install -m 644 "$HERE/99-usb-automount.rules" /etc/udev/rules.d/99-usb-automount.rules
fi
systemctl daemon-reload
udevadm control --reload
echo "done"
