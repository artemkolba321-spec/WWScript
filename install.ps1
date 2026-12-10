# WWScript + WWPode installer for Windows PowerShell
$ErrorActionPreference = "Stop"

$RepoArchive = "https://codeload.github.com/artemkolba321-spec/WWScript/zip/refs/heads/main"
$InstallRoot = if ($env:WWSCRIPT_HOME) { $env:WWSCRIPT_HOME } else { Join-Path $env:LOCALAPPDATA "WWScript" }
$Venv = Join-Path $InstallRoot "venv"
$TempRoot = Join-Path ([System.IO.Path]::GetTempPath()) ("wwscript-install-" + [guid]::NewGuid().ToString("N"))
$ZipPath = Join-Path $TempRoot "wwscript.zip"
$ExtractPath = Join-Path $TempRoot "source"

function Refresh-Path {
    $MachinePath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $env:Path = "$UserPath;$MachinePath"
}

function Test-PythonCommand($Command, $Prefix) {
    $resolved = Get-Command $Command -ErrorAction SilentlyContinue
    if ($null -eq $resolved -or $resolved.CommandType -ne "Application") { return $null }

    # Ignore the Microsoft Store execution-alias stubs; they are not Python.
    if ($resolved.Source -match "\\Microsoft\\WindowsApps\\python(?:3)?\.exe$") { return $null }

    $oldErrorAction = $ErrorActionPreference
    try {
        $ErrorActionPreference = "Continue"
        $pythonArgs = @($Prefix) + @("-c", "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)")
        & $resolved.Source @pythonArgs 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            return @{ Command = $resolved.Source; Prefix = @($Prefix) }
        }
    } catch {
        # A broken command or Store alias should not stop discovery.
    } finally {
        $ErrorActionPreference = $oldErrorAction
    }
    return $null
}

function Find-Python {
    Refresh-Path
    $candidates = @(
        @{ Command = "py"; Prefix = @("-3") },
        @{ Command = "python"; Prefix = @() },
        @{ Command = "python3"; Prefix = @() }
    )
    foreach ($candidate in $candidates) {
        $found = Test-PythonCommand $candidate.Command $candidate.Prefix
        if ($null -ne $found) { return $found }
    }

    $winget = Get-Command "winget" -ErrorAction SilentlyContinue
    if ($null -ne $winget) {
        Write-Host "Python 3.12 was not found. Installing it with Windows Package Manager..."
        & $winget.Source install --id Python.Python.3.12 --exact --scope user --silent --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -ne 0) {
            throw "Python installation through winget failed. Install Python 3.10+ from https://www.python.org/downloads/windows/ and run this installer again."
        }
        Refresh-Path
        foreach ($candidate in $candidates) {
            $found = Test-PythonCommand $candidate.Command $candidate.Prefix
            if ($null -ne $found) { return $found }
        }
        $python312 = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
        if (Test-Path $python312) {
            $found = Test-PythonCommand $python312 @()
            if ($null -ne $found) { return $found }
        }
    }

    throw "Python 3.10 or newer is required. Install it from https://www.python.org/downloads/windows/, enable the option to add Python to PATH, then run this installer again."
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

    # Persist the Scripts directory in the user's PATH.
    $ScriptsDir = Join-Path $Venv "Scripts"
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    $PathEntries = @($UserPath -split ";" | Where-Object { $_ -and $_.Trim() })
    $AlreadyInUserPath = $PathEntries | Where-Object {
        [string]::Equals($_.TrimEnd("\\"), $ScriptsDir.TrimEnd("\\"), [StringComparison]::OrdinalIgnoreCase)
    }
    if (-not $AlreadyInUserPath) {
        $NewUserPath = (@($PathEntries) + $ScriptsDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $NewUserPath, "User")
    }

    if (($env:Path -split ";") -notcontains $ScriptsDir) {
        $env:Path = "$ScriptsDir;$env:Path"
    }

    Write-Host ""
    Write-Host "WWScript and WWPode were installed."
    Write-Host "Commands: wws, wwp"
    Write-Host "The commands are available in this PowerShell session and future terminals."
    if ($AlreadyInUserPath) {
        Write-Host "The Scripts directory was already present in your user PATH."
    } else {
        Write-Host "Added $ScriptsDir to your user PATH."
    }
}
finally {
    if (Test-Path $TempRoot) {
        Remove-Item -Recurse -Force $TempRoot
    }
}
