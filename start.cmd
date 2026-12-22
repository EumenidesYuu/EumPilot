@echo off
cd /d "%~dp0"
setlocal
set PYTHONUTF8=1
set OP21_CONTAINER=
set OP21_TEST_DB=
set OP21_PORT=18721
if not exist .venv\Scripts\python.exe (
  py -3.12 -m venv .venv || exit /b 1
)
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt || exit /b 1
call npm.cmd ci --prefix frontend --no-audit --no-fund || exit /b 1
call npm.cmd run build --prefix frontend || exit /b 1
.venv\Scripts\python.exe backend\server.py
