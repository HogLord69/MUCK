@echo off
rem The map workflow's menu (python foc.py), run with this folder's own Python.
rem Any of its commands works too:  "Map workflow.bat" doctor,  "Map workflow.bat" browse, ...
cd /d "%~dp0workflow"
"%~dp0python\python.exe" foc.py %*
pause
