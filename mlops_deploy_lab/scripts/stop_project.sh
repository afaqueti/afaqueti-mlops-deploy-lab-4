#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUN_DIR="${ROOT_DIR}/.run"

stop_service() {
  local name="$1"
  local pid_file="${RUN_DIR}/${name}.pid"

  if [ ! -f "${pid_file}" ]; then
    echo "${name}: PID file não encontrado, nada para parar."
    return 0
  fi

  local pid
  pid="$(cat "${pid_file}")"

  if kill -0 "${pid}" >/dev/null 2>&1; then
    echo "Parando ${name} (PID ${pid})..."
    kill "${pid}"
  else
    echo "${name}: PID ${pid} não está mais em execução."
  fi

  rm -f "${pid_file}"
}

if [ ! -d "${RUN_DIR}" ]; then
  echo "Diretório ${RUN_DIR} não existe. Nada para parar."
  exit 0
fi

stop_service "app_v1"
stop_service "app_v2"
stop_service "router"

echo
echo "Encerramento concluído."
