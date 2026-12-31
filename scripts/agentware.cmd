@rem Starts scripts/agentware from PowerShell and cmd. No Python and no program is taken from the open folder.
@setlocal EnableExtensions DisableDelayedExpansion & if not defined NoDefaultCurrentDirectoryInExePath set "NoDefaultCurrentDirectoryInExePath=memfor"
@setlocal & set "AW_PY=" & set "PYTHON_MANAGER_AUTOMATIC_INSTALL=false"
@for %%P in (python3.exe python.exe "py.exe -3") do @if not defined AW_PY %%~P -I -S -c "import sys; sys.exit(sys.version_info[0] != 3)" <nul >nul 2>&1 && set "AW_PY=%%~P"
@if not defined AW_PY echo agentware needs Python 3, and no working one was found. Install it with: winget install -e --id Python.Python.3.13 -- then open a new terminal. 1>&2 & exit /b 127
@endlocal & %AW_PY% -X memfor=cmd "%~dp0agentware" %*
