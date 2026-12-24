@echo off
rem Abre o MacroLoop. Na primeira vez, instala o que falta em uma pasta propria (.venv).
cd /d "%~dp0"
if exist ".venv\pronto.txt" goto abrir
where py >nul 2>nul
if errorlevel 1 (
  echo Python nao encontrado. Instale em https://www.python.org/downloads/ e abra este arquivo de novo.
  pause
  exit /b 1
)
echo Preparando o MacroLoop pela primeira vez...
py -3 -m venv .venv || goto erro
".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto erro
echo ok> ".venv\pronto.txt"
:abrir
start "" ".venv\Scripts\pythonw.exe" main.py %1
exit /b 0
:erro
echo.
echo A instalacao falhou. Copie a mensagem acima para investigarmos.
pause
exit /b 1
