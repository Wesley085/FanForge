#!/usr/bin/env bash
# Stress test: compares the CPU thermal response with the fan at 100/80/60/40% and automatic.
# Acer Nitro AN515-54 + Linuwu-Sense. Writes a CSV and prints a summary (summarize.py).
#
#   sudo bash stress-test.sh
#   DURATION=90 WORKERS=1 sudo -E bash stress-test.sh      # variations
#
# Default load = 2 processes. In real runs on the AN515-54, 12 and 4 processes already
# drove the CPU to ~90-92 C within 2 s WITH THE FAN AT 100%; use WORKERS=1 if 2 still saturates.
#
# BEFORE RUNNING:
#   * Stay present (~10-12 min), laptop PLUGGED IN and on a firm surface (not a bed).
#   * Close the browser and heavy apps. Linuwu-Sense loaded (see docs/DRIVER.md).
#   * You will hear the fans at 100% and then slowing down. Take notes by ear.
#
# SAFETY:
#   * Order: 100% -> 80 -> 60 -> 40 -> automatic. Each step: CPU load for DURATION s.
#   * Between steps: load STOPPED and fans at 100% until the CPU cools (fair comparison).
#   * Aborts (stops the load and cools down) if coretemp_pkg >= 90 C for 3 consecutive
#     samples (~6 s) or >= 97 C on ONE. Single-sample turbo spikes to ~90 C are normal.
#   * After ANY abort the whole test ends (cool down, then back to automatic).
#   * Any exit (end, Ctrl+C, error) stops the load, cools with fans at 100% and
#     returns to automatic.
#   * CPU load only (no GPU). This really heats the laptop.
set -u

ROOT="${FANFORGE_SYSFS_ROOT:-}"      # only for tests against a fake sysfs
BASE="$ROOT/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi"
F="$BASE/nitro_sense/fan_speed"
DURATION="${DURATION:-60}"
WORKERS="${WORKERS:-2}"
COOL_TO="${COOL_TO:-62}"
COOL_MAX="${COOL_MAX:-120}"
SUSTAINED_C=90
HARD_C=97
STEPS=("100,100" "80,80" "60,60" "40,40" "0,0")

HERE="$(dirname "$(readlink -f "$0")")"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$HERE/stress-test-$STAMP.log"
CSV="$HERE/stress-test-$STAMP.csv"

[ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || { echo "Run with sudo."; exit 1; }
[ -w "$F" ] || { echo "linuwu_sense is not loaded (missing $F). See docs/DRIVER.md."; exit 1; }

log() { echo "$*" | tee -a "$LOG"; }

CORE=""
for d in "$ROOT"/sys/class/hwmon/hwmon*; do
  [ "$(cat "$d/name" 2>/dev/null)" = "coretemp" ] && CORE=$d && break
done
[ -n "$CORE" ] || { echo "coretemp not found."; exit 1; }
ACER=$(ls -d "$BASE"/hwmon/hwmon* 2>/dev/null | head -1)

pkg()  { echo $(( $(cat "$CORE/temp1_input") / 1000 )); }
acer() { [ -n "$ACER" ] && echo $(( $(cat "$ACER/temp$1_input" 2>/dev/null || echo 0) / 1000 )) || echo 0; }
mhz()  {
  local f=("$ROOT"/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq)
  [ -e "${f[0]}" ] || { echo 0; return; }
  cat "${f[@]}" | awk '{s+=$1; n++} END{ if(n) printf "%d", s/n/1000; else print 0 }'
}

PIDS=()
start_load() {
  PIDS=()
  for ((i=0; i<WORKERS; i++)); do
    nice -n 10 python3 -c 'import math
while True: math.sqrt(1234.5678)' &
    PIDS+=($!)
  done
}
stop_load() {
  [ "${#PIDS[@]}" -gt 0 ] || return 0
  kill "${PIDS[@]}" 2>/dev/null
  wait "${PIDS[@]}" 2>/dev/null
  PIDS=()
}

cleanup() {
  trap - EXIT INT TERM
  stop_load
  echo "100,100" > "$F" 2>/dev/null
  log "[done] load stopped; cooling for ${FINAL_COOLDOWN:-15} s with fans at 100%..."
  sleep "${FINAL_COOLDOWN:-15}"
  echo "0,0" > "$F" 2>/dev/null
  log "[done] returned to automatic -> fan_speed=$(cat "$F" 2>/dev/null)"
  log "CSV: $CSV"
  python3 "$HERE/summarize.py" "$CSV" 2>&1 | tee -a "$LOG"
}
trap cleanup EXIT
trap 'log "[interrupted]"; exit 130' INT TERM

echo "step,t,pkg,acer1,acer2,acer3,mhz,load1,note" > "$CSV"
csv() { echo "${1/,/-},$2,$(pkg),$(acer 1),$(acer 2),$(acer 3),$(mhz),$(cut -d' ' -f1 /proc/loadavg),${3:-}" >> "$CSV"; }

cool_down() {
  log "-- cooling down (fans 100%, no load) until pkg <= ${COOL_TO} C --"
  echo "100,100" > "$F"
  local ok=0 t=0
  while [ "$t" -lt "$COOL_MAX" ]; do
    sleep 3; t=$((t+3))
    if [ "$(pkg)" -le "$COOL_TO" ]; then ok=$((ok+1)); else ok=0; fi
    [ "$ok" -ge 2 ] && { log "   ok after ${t}s (pkg=$(pkg) C)"; return; }
  done
  log "   [warning] did not reach ${COOL_TO} C within ${COOL_MAX}s (pkg=$(pkg) C); continuing anyway"
}

log "== Stress test $(date) | $(cat "$ROOT/sys/class/dmi/id/product_name" 2>/dev/null) | kernel $(uname -r) =="
log "load: $WORKERS processes | $DURATION s per step | limits: ${SUSTAINED_C} C sustained / ${HARD_C} C hard"
log "Take notes by ear: the noise at each step, and whether it became uncomfortable."

ABORTED=0
for step in "${STEPS[@]}"; do
  if [ "$ABORTED" -eq 1 ]; then
    log "-- test ENDED: the previous step aborted (we will not heat it further) --"
    break
  fi
  cool_down
  log "-- step $step: load on for ${DURATION}s --"
  echo "$step" > "$F" || { log "write refused at $step"; exit 1; }
  sleep 4   # let the fan reach speed before the load starts
  start_load
  hot=0
  for ((t=2; t<=DURATION; t+=2)); do
    sleep 2
    p=$(pkg)
    csv "$step" "$t"
    log "  $step t=${t}s | pkg=${p}C acer=$(acer 1)/$(acer 2)/$(acer 3)C | $(mhz) MHz"
    if [ "$p" -ge "$SUSTAINED_C" ]; then hot=$((hot+1)); else hot=0; fi
    if [ "$p" -ge "$HARD_C" ] || [ "$hot" -ge 3 ]; then
      log "  [ABORTED] step $step: pkg=${p}C (sustained=${hot} samples; hard=${HARD_C}C)"
      csv "$step" "$t" "ABORTED"
      ABORTED=1
      break
    fi
  done
  stop_load
done
log "Test finished."
