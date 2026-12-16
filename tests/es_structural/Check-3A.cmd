@echo off
setlocal
set "NX_TEST_AUDIT=%~dp0..\..\tools\check_mes_structural_playback.py"
set "SRC=%~dp0..\..\src\Strategies\NinjexEsStructuralPortfolio"
set "COMPILER=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%COMPILER%" set "COMPILER=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
set "TESTDIR=%TEMP%\Ninjex3A_%RANDOM%_%RANDOM%"
mkdir "%TESTDIR%" || exit /b 1
"%COMPILER%" /nologo /target:exe /out:"%TESTDIR%\Check3A.exe" "%SRC%\StructuralReplay.cs" "%SRC%\PlaybackSlot.cs" "%SRC%\NinjexEsStructuralPlayback.cs" "%SRC%\StructuralPhase6.cs" "%SRC%\NinjexMesStructuralPlayback.cs" "%~dp0PlaybackHarness.cs" "%~dp0CheckPhase6.cs" "%~dp0CheckPlayback.cs"
if errorlevel 1 goto failed
"%TESTDIR%\Check3A.exe"
if errorlevel 1 goto failed
del "%TESTDIR%\Check3A.exe"
rmdir "%TESTDIR%"
exit /b 0
:failed
if exist "%TESTDIR%\Check3A.exe" del "%TESTDIR%\Check3A.exe"
rmdir "%TESTDIR%"
exit /b 1
