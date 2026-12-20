@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Instalacao do Holocron ===
echo.

where py >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado. Instale o Python 3.12 em https://www.python.org/downloads/
  echo e marque "Add python.exe to PATH" durante a instalacao.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo [1/3] Criando ambiente virtual .venv ...
  py -3.12 -m venv .venv || py -3 -m venv .venv
  if errorlevel 1 ( echo Falha ao criar o ambiente virtual. & pause & exit /b 1 )
) else (
  echo [1/3] Ambiente virtual ja existe.
)

echo [2/3] Instalando dependencias ...
".venv\Scripts\python.exe" -m pip install --upgrade pip -q
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 ( echo Falha ao instalar dependencias. & pause & exit /b 1 )

echo [3/3] Baixando o modelo de voz Kokoro (cerca de 120 MB) ...
if not exist modelos mkdir modelos
set BASE=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
if not exist "modelos\kokoro-v1.0.int8.onnx" curl.exe -L --fail -o "modelos\kokoro-v1.0.int8.onnx" "%BASE%/kokoro-v1.0.int8.onnx"
if not exist "modelos\voices-v1.0.bin" curl.exe -L --fail -o "modelos\voices-v1.0.bin" "%BASE%/voices-v1.0.bin"
if not exist "modelos\voices-v1.0.bin" ( echo Falha ao baixar o modelo. & pause & exit /b 1 )

echo.
echo Pronto! Para abrir, de dois cliques em Holocron.pyw.
echo Para iniciar com o Windows: icone na bandeja ^> Configuracoes ^> "Iniciar o Holocron com o Windows".
pause
