@echo off
rem Start de Lightbook web-UI. De tool opent zelf de browser zodra hij klaar is.
cd /d "%~dp0"
".venv\Scripts\python.exe" -m lightbook web --port 8770
