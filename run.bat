@echo off
setlocal enabledelayedexpansion

:: Intercept - Windows Runner Script
cd /d "%~dp0"

set "VENV_DIR=.venv"
set "PYTHON_EXE=python"

if exist "%VENV_DIR%\Scripts\python.exe" (
    set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
)

:: If a command-line argument is provided, jump directly to that action
if /i "%~1"=="sim" goto :run_sim
if /i "%~1"=="server" goto :run_server
if /i "%~1"=="test" goto :run_tests
if /i "%~1"=="tensorboard" goto :run_tensorboard
if /i "%~1"=="install" goto :install_deps
if not "%~1"=="" goto :usage

:menu
cls
echo ============================================
echo   Intercept - WTA Defensive Missile System
echo ============================================
echo.
echo   1. Run headless simulation (scripts\run_sim.py)
echo   2. Run unit tests (pytest)
echo   3. Launch web server (scripts\run_server.py)
echo   4. Launch TensorBoard (logs\)
echo   5. Create venv and install dependencies
echo   0. Exit
echo.
set /p "CHOICE=Select an option [0-5]: "

if "%CHOICE%"=="1" goto :run_sim
if "%CHOICE%"=="2" goto :run_tests
if "%CHOICE%"=="3" goto :run_server
if "%CHOICE%"=="4" goto :run_tensorboard
if "%CHOICE%"=="5" goto :install_deps
if "%CHOICE%"=="0" exit /b 0
echo Invalid selection.
pause
goto :menu

:run_sim
if not exist "scripts\run_sim.py" (
    echo [ERROR] scripts\run_sim.py does not exist yet.
    echo Core simulation modules are still being implemented.
    pause
    exit /b 1
)
set "SCENARIO=%~2"
if "%SCENARIO%"=="" set "SCENARIO=intercept\config\scenarios\mixed_salvo.yaml"
echo Running simulation with scenario: %SCENARIO%
"%PYTHON_EXE%" scripts\run_sim.py --scenario "%SCENARIO%"
goto :done

:run_tests
echo Running pytest...
"%PYTHON_EXE%" -m pytest
goto :done

:run_server
if not exist "scripts\run_server.py" (
    echo [ERROR] scripts\run_server.py does not exist yet.
    pause
    exit /b 1
)
echo Launching Intercept web server...
"%PYTHON_EXE%" scripts\run_server.py
goto :done

:run_tensorboard
echo Launching TensorBoard on logs\ ...
"%PYTHON_EXE%" -m tensorboard.main --logdir logs
goto :done

:install_deps
if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo Creating virtual environment in %VENV_DIR%...
    python -m venv "%VENV_DIR%"
    if errorlevel 1 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)
set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
echo Upgrading pip and installing Intercept in editable mode...
"%PYTHON_EXE%" -m pip install --upgrade pip
"%PYTHON_EXE%" -m pip install -e ".[dev]"
goto :done

:usage
echo Usage: run.bat [sim [scenario_path] ^| test ^| server ^| tensorboard ^| install]
exit /b 1

:done
if "%~1"=="" (
    echo.
    pause
)
exit /b %errorlevel%
