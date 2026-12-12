#!/usr/bin/env bash
# Fan-speed test: intermediate speeds and persistence (Acer Nitro AN515-54 + Linuwu-Sense).
#
# Usage (as root, with linuwu_sense already loaded):
#   sudo bash fan-speed-test.sh            # steps 40, 60, 80 (%)
#   sudo bash fan-speed-test.sh persist    # persistence check after reloading the module
#
# Safety:
#  - any exit (end, Ctrl+C, error) returns the fans to automatic (0,0)
#  - aborts if coretemp_pkg >= 80 C on 2 consecutive samples (or >= 95 C on one):
#    single-sample turbo spikes to ~90 C are normal and ignored
#  - run with the laptop idle (no games, no heavy builds)
#
# `persist` reloads the module from $LINUWU_KO
# (default: ~/src/Div-Linuwu-Sense/src/linuwu_sense.ko).
set -u

ROOT="${FANFORGE_SYSFS_ROOT:-}"   # only for tests against a fake sysfs
BASE="$ROOT/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi"
F="$BASE/nitro_sense/fan_speed"
LIMIT_C=80        # abort if coretemp_pkg >= this on 2 consecutive samples
HARD_C=95         # ...or on a single sample at/above this
HOT=0
DURATION=12       # seconds per step
LOG="$(dirname "$(readlink -f "$0")")/speed-test-$(date +%Y%m%d-%H%M%S).log"

[ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
[ -w "$F" ] || { echo "linuwu_sense is not loaded (missing $F). See docs/DRIVER.md."; exit 1; }

hw()  { ls -d "$BASE"/hwmon/hwmon* 2>/dev/null | head -1; }
log() { echo "$*" | tee -a "$LOG"; }

CORE=""
for d in "$ROOT"/sys/class/hwmon/hwmon*; do
  [ "$(cat "$d/name" 2>/dev/null)" = "coretemp" ] && CORE=$d && break
done
[ -n "$CORE" ] || { echo "coretemp not found."; exit 1; }

restore_auto() {
  echo "0,0" > "$F" 2>/dev/null
  log "[done] returned to automatic -> fan_speed=$(cat "$F" 2>/dev/null)"
}
trap restore_auto EXIT
trap 'log "[interrupted]"; exit 130' INT TERM

sample() {
  local H pkg t1 t2 t3
  H=$(hw)
  t1=$(( $(cat "$H/temp1_input") / 1000 ))
  t2=$(( $(cat "$H/temp2_input") / 1000 ))
  t3=$(( $(cat "$H/temp3_input") / 1000 ))
  pkg=$(( $(cat "$CORE/temp1_input") / 1000 ))
  log "  $1 | acer ${t1}/${t2}/${t3} C | coretemp_pkg=${pkg}C | load1=$(cut -d' ' -f1 /proc/loadavg) | fan_speed=$(cat "$F")"
  if [ "$pkg" -ge "$LIMIT_C" ]; then HOT=$((HOT+1)); else HOT=0; fi
  if [ "$pkg" -ge "$HARD_C" ] || [ "$HOT" -ge 2 ]; then
    log "[ABORTED] coretemp_pkg=${pkg}C (over ${LIMIT_C}C for ${HOT} consecutive sample(s); hard limit ${HARD_C}C)"
    exit 2
  fi
}

log "== Test started $(date) | model: $(cat "$ROOT/sys/class/dmi/id/product_name" 2>/dev/null) | kernel $(uname -r) =="
log "Note by ear: did the noise change at each step?"

if [ "${1:-}" = "persist" ]; then
  log "-- Persistence: fans at 100%, reload the module and observe --"
  echo "100,100" > "$F"; sleep 5; sample "before rmmod"
  rmmod linuwu_sense || { log "rmmod failed"; exit 1; }
  log "  module unloaded (no driver). LISTEN: are the fans still loud?"
  sleep 10
  insmod "${LINUWU_KO:-$HOME/src/Div-Linuwu-Sense/src/linuwu_sense.ko}" nitro_v4=1 \
    || { log "insmod failed; run: sudo modprobe acer_wmi"; exit 1; }
  sleep 2
  log "  module reloaded. fan_speed reads back = $(cat "$F")"
  log "  LISTEN: are the fans still loud even though fan_speed reads $(cat "$F")?"
  sleep 8
  sample "after reload"
  exit 0
fi

sample "baseline (auto)"
for pct in 40 60 80; do
  log "-- step ${pct}% --"
  echo "${pct},${pct}" > "$F" || { log "write refused at ${pct}"; exit 1; }
  for ((i=1; i<=DURATION; i++)); do sleep 1; sample "${pct}% t=${i}s"; done
done
log "Log saved to: $LOG"
