@echo off
rem Fetchlark developer tasks, for Windows.
rem
rem `make check` runs exactly what continuous integration runs, in the same
rem order, so a green run here means a green run there.

setlocal
set "PYTHON_VERSION=3.12"
set "COVERAGE_FLOOR=80"
set "LOCKED_REQUIREMENTS=requirements-locked.txt"
if "%QT_QPA_PLATFORM%"=="" set "QT_QPA_PLATFORM=offscreen"

set "TARGET=%~1"
if "%TARGET%"=="" set "TARGET=help"

if /I "%TARGET%"=="help"      goto :help
if /I "%TARGET%"=="install"   goto :install
if /I "%TARGET%"=="run"       goto :run
if /I "%TARGET%"=="cli"       goto :cli
if /I "%TARGET%"=="test"      goto :test
if /I "%TARGET%"=="cov"       goto :cov
if /I "%TARGET%"=="lint"      goto :lint
if /I "%TARGET%"=="typecheck" goto :typecheck
if /I "%TARGET%"=="audit"     goto :audit
if /I "%TARGET%"=="check"     goto :check
if /I "%TARGET%"=="clean"     goto :clean

echo Unknown target "%TARGET%".
goto :help

:help
echo   install      Create the environment and install every dependency
echo   run          Start the graphical interface
echo   cli          Show the command-line help
echo   test         Run the test suite
echo   cov          Run the test suite with a coverage report
echo   lint         Check formatting and lint rules
echo   typecheck    Run mypy in strict mode
echo   audit        Audit the locked dependencies for known vulnerabilities
echo   check        Run everything CI runs, in CI's order
echo   clean        Remove caches, coverage output and build artefacts
exit /b 0

:install
uv sync --dev --python %PYTHON_VERSION% || exit /b 1
uv run pre-commit install || exit /b 1
exit /b 0

:run
set "QT_QPA_PLATFORM="
uv run python -m fetchlark || exit /b 1
exit /b 0

:cli
uv run fetchlark --help || exit /b 1
exit /b 0

:test
uv run pytest || exit /b 1
exit /b 0

:cov
uv run pytest --cov --cov-report=term-missing --cov-fail-under=%COVERAGE_FLOOR% || exit /b 1
exit /b 0

:lint
uv run ruff check . || exit /b 1
uv run ruff format --check . || exit /b 1
exit /b 0

:typecheck
uv run mypy || exit /b 1
exit /b 0

:audit
uv export --frozen --no-emit-project --all-extras --format requirements-txt --output-file %LOCKED_REQUIREMENTS% || exit /b 1
uvx pip-audit --strict --requirement %LOCKED_REQUIREMENTS% || exit /b 1
exit /b 0

:check
call "%~f0" lint || exit /b 1
call "%~f0" typecheck || exit /b 1
call "%~f0" cov || exit /b 1
call "%~f0" audit || exit /b 1
exit /b 0

:clean
if exist .pytest_cache rmdir /s /q .pytest_cache
if exist .ruff_cache rmdir /s /q .ruff_cache
if exist .mypy_cache rmdir /s /q .mypy_cache
if exist .hypothesis rmdir /s /q .hypothesis
if exist htmlcov rmdir /s /q htmlcov
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist .coverage del /q .coverage
if exist coverage.xml del /q coverage.xml
if exist %LOCKED_REQUIREMENTS% del /q %LOCKED_REQUIREMENTS%
for /d /r %%d in (__pycache__) do @if exist "%%d" rmdir /s /q "%%d"
for /d /r %%d in (*.egg-info) do @if exist "%%d" rmdir /s /q "%%d"
exit /b 0
