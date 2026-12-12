#!/usr/bin/env bash
# Remove what packaging/install-driver.sh installed. acer_wmi is put back; nothing else is touched.
#
#   sudo packaging/uninstall-driver.sh [--no-dkms] [--no-systemctl]
set -euo pipefail

NAME=linuwu-sense
VER=a02ef39
DKMS=1; SYSTEMCTL=1
for arg in "$@"; do
  case "$arg" in
    --no-dkms) DKMS=0 ;;
    --no-systemctl) SYSTEMCTL=0 ;;
    -h|--help) sed -n '2,5p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

DESTDIR="${DESTDIR:-}"
if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then echo "run as root: sudo $0 $*" >&2; exit 1; fi

if [ -z "$DESTDIR" ] && [ "$SYSTEMCTL" -eq 1 ]; then
  # Stopping runs `fanforge-driver unload`: fans back to automatic, Linuwu-Sense out, acer_wmi back in.
  systemctl disable --now fanforge-driver.service 2>/dev/null || true
fi
if [ -z "$DESTDIR" ] && [ "$DKMS" -eq 1 ] && command -v dkms >/dev/null; then
  dkms remove "$NAME/$VER" --all 2>/dev/null || true
fi

rm -f "$DESTDIR/etc/modprobe.d/fanforge-linuwu.conf" "$DESTDIR/usr/local/sbin/fanforge-driver" \
      "$DESTDIR/etc/systemd/system/fanforge-driver.service"
rm -rf "${DESTDIR:-}/usr/src/$NAME-$VER"

if [ -z "$DESTDIR" ] && [ "$SYSTEMCTL" -eq 1 ]; then
  systemctl daemon-reload
  depmod -a 2>/dev/null || true
fi
echo "Driver setup removed. acer_wmi was left (or put back) in place."
