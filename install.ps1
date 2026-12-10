# WWScript + WWPode installer for Windows PowerShell
$ErrorActionPreference = "Stop"

$RepoArchive = "https://codeload.github.com/artemkolba321-spec/WWScript/zip/refs/heads/main"
$InstallRoot = if ($env:WW_SCRIPT_HOME) { $env:WW_SCRIPT_HOME } else { Join-Path $env:LOCALAPPDATA "WWScript" }
$Venv = Join-Path $InstallRoot "venv"
$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("wwscript-install-" + [guid]::NewGuid().ToString("N"))
$ZipPath = Join-Path $TempRoot "wwscript.zip"
$ExtractPath = Join-Path $TempRoot "source"

function Find-Python {
    $candidates = @(
        @{ Command = "py"; Prefix = @("-3.10") },
        @{ Command = "python"; Prefix = @() },
        @{ Command = "python3"; Prefix = @() }
    )
    foreach ($candidate in $candidates) {
        $exe = Get-Command $candidate.Command -ErrorAction SilentlyContinue
        if ($null -eq $exe) { continue }
        $PythonArgs = @($candidate.Prefix) + @("-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)")
        & $candidate.Command @PythonArgs 2>$null
        if ($LASTEXITCODE -eq 0) {
            return @{ Command = $candidate.Command; Prefix = $candidate.Prefix }
        }
    }
    throw "WWScript requires Python 3.10 or newer. Install Python and run this installer again."
}

try {
    New-Item -ItemType Directory -Force -Path $TempRoot | Out-Null
    $Python = Find-Python

    Write-Host "Downloading WWScript..."
    Invoke-WebRequest -Uri $RepoArchive -OutFile $ZipPath
    Expand-Archive -Path $ZipPath -DestinationPath $ExtractPath -Force
    $SourceRoot = Get-ChildItem -Path $ExtractPath -Directory | Select-Object -First 1
    if ($null -eq $SourceRoot) { throw "Could not find the downloaded source directory." }

    New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null
    if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
        $VenvArgs = @($Python.Prefix) + @("-m", "venv", $Venv)
        & $Python.Command @VenvArgs
        if ($LASTEXITCODE -ne 0) { throw "Could not create the Python virtual environment." }
    }

    $VenvPython = Join-Path $Venv "Scripts\python.exe"
    Write-Host "Installing WWScript and WWPode..."
    & $VenvPython -m pip install --upgrade pip
    if ($LASTEXITCODE -ne 0) { throw "Could not upgrade pip." }
    & $VenvPython -m pip install --upgrade $SourceRoot.FullName
    if ($LASTEXITCODE -ne 0) { throw "WWScript installation failed." }

    $ScriptsDir = Join-Path $Venv "Scripts"
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $PathEntries = @($UserPath -split ";" | Where-Object { $_ })
    if ($PathEntries -notcontains $ScriptsDir) {
        $NewUserPath = (@($PathEntries) + $ScriptsDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $NewUserPath, "User")
    }
    if (($env:Path -split ";") -notcontains $ScriptsDir) {
        $env:Path = "$ScriptsDir;$env:Path"
    }

    Write-Host ""
    Write-Host "WWScript and WWPode were installed."
    Write-Host "Commands: wws, wwp"
    Write-Host "The installer's current PowerShell session can use the commands now."
    Write-Host "New terminals will also find them through your user PATH."
}
finally {
    if (Test-Path $TempRoot) {
        Remove-Item -Recurse -Force $TempRoot
    }
}
