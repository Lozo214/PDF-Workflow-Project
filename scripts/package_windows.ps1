param(
    [string]$PythonPath = ""
)

$ErrorActionPreference = "Stop"

$projectRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$appName = "PDF Workflow Assistant"
$distPath = Join-Path $projectRoot "dist"
$exePath = Join-Path $distPath "$appName.exe"
$zipPath = Join-Path $distPath "$appName.zip"
$workPath = Join-Path $env:TEMP "pdf-workflow-assistant-pyinstaller-build"
$srcPath = Join-Path $projectRoot "src"

function Test-GuiPython {
    param([string]$Candidate)

    if (-not $Candidate -or -not (Test-Path $Candidate)) {
        return $false
    }

    $previousErrorActionPreference = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $Candidate -c "import tkinter as tk; root = tk.Tk(); root.withdraw(); root.destroy(); print('tk ok')" *> $null
    $exitCode = $LASTEXITCODE
    $ErrorActionPreference = $previousErrorActionPreference
    return $exitCode -eq 0
}

function Find-GuiPython {
    $candidates = @()
    if ($PythonPath) {
        $candidates += $PythonPath
    }
    if ($env:PDF_WORKFLOW_PYTHON) {
        $candidates += $env:PDF_WORKFLOW_PYTHON
    }

    $commonRoots = @(
        "$env:LOCALAPPDATA\Programs\Python",
        "$env:ProgramFiles",
        "${env:ProgramFiles(x86)}",
        "$env:LOCALAPPDATA\Python"
    )

    foreach ($root in $commonRoots) {
        if (Test-Path $root) {
            $candidates += Get-ChildItem -Path $root -Recurse -Filter "python.exe" -ErrorAction SilentlyContinue |
                Select-Object -ExpandProperty FullName
        }
    }

    $shortcutRoots = @(
        "$env:APPDATA\Microsoft\Windows\Start Menu\Programs",
        "$env:ProgramData\Microsoft\Windows\Start Menu\Programs"
    )
    $shell = New-Object -ComObject WScript.Shell
    foreach ($root in $shortcutRoots) {
        if (Test-Path $root) {
            $candidates += Get-ChildItem -Path $root -Recurse -Filter "*.lnk" -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like "*Python*" } |
                ForEach-Object { $shell.CreateShortcut($_.FullName).TargetPath }
        }
    }

    foreach ($candidate in ($candidates | Select-Object -Unique)) {
        if (Test-GuiPython $candidate) {
            return $candidate
        }
    }

    throw @"
Could not find a Python install that can run tkinter.

Install the standard Windows Python installer from python.org, then run this script again.
During install, keep Tcl/Tk enabled. After that, either rerun normally or pass:

  .\scripts\package_windows.ps1 -PythonPath "C:\Path\To\Python\python.exe"
"@
}

$python = Find-GuiPython

Set-Location $projectRoot

Write-Host "Using Python: $python"

& $python -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) {
    throw "Dependency install failed with exit code $LASTEXITCODE."
}

if (Test-Path $exePath) {
    Remove-Item -LiteralPath $exePath
}
if (Test-Path $zipPath) {
    Remove-Item -LiteralPath $zipPath
}

& $python -m PyInstaller `
    --clean `
    --noconfirm `
    --windowed `
    --onefile `
    --icon (Join-Path $projectRoot "assets\app_icon.ico") `
    --add-data "$(Join-Path $projectRoot 'assets\app_icon.png');assets" `
    --paths $srcPath `
    --workpath $workPath `
    --name $appName `
    gui.py

if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed with exit code $LASTEXITCODE."
}

if (-not (Test-Path $exePath)) {
    throw "Build failed. Could not find expected executable: $exePath"
}

Compress-Archive -Path $exePath -DestinationPath $zipPath

Write-Host ""
Write-Host "Build complete."
Write-Host "Executable: $exePath"
Write-Host "Zip file:    $zipPath"
