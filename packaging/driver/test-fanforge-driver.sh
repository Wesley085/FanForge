#!/usr/bin/env bash
# Tests for packaging/driver/fanforge-driver using fake modprobe/modinfo (no root, no kernel changes).
#   bash packaging/driver/test-fanforge-driver.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HELPER="$HERE/fanforge-driver"
FAILS=0; RUNS=0

new_world() {  # $1 = initial modules (space separated)
  W="$(mktemp -d)"; mkdir -p "$W/bin" "$W/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi/nitro_sense"
  : > "$W/modules"; : > "$W/calls"
  for m in $1; do echo "$m 1 0 - Live 0x0" >> "$W/modules"; done
  FEATURE="$W/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi/nitro_sense"
  rmdir "$FEATURE" 2>/dev/null; mkdir -p "$W/hidden"   # the feature dir only exists while linuwu_sense is "loaded"
  cat > "$W/bin/modprobe" <<'STUB'
#!/usr/bin/env bash
# fake modprobe: state lives in $W/modules; FAIL_RMMOD_ACER / FAIL_LOAD_LINUWU / NO_FEATURE inject faults
echo "modprobe $*" >> "$W/calls"
F="$W/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi/nitro_sense"
if [ "$1" = "-r" ]; then
  [ "$2" = acer_wmi ] && [ -n "${FAIL_RMMOD_ACER:-}" ] && exit 1
  sed -i "/^$2 /d" "$W/modules"; [ "$2" = linuwu_sense ] && rm -rf "$F"; exit 0
fi
if [ "$1" = linuwu_sense ]; then
  [ -n "${FAIL_LOAD_LINUWU:-}" ] && exit 1
  grep -q '^acer_wmi ' "$W/modules" && exit 1   # the real modules conflict
  echo "linuwu_sense 1 0 - Live 0x0" >> "$W/modules"
  [ -z "${NO_FEATURE:-}" ] && { mkdir -p "$F"; echo "0,0" > "$F/fan_speed"; }
  exit 0
fi
if [ "$1" = acer_wmi ]; then grep -q '^linuwu_sense ' "$W/modules" && exit 1; echo "acer_wmi 1 0 - Live 0x0" >> "$W/modules"; exit 0; fi
exit 1
STUB
  cat > "$W/bin/modinfo" <<'STUB'
#!/usr/bin/env bash
[ -z "${NO_MODULE:-}" ]
STUB
  chmod +x "$W/bin/modprobe" "$W/bin/modinfo"
  export W
}

run() {  # run helper with the fakes; extra env via the caller
  FANFORGE_MODPROBE="$W/bin/modprobe" FANFORGE_MODINFO="$W/bin/modinfo" FANFORGE_PROC_MODULES="$W/modules" \
  FANFORGE_SYSFS="$W" FANFORGE_WAIT_TICKS=3 FANFORGE_SHUTTING_DOWN="${SHUT:-0}" bash "$HELPER" "$@" > "$W/out" 2>&1
  echo $? > "$W/rc"
}
mods() { awk '{print $1}' "$W/modules" | sort | tr '\n' ' '; }
check() {  # name, expected_rc, expected_modules
  RUNS=$((RUNS+1)); local rc; rc="$(cat "$W/rc")"; local got; got="$(mods)"
  if [ "$rc" = "$2" ] && [ "$got" = "$3" ]; then echo "ok   - $1"; else
    echo "FAIL - $1 (rc=$rc want $2; modules='$got' want '$3')"; sed 's/^/       /' "$W/out"; FAILS=$((FAILS+1)); fi
}

new_world "acer_wmi";                       run load;  check "swaps acer_wmi for linuwu_sense"            0 "linuwu_sense "
new_world "linuwu_sense";                   run load;  check "already loaded is a no-op"                  0 "linuwu_sense "
new_world "acer_wmi"; NO_MODULE=1 run load;           check "module not built: acer_wmi untouched"        1 "acer_wmi "
new_world "acer_wmi"; FAIL_RMMOD_ACER=1 run load;     check "cannot unload acer_wmi: nothing changed"     1 "acer_wmi "
new_world "acer_wmi"; FAIL_LOAD_LINUWU=1 run load;    check "linuwu load fails: acer_wmi restored"        1 "acer_wmi "
new_world "acer_wmi"; NO_FEATURE=1 run load;          check "no fan_speed: rolled back to acer_wmi"       1 "acer_wmi "
new_world "";                               run load;  check "neither loaded: just loads linuwu"          0 "linuwu_sense "
new_world "acer_wmi"; FAIL_LOAD_LINUWU=1 run load; grep -q 'modprobe acer_wmi' "$W/calls"; RUNS=$((RUNS+1))
  if [ $? -eq 0 ]; then echo "ok   - rollback really called modprobe acer_wmi"; else echo "FAIL - rollback did not call modprobe acer_wmi"; FAILS=$((FAILS+1)); fi

new_world "acer_wmi"; run load; echo "40,40" > "$FEATURE/fan_speed"; run unload
  RUNS=$((RUNS+1)); if [ "$(cat "$W/rc")" = 0 ] && [ "$(mods)" = "acer_wmi " ] && grep -q 'fans handed back' "$W/out"; then
    echo "ok   - unload hands fans back and restores acer_wmi"; else echo "FAIL - unload"; cat "$W/out"; FAILS=$((FAILS+1)); fi
new_world "acer_wmi"; run load; SHUT=1 run unload;    check "unload during shutdown does not reload acer_wmi" 0 ""
new_world "acer_wmi"; run status; RUNS=$((RUNS+1)); if grep -q 'acer_wmi: loaded' "$W/out"; then echo "ok   - status"; else echo "FAIL - status"; FAILS=$((FAILS+1)); fi
new_world "acer_wmi"; run bogus;                      check "unknown command is rejected"             2 "acer_wmi "

echo; echo "$((RUNS-FAILS))/$RUNS passed"; [ "$FAILS" -eq 0 ]
