@echo off
setlocal enabledelayedexpansion

:: Intercept - Windows Runner Script
cd /d "%~dp0"

set "VENV_DIR=.venv"
set "PYTHON_EXE="

:: 1. Prefer project virtual environment
if exist "%VENV_DIR%\Scripts\python.exe" (
    set "PYTHON_EXE=%VENV_DIR%\Scripts\python.exe"
)

:: 2. Otherwise prefer the Windows py launcher (avoids Microsoft Store python stub)
if not defined PYTHON_EXE (
    where py >nul 2>nul
    if not errorlevel 1 (
        py --version >nul 2>nul
        if not errorlevel 1 set "PYTHON_EXE=py"
    )
)

:: 3. Fallback to python only if it actually executes
if not defined PYTHON_EXE (
    python --version >nul 2>nul
    if not errorlevel 1 set "PYTHON_EXE=python"
)

if not defined PYTHON_EXE (
    echo [ERROR] Could not find a working Python interpreter: .venv, py, or python.
    pause
    exit /b 1
)

:: CLI shortcuts
if /i "%~1"=="sim" goto :run_sim
if /i "%~1"=="eval" goto :run_eval
if /i "%~1"=="train" goto :run_train
if /i "%~1"=="sweep" goto :run_sweep
if /i "%~1"=="server" goto :run_server
if /i "%~1"=="test" goto :run_tests
if /i "%~1"=="tensorboard" goto :run_tensorboard
if /i "%~1"=="install" goto :install_deps
if not "%~1"=="" goto :usage

:menu
cls
echo ============================================
echo   Intercept - WTA Defensive Missile System
echo   Using: %PYTHON_EXE%
echo ============================================
echo.
echo   1. Run headless simulation (scripts\run_sim.py)
echo   2. Evaluate WTA heuristic baselines (scripts\evaluate.py)
echo   3. Launch web app / 3D console (http://127.0.0.1:8000)
echo   4. Train PPO model (scripts\train.py)
echo   5. Run Phase 4 Pareto sweep (scripts\sweep.py)
echo   6. Run unit tests (pytest)
echo   7. Launch TensorBoard (logs\)
echo   8. Create .venv and install dependencies
echo   0. Exit
echo.
set /p "CHOICE=Select an option [0-8]: "

if "%CHOICE%"=="1" goto :run_sim
if "%CHOICE%"=="2" goto :run_eval
if "%CHOICE%"=="3" goto :run_server
if "%CHOICE%"=="4" goto :run_train
if "%CHOICE%"=="5" goto :run_sweep
if "%CHOICE%"=="6" goto :run_tests
if "%CHOICE%"=="7" goto :run_tensorboard
if "%CHOICE%"=="8" goto :install_deps
if "%CHOICE%"=="0" exit /b 0
echo Invalid selection.
pause
goto :menu

:run_sim
set "SCENARIO=%~2"
if "%SCENARIO%"=="" set "SCENARIO=intercept\config\scenarios\mixed_salvo.yaml"
echo Running simulation with scenario: %SCENARIO%
%PYTHON_EXE% scripts\run_sim.py --scenario "%SCENARIO%"
goto :done

:run_eval
echo Evaluating WTA heuristic baselines...
%PYTHON_EXE% scripts\evaluate.py
goto :done

:run_train
set "OBJ=%~2"
if "%OBJ%"=="" set "OBJ=balanced"
echo Training PPO model (objective: %OBJ%)...
%PYTHON_EXE% scripts\train.py --objective "%OBJ%" --episodes 64 --eval
goto :done

:run_sweep
echo Running Phase 4 Pareto sweep and generating research report...
%PYTHON_EXE% scripts\sweep.py
goto :done

:run_server
echo Launching Intercept web server at http://127.0.0.1:8000 ...
%PYTHON_EXE% scripts\run_server.py
goto :done

:run_tests
echo Running tests...
%PYTHON_EXE% -m pytest
goto :done

:run_tensorboard
echo Launching TensorBoard on logs\ ...
%PYTHON_EXE% -m tensorboard.main --logdir logs
goto :done

:install_deps
if not exist "%VENV_DIR%\Scripts\python.exe" (
    echo Creating virtual environment in %VENV_DIR%...
    %PYTHON_EXE% -m venv "%VENV_DIR%"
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
echo Usage: run.bat [sim [scenario] ^| eval ^| server ^| train [objective] ^| sweep ^| test ^| tensorboard ^| install]
exit /b 1

:done
if "%~1"=="" (
    echo.
    pause
)
exit /b %errorlevel%
