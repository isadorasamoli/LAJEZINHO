@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Preparando o ambiente pela primeira vez. Pode levar alguns minutos...
  python -m venv .venv || goto erro
)
rem So reinstala quando o requirements.txt muda
fc /b requirements.txt .venv\instalado.txt >nul 2>&1 && goto rodar
echo Instalando as bibliotecas...
.venv\Scripts\python -m pip install --disable-pip-version-check -r requirements.txt || goto erro
copy /y requirements.txt .venv\instalado.txt >nul
:rodar
.venv\Scripts\python bot.py
pause
exit /b
:erro
echo Nao foi possivel instalar. Confira a internet e se o Python esta instalado.
pause
