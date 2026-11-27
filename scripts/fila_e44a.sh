#!/usr/bin/env bash
# Fila do E44a (PLANO §21.7): rede e feições (camada 1) de Brooklyn e Queens, pelo mesmo código do E42.
# Cidade que já tem rede não é baixada de novo; rede que já tem feições é pulada.
# Uso: bash scripts/fila_e44a.sh   (grava o log em outputs/fila_e44a_<data>.log)
set -u
cd "$(dirname "$0")/.."
unset VIRTUAL_ENV
export PYTHONIOENCODING=utf-8
mkdir -p outputs
LOG="outputs/fila_e44a_$(date +%Y%m%d_%H%M).log"
log() { echo "== $* ($(date +%H:%M))" | tee -a "$LOG"; }

fetch() {  # $1 = place, $2 = consulta do OSM
  if ! ls networks/"$1"/*/manifesto.json >/dev/null 2>&1; then
    log "$1: baixando a rede"
    uv run urbansim network fetch --query "$2" --place "$1" >>"$LOG" 2>&1 || log "$1: ERRO na rede"
  fi
  ver=$(ls -d networks/"$1"/*/ 2>/dev/null | head -1 | xargs -r basename)
  [ -z "$ver" ] && return
  if ls networks/"$1"/"$ver"/feicoes/*/manifesto.json >/dev/null 2>&1; then
    log "$1: já tem feições, pulando"
  else
    log "$1 ($ver): baixando as feições"
    uv run urbansim network features --place "$1" --version "$ver" >>"$LOG" 2>&1 || log "$1: ERRO nas feições"
  fi
}

fetch nyc-brooklyn "Brooklyn, Kings County, New York, United States"
fetch nyc-queens "Queens, Queens County, New York, United States"
uv run urbansim network coverage >>"$LOG" 2>&1
log "fim"
