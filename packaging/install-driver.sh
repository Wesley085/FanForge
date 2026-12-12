#!/usr/bin/env bash
# Install the Linuwu-Sense driver through DKMS and set it up to load at boot, with rollback to acer_wmi.
#
#   sudo packaging/install-driver.sh --source PATH [--options "nitro_v4=1"] [--enable] [--allow-other-commit]
#
#   --source PATH         your clone of https://github.com/PXDiv/Div-Linuwu-Sense (see docs/DRIVER.md)
#   --options "..."       module options written to /etc/modprobe.d (default: nitro_v4=1, needed on the AN515-54)
#   --enable              also enable fanforge-driver.service at boot (otherwise start it by hand)
#   --allow-other-commit  accept a source that is not the commit FanForge was tested with
#   --no-dkms --no-systemctl   skip those steps (used with DESTDIR=<dir> to test without root)
#
# It never runs `make install` from the driver and never blacklists acer_wmi.
set -euo pipefail

PINNED=a02ef398ea04c6a478a590e727683f831e6e08d8
VER=a02ef39
NAME=linuwu-sense
OPTIONS="nitro_v4=1"
ENABLE=0; DKMS=1; SYSTEMCTL=1; OTHER=0; SRC_DRV=""

while [ $# -gt 0 ]; do
  case "$1" in
    --source) SRC_DRV="${2:?--source needs a path}"; shift ;;
    --options) OPTIONS="${2-}"; shift ;;
    --enable) ENABLE=1 ;;
    --allow-other-commit) OTHER=1 ;;
    --no-dkms) DKMS=0 ;;
    --no-systemctl) SYSTEMCTL=0 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "unknown option: $1" >&2; exit 2 ;;
  esac
  shift
done

DESTDIR="${DESTDIR:-}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then echo "run as root: sudo $0 $*" >&2; exit 1; fi
[ -n "$SRC_DRV" ] || { echo "--source PATH is required (see docs/DRIVER.md)" >&2; exit 2; }
[ -f "$SRC_DRV/src/linuwu_sense.c" ] && [ -f "$SRC_DRV/Makefile" ] || { echo "not a Linuwu-Sense source tree: $SRC_DRV" >&2; exit 1; }

got="$(git -C "$SRC_DRV" rev-parse HEAD 2>/dev/null || echo unknown)"
if [ "$got" != "$PINNED" ] && [ "$OTHER" -ne 1 ]; then
  echo "source is at commit $got, FanForge was tested with $PINNED." >&2
  echo "check it out (git -C $SRC_DRV checkout $PINNED) or pass --allow-other-commit." >&2
  exit 1
fi
if [ "$DKMS" -eq 1 ]; then
  command -v dkms >/dev/null || { echo "dkms is not installed (sudo apt install dkms)" >&2; exit 1; }
  [ -d "/lib/modules/$(uname -r)/build" ] || { echo "kernel headers for $(uname -r) are missing (sudo apt install linux-headers-$(uname -r))" >&2; exit 1; }
fi

DST="$DESTDIR/usr/src/$NAME-$VER"
if [ "$DKMS" -eq 1 ] && dkms status "$NAME/$VER" 2>/dev/null | grep -q .; then
  dkms remove "$NAME/$VER" --all
fi
rm -rf "${DST:?}"
mkdir -p "$DST"
tar -C "$SRC_DRV" --exclude=.git --exclude='*.ko' --exclude='*.o' --exclude='*.mod' --exclude='*.mod.c' \
    --exclude='.*.cmd' --exclude=modules.order --exclude=Module.symvers --exclude=.tmp_versions -cf - . | tar -C "$DST" -xf -
install -m 0644 "$HERE/driver/dkms.conf" "$DST/dkms.conf"

if [ "$DKMS" -eq 1 ]; then
  dkms add "$NAME/$VER"
  dkms build "$NAME/$VER"
  dkms install "$NAME/$VER"
fi

mkdir -p "$DESTDIR/etc/modprobe.d" "$DESTDIR/usr/local/sbin" "$DESTDIR/etc/systemd/system"
if [ -n "$OPTIONS" ]; then opt="options linuwu_sense $OPTIONS"; else opt="# no module options"; fi
sed "s|@OPTIONS@|$opt|" "$HERE/driver/modprobe.conf.in" > "$DESTDIR/etc/modprobe.d/fanforge-linuwu.conf"
install -m 0755 "$HERE/driver/fanforge-driver" "$DESTDIR/usr/local/sbin/fanforge-driver"
install -m 0644 "$HERE/driver/fanforge-driver.service" "$DESTDIR/etc/systemd/system/fanforge-driver.service"

if [ -z "$DESTDIR" ] && [ "$SYSTEMCTL" -eq 1 ]; then
  systemctl daemon-reload
  if [ "$ENABLE" -eq 1 ]; then systemctl enable fanforge-driver.service; fi
fi

if [ "$DKMS" -eq 1 ]; then echo "Driver installed with DKMS ($NAME/$VER). acer_wmi was not touched and is not blacklisted."; else echo "Files installed (DKMS skipped). acer_wmi was not touched and is not blacklisted."; fi
echo
echo "Next steps:"
echo "  sudo systemctl start fanforge-driver   # swap acer_wmi for Linuwu-Sense now (rolls back on failure)"
echo "  sudo fanforge-driver status"
[ "$ENABLE" -eq 1 ] || echo "  sudo systemctl enable fanforge-driver  # load it at every boot"
echo "  Recovery if a boot ever misbehaves: add systemd.mask=fanforge-driver.service to the kernel command line."
