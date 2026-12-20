@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo === Gerando o Holocron.exe ===
echo.

if not exist ".venv\Scripts\python.exe" ( echo Rode instalar.bat primeiro. & pause & exit /b 1 )
if not exist "modelos\voices-v1.0.bin" ( echo Modelo de voz ausente. Rode instalar.bat primeiro. & pause & exit /b 1 )

".venv\Scripts\python.exe" -m pip install pyinstaller -q
if errorlevel 1 ( echo Falha ao instalar o PyInstaller. & pause & exit /b 1 )

echo [1/3] Empacotando ...
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --windowed --onedir ^
  --name Holocron --icon "holocron\recursos\holocron.ico" ^
  --collect-all kokoro_onnx --collect-all espeakng_loader ^
  --collect-data phonemizer --collect-data language_tags ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 ^
  --hidden-import pystray._win32 ^
  entrada_exe.py
if errorlevel 1 ( echo Falha ao gerar o executavel. & pause & exit /b 1 )

echo [2/3] Copiando os modelos de voz ...
if not exist "dist\Holocron\modelos" mkdir "dist\Holocron\modelos"
copy /y "modelos\kokoro-v1.0.int8.onnx" "dist\Holocron\modelos\" >nul
copy /y "modelos\voices-v1.0.bin" "dist\Holocron\modelos\" >nul

echo [3/3] Compactando ...
set VERSAO=
for /f "delims=" %%v in ('.venv\Scripts\python.exe -c "import holocron; print(holocron.VERSAO)"') do set VERSAO=%%v
if not defined VERSAO ( echo Falha ao ler a versao. & pause & exit /b 1 )
if exist "dist\Holocron-v%VERSAO%-windows.zip" del "dist\Holocron-v%VERSAO%-windows.zip"
powershell -NoProfile -Command "Compress-Archive -Path 'dist\Holocron' -DestinationPath 'dist\Holocron-v%VERSAO%-windows.zip'"
if errorlevel 1 ( echo Falha ao compactar. & pause & exit /b 1 )

echo.
echo Pronto: dist\Holocron\Holocron.exe
echo Zip para distribuir: dist\Holocron-v%VERSAO%-windows.zip
if not defined NAO_PAUSAR pause
