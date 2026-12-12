#!/usr/bin/env bash
# Remove the FanForge service installed by packaging/install.sh. It never touches the kernel driver.
#
#   sudo packaging/uninstall.sh [--no-systemctl]
#
# Stopping the service hands the fans back to automatic (ExecStopPost).
set -euo pipefail

SYSTEMCTL=1
for arg in "$@"; do
  case "$arg" in
    --no-systemctl) SYSTEMCTL=0 ;;
    -h|--help) sed -n '2,7p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

DESTDIR="${DESTDIR:-}"
if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo $0 $*" >&2
  exit 1
fi

if [ -z "$DESTDIR" ] && [ "$SYSTEMCTL" -eq 1 ]; then
  systemctl disable --now fanforge.service 2>/dev/null || true
fi

rm -f "$DESTDIR/etc/systemd/system/fanforge.service" "$DESTDIR/usr/local/bin/fanforge"
rm -rf "${DESTDIR:-}/opt/fanforge"

if [ -z "$DESTDIR" ] && [ "$SYSTEMCTL" -eq 1 ]; then
  systemctl daemon-reload
fi
echo "FanForge service removed. The kernel driver was not touched."
