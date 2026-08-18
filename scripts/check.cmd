@echo off
setlocal
set "UV_CACHE_DIR=%~dp0..\.uv-cache"

call uv run ruff format --check .
if errorlevel 1 exit /b 1

call uv run ruff check .
if errorlevel 1 exit /b 1

call uv run mypy
if errorlevel 1 exit /b 1

call uv run pytest --cov=context_smuggler --cov-report=term-missing
if errorlevel 1 exit /b 1

exit /b 0
