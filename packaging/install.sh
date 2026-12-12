#!/usr/bin/env bash
# Install FanForge as a systemd service under /opt/fanforge.
#
#   sudo packaging/install.sh [--enable] [--no-systemctl]
#
# It does NOT touch the kernel driver (see docs/DRIVER.md) and does NOT enable the service at
# boot unless you pass --enable. Build the web interface first: (cd web && npm run build).
# DESTDIR=/some/dir installs into that directory instead of / (used to test without root).
set -euo pipefail

ENABLE=0
SYSTEMCTL=1
for arg in "$@"; do
  case "$arg" in
    --enable) ENABLE=1 ;;
    --no-systemctl) SYSTEMCTL=0 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done

DESTDIR="${DESTDIR:-}"
PREFIX=/opt/fanforge
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
  echo "run as root: sudo $0 $*" >&2
  exit 1
fi
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "Python 3.11 or newer is required" >&2
  exit 1
fi
if [ ! -f "$SRC/web/dist/index.html" ]; then
  echo "web/dist is missing. Build it first: (cd web && npm install --ignore-scripts && npm run build)" >&2
  exit 1
fi

LIB="$DESTDIR$PREFIX/lib"
WEB="$DESTDIR$PREFIX/web"
UNIT="$DESTDIR/etc/systemd/system/fanforge.service"
BIN="$DESTDIR/usr/local/bin/fanforge"

mkdir -p "$LIB" "$WEB" "$(dirname "$UNIT")" "$(dirname "$BIN")"
rm -rf "${LIB:?}/fanforge" "${WEB:?}"/*
cp -r "$SRC/daemon/fanforge" "$LIB/fanforge"
find "$LIB" -name __pycache__ -type d -prune -exec rm -rf {} +
cp -r "$SRC/web/dist/." "$WEB/"
install -m 0644 "$SRC/packaging/fanforge.service" "$UNIT"
cat > "$BIN" <<'WRAP'
#!/bin/sh
PYTHONPATH=/opt/fanforge/lib PYTHONDONTWRITEBYTECODE=1 exec /usr/bin/python3 -m fanforge "$@"
WRAP
chmod 0755 "$BIN"

if [ -z "$DESTDIR" ] && [ "$SYSTEMCTL" -eq 1 ]; then
  systemctl daemon-reload
  if [ "$ENABLE" -eq 1 ]; then systemctl enable fanforge.service; fi
fi

echo "Installed to $DESTDIR$PREFIX"
echo
echo "Next steps (the driver must be loaded first, see docs/DRIVER.md):"
echo "  sudo systemctl start fanforge      # start now"
echo "  sudo fanforge url                  # address of the interface, with the token"
echo "  sudo systemctl enable fanforge     # optional: start at boot (needs the driver loaded at boot)"
echo "  sudo journalctl -u fanforge -f     # logs"
