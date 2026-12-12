#!/usr/bin/env bash
# Teste SOB CARGA: compara a resposta térmica do CPU com a fan em 100/80/60/40% e automático.
# Acer Nitro AN515-54 + Linuwu-Sense. Gera CSV e um resumo (resumir.py).
# Carga padrão = 2 processos (WORKERS=N ajusta; 4 e 12 já saturaram o CPU com fan em 100% neste chassi).
#
#   sudo bash experiments/teste-estresse.sh
#   DURACAO=90 WORKERS=4 sudo -E bash experiments/teste-estresse.sh   # variações
#
# ANTES DE RODAR:
#   * Fique presente (~10-12 min), com o notebook NA TOMADA e em superfície firme (não na cama).
#   * Feche navegador e apps pesados. Linuwu-Sense carregado (docs/DRIVER.md).
#   * Você vai ouvir as fans em 100% e depois diminuindo. Anote de ouvido.
#
# SEGURANÇA:
#   * Ordem: 100% -> 80 -> 60 -> 40 -> automático. Cada degrau: carga de CPU por DURACAO s.
#   * Entre degraus: carga PARADA e fans em 100% até o CPU esfriar (comparação justa).
#   * Aborta o degrau (para a carga e esfria) se coretemp_pkg >= 90 C por 3 amostras seguidas
#     (~6 s) ou >= 97 C em UMA. Picos de turbo de ~90 C em 1 amostra são normais e ignorados.
#     Depois de QUALQUER aborto o teste inteiro termina (esfria e volta ao automático).
#   * Qualquer saída (fim, Ctrl+C, erro) para a carga, esfria com fans em 100% e volta ao automático.
#   * Só carga de CPU (sem GPU). Cuidado: é um teste que esquenta o notebook de verdade.
set -u

ROOT="${NITRO_ROOT:-}"      # só para testes com sysfs falso
BASE="$ROOT/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi"
F="$BASE/nitro_sense/fan_speed"
DURACAO="${DURACAO:-60}"
# Execuções reais no AN515-54: 12 e depois 4 processos levaram o CPU a ~90-92 C em 2 s
# COM A FAN EM 100%. Padrão agora: 2 processos. Se ainda saturar, use WORKERS=1.
WORKERS="${WORKERS:-2}"
RESFRIA_ATE="${RESFRIA_ATE:-62}"
RESFRIA_MAX="${RESFRIA_MAX:-120}"
SUSTENTADO_C=90
HARD_C=97
STEPS=("100,100" "80,80" "60,60" "40,40" "0,0")

HERE="$(dirname "$(readlink -f "$0")")"
STAMP="$(date +%Y%m%d-%H%M%S)"
LOG="$HERE/estresse-$STAMP.log"
CSV="$HERE/estresse-$STAMP.csv"

[ -n "$ROOT" ] || [ "$(id -u)" -eq 0 ] || { echo "Rode com sudo."; exit 1; }
[ -w "$F" ] || { echo "linuwu_sense não está carregado (falta $F). Veja docs/DRIVER.md."; exit 1; }

log() { echo "$*" | tee -a "$LOG"; }

CORE=""
for d in "$ROOT"/sys/class/hwmon/hwmon*; do
  [ "$(cat "$d/name" 2>/dev/null)" = "coretemp" ] && CORE=$d && break
done
[ -n "$CORE" ] || { echo "coretemp não encontrado."; exit 1; }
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
  log "[fim] carga parada; esfriando 15 s com fans em 100%..."
  sleep "${COOLDOWN_FINAL:-15}"
  echo "0,0" > "$F" 2>/dev/null
  log "[fim] devolvido ao automático -> fan_speed=$(cat "$F" 2>/dev/null)"
  log "CSV: $CSV"
  python3 "$HERE/resumir.py" "$CSV" 2>&1 | tee -a "$LOG"
}
trap cleanup EXIT
trap 'log "[interrompido]"; exit 130' INT TERM

echo "step,t,pkg,acer1,acer2,acer3,mhz,load1,nota" > "$CSV"
csv() { echo "${1/,/-},$2,$(pkg),$(acer 1),$(acer 2),$(acer 3),$(mhz),$(cut -d' ' -f1 /proc/loadavg),${3:-}" >> "$CSV"; }

esfriar() {
  log "-- esfriando (fans 100%, sem carga) até pkg <= ${RESFRIA_ATE} C --"
  echo "100,100" > "$F"
  local ok=0 t=0
  while [ "$t" -lt "$RESFRIA_MAX" ]; do
    sleep 3; t=$((t+3))
    if [ "$(pkg)" -le "$RESFRIA_ATE" ]; then ok=$((ok+1)); else ok=0; fi
    [ "$ok" -ge 2 ] && { log "   ok em ${t}s (pkg=$(pkg) C)"; return; }
  done
  log "   [aviso] não chegou a ${RESFRIA_ATE} C em ${RESFRIA_MAX}s (pkg=$(pkg) C); seguindo mesmo assim"
}

log "== Teste de estresse $(date) | $(cat "$ROOT/sys/class/dmi/id/product_name" 2>/dev/null) | kernel $(uname -r) =="
log "carga: $WORKERS processos | $DURACAO s por degrau | limites: ${SUSTENTADO_C} C sustentado / ${HARD_C} C duro"
log "Anote de ouvido: o ruído em cada degrau, e se ficou desconfortável."

ABORTOU=0
for step in "${STEPS[@]}"; do
  if [ "$ABORTOU" -eq 1 ]; then
    log "-- teste ENCERRADO: o degrau anterior abortou (não vamos esquentar mais) --"
    break
  fi
  esfriar
  log "-- degrau $step: carga ligada por ${DURACAO}s --"
  echo "$step" > "$F" || { log "escrita recusada em $step"; exit 1; }
  sleep 4   # a fan chega à velocidade antes da carga
  start_load
  quentes=0
  for ((t=2; t<=DURACAO; t+=2)); do
    sleep 2
    p=$(pkg)
    csv "$step" "$t"
    log "  $step t=${t}s | pkg=${p}C acer=$(acer 1)/$(acer 2)/$(acer 3)C | $(mhz) MHz"
    if [ "$p" -ge "$SUSTENTADO_C" ]; then quentes=$((quentes+1)); else quentes=0; fi
    if [ "$p" -ge "$HARD_C" ] || [ "$quentes" -ge 3 ]; then
      log "  [ABORTADO] degrau $step: pkg=${p}C (sustentado=${quentes} amostras; duro=${HARD_C}C)"
      csv "$step" "$t" "ABORTADO"
      ABORTOU=1
      break
    fi
  done
  stop_load
done
log "Teste concluído."
