#!/usr/bin/env bash
# Teste de velocidades intermediárias de ventoinha — Acer Nitro AN515-54 + Linuwu-Sense
#
# Uso (como root, com o linuwu_sense já carregado):
#   sudo bash teste-velocidades.sh            # degraus 40, 60, 80 (%)
#   sudo bash teste-velocidades.sh persist    # teste de persistência após recarregar o módulo
#
# Segurança:
#  - qualquer saída (fim, Ctrl+C, erro) devolve as fans ao automático (0,0)
#  - se o coretemp ficar >= 80 C em 2 amostras seguidas (ou >= 95 C em uma), aborta e volta ao automático
#  - rode com o notebook parado (sem jogo, sem build pesado)
set -u

BASE=/sys/module/linuwu_sense/drivers/platform:acer-wmi/acer-wmi
F=$BASE/nitro_sense/fan_speed
LIMITE_C=80      # aborta se coretemp_pkg >= este valor em 2 amostras seguidas
HARD_C=95        # ...ou em 1 amostra se >= este valor (picos de turbo de 90 C são normais)
QUENTE=0
DURACAO=12       # segundos por degrau
LOG="$(dirname "$(readlink -f "$0")")/resultado-$(date +%Y%m%d-%H%M%S).log"

[ "$(id -u)" -eq 0 ] || { echo "Rode com sudo."; exit 1; }
[ -w "$F" ] || { echo "linuwu_sense não está carregado (falta $F)."; exit 1; }

hw() { ls -d "$BASE"/hwmon/hwmon* 2>/dev/null | head -1; }
log() { echo "$*" | tee -a "$LOG"; }

voltar_auto() {
  echo "0,0" > "$F" 2>/dev/null
  log "[fim] devolvido ao automático -> fan_speed=$(cat "$F" 2>/dev/null)"
}
trap voltar_auto EXIT
trap 'log "[interrompido]"; exit 130' INT TERM

# hwmon do coretemp (referência independente da Acer)
CORE=""
for d in /sys/class/hwmon/hwmon*; do
  [ "$(cat "$d/name" 2>/dev/null)" = "coretemp" ] && CORE=$d && break
done

amostra() {
  local H; H=$(hw)
  local t1=$(( $(cat "$H/temp1_input") / 1000 ))
  local t2=$(( $(cat "$H/temp2_input") / 1000 ))
  local t3=$(( $(cat "$H/temp3_input") / 1000 ))
  local pkg=0
  [ -n "$CORE" ] && pkg=$(( $(cat "$CORE/temp1_input") / 1000 ))
  log "  $1 | acer ${t1}/${t2}/${t3} C | coretemp_pkg=${pkg}C | load1=$(cut -d' ' -f1 /proc/loadavg) | fan_speed=$(cat "$F")"
  # o aborto usa o coretemp (referência do kernel), não o sensor da Acer
  if [ "$pkg" -ge "$LIMITE_C" ]; then QUENTE=$((QUENTE+1)); else QUENTE=0; fi
  if [ "$pkg" -ge "$HARD_C" ] || [ "$QUENTE" -ge 2 ]; then
    log "[ABORTADO] coretemp_pkg=${pkg}C (acima de ${LIMITE_C}C em ${QUENTE} amostra(s) seguida(s); duro=${HARD_C}C)"
    exit 2
  fi
}

log "== Teste iniciado $(date) | modelo: $(cat /sys/class/dmi/id/product_name) | kernel $(uname -r) =="
log "Anote de ouvido: o barulho mudou em cada degrau?"

if [ "${1:-}" = "persist" ]; then
  log "-- Persistência: fans em 100%, recarrega o módulo e observa --"
  echo "100,100" > "$F"; sleep 5; amostra "antes do rmmod"
  rmmod linuwu_sense || { log "falha no rmmod"; exit 1; }
  log "  módulo descarregado (sem driver). OUÇA: as fans continuam altas?"
  sleep 10
  insmod ${LINUWU_KO:-$HOME/src/Div-Linuwu-Sense/src/linuwu_sense.ko} nitro_v4=1 \
    || { log "falha no insmod; rode: sudo modprobe acer_wmi"; exit 1; }
  sleep 2
  log "  módulo recarregado. fan_speed lido = $(cat "$F")"
  log "  OUÇA: as fans seguem altas mesmo com fan_speed=$(cat "$F")?"
  sleep 8
  amostra "depois do reload"
  exit 0
fi

amostra "baseline (auto)"
for pct in 40 60 80; do
  log "-- degrau ${pct}% --"
  echo "${pct},${pct}" > "$F" || { log "escrita recusada em ${pct}"; exit 1; }
  for ((i=1; i<=DURACAO; i++)); do sleep 1; amostra "${pct}% t=${i}s"; done
done
log "Log salvo em: $LOG"
