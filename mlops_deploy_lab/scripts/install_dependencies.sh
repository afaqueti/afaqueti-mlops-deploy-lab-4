#!/usr/bin/env bash

set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${ROOT_DIR}/.venv"
PYTHON_BIN="${PYTHON_BIN:-python3}"

if ! command -v "${PYTHON_BIN}" >/dev/null 2>&1; then
  echo "Erro: Python não encontrado com o comando '${PYTHON_BIN}'."
  echo "Defina outro interpretador com: PYTHON_BIN=python ./scripts/install_dependencies.sh"
  exit 1
fi

if [ ! -d "${VENV_DIR}" ]; then
  echo "Criando ambiente virtual em ${VENV_DIR}..."
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
else
  echo "Ambiente virtual já existe em ${VENV_DIR}."
fi

source "${VENV_DIR}/bin/activate"

echo "Atualizando pip..."
python -m pip install --upgrade pip

echo "Instalando dependências do projeto..."
python -m pip install -r "${ROOT_DIR}/requirements.txt"

echo
echo "Instalação concluída."
echo "Para iniciar o projeto: ./scripts/start_project.sh"
