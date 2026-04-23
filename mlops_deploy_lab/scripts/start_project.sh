#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"
RUN_DIR="${ROOT_DIR}/.run"
LOG_DIR="${ROOT_DIR}/logs"
ISSUE_MODE="${ISSUE_MODE:-none}"

mkdir -p "${RUN_DIR}" "${LOG_DIR}"

if [ ! -d "${VENV_DIR}" ]; then
  echo "Erro: ambiente virtual não encontrado em ${VENV_DIR}."
  echo "Execute antes: ./scripts/install_dependencies.sh"
  exit 1
fi

source "${VENV_DIR}/bin/activate"

if ! command -v uvicorn >/dev/null 2>&1; then
  echo "Erro: uvicorn não encontrado no ambiente virtual."
  echo "Execute antes: ./scripts/install_dependencies.sh"
  exit 1
fi

is_running() {
  local pid_file="$1"

  if [ ! -f "${pid_file}" ]; then
    return 1
  fi

  local pid
  pid="$(cat "${pid_file}")"

  if kill -0 "${pid}" >/dev/null 2>&1; then
    return 0
  fi

  rm -f "${pid_file}"
  return 1
}

start_service() {
  local name="$1"
  local port="$2"
  local module="$3"
  local extra_env="${4:-}"
  local pid_file="${RUN_DIR}/${name}.pid"
  local log_file="${LOG_DIR}/${name}.log"

  if is_running "${pid_file}"; then
    echo "${name} já está em execução com PID $(cat "${pid_file}")."
    return 0
  fi

  echo "Iniciando ${name} na porta ${port}..."
  if [ -n "${extra_env}" ]; then
    nohup env ${extra_env} uvicorn "${module}:app" --app-dir "${ROOT_DIR}" --host 127.0.0.1 --port "${port}" >"${log_file}" 2>&1 &
  else
    nohup uvicorn "${module}:app" --app-dir "${ROOT_DIR}" --host 127.0.0.1 --port "${port}" >"${log_file}" 2>&1 &
  fi
  local pid=$!
  echo "${pid}" > "${pid_file}"
  echo "${name} iniciado com PID ${pid}. Log: ${log_file}"
}

start_service "app_v1" "8001" "app_v1"
start_service "app_v2" "8002" "app_v2" "ISSUE_MODE=${ISSUE_MODE}"
start_service "router" "8000" "router"

echo
echo "Projeto inicializado."
echo "ISSUE_MODE atual da v2: ${ISSUE_MODE}"
echo "Health checks:"
echo "  http://127.0.0.1:8001/health"
echo "  http://127.0.0.1:8002/health"
echo "  http://127.0.0.1:8000/health"
