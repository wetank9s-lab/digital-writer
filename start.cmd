@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
py -3.12 dw.py test || goto failed
py -3.12 dw.py init || goto failed
py -3.12 dw.py gui || goto failed
exit /b 0
:failed
echo Check Python 3.12, Tcl/Tk, FTS5 and UTF-8 input files.
pause
exit /b 1
