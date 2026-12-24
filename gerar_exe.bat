@echo off
rem Cria dist\MacroLoop.exe, que funciona em outros computadores sem instalar Python.
cd /d "%~dp0"
if not exist ".venv\pronto.txt" (
  echo Abra o iniciar.bat uma vez antes de gerar o executavel.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m pip install pyinstaller || goto erro
".venv\Scripts\python.exe" -m PyInstaller --noconfirm --clean --onefile --windowed --name MacroLoop ^
  --hidden-import pynput.keyboard._win32 --hidden-import pynput.mouse._win32 main.py || goto erro
echo.
echo Pronto: dist\MacroLoop.exe
pause
exit /b 0
:erro
echo.
echo A geracao falhou. Copie a mensagem acima para investigarmos.
pause
exit /b 1
