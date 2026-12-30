<#
.SYNOPSIS
  ModelBank one-line installer for Windows (PowerShell).
.USAGE
  irm https://raw.githubusercontent.com/modelbank-ai/modelbank/main/scripts/install.ps1 | iex
#>

$ErrorActionPreference = "Stop"

$Repo = "modelbank-ai/modelbank"
$InstallDir = if ($env:MODELBANK_INSTALL_DIR) { $env:MODELBANK_INSTALL_DIR } else { Join-Path $env:LOCALAPPDATA "ModelBank" }
$RequestedTag = if ($env:MODELBANK_VERSION) { $env:MODELBANK_VERSION } else { "latest" }

function Write-MBLog([string]$Message) {
    Write-Host "[ModelBank] $Message"
}

if ($RequestedTag -eq "latest") {
    $Release = Invoke-RestMethod -Uri "https://api.github.com/repos/$Repo/releases/latest" -Headers @{ "User-Agent" = "ModelBank-Installer" }
    $Tag = $Release.tag_name
} else {
    $Tag = if ($RequestedTag.StartsWith("v")) { $RequestedTag } else { "v$RequestedTag" }
}

if (-not $Tag) {
    throw "Unable to determine latest release tag for $Repo."
}

$ZipAsset = "ModelBank-$Tag-windows-x64.zip"
$ZipUrl = "https://github.com/$Repo/releases/download/$Tag/$ZipAsset"
$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("modelbank_install_" + [Guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null

try {
    $ZipPath = Join-Path $TempDir $ZipAsset
    Write-MBLog "Downloading $ZipAsset..."
    Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath -UseBasicParsing

    Write-MBLog "Stopping any running ModelBank processes..."
    Get-Process -Name "ModelBank*", "modelbank*" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep -Milliseconds 300

    Write-MBLog "Extracting to $InstallDir..."
    Expand-Archive -Path $ZipPath -DestinationPath $InstallDir -Force

    # Add InstallDir to user PATH if missing (resolves modelbank.exe CLI)
    $UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $UserPath) { $UserPath = "" }
    $Parts = $UserPath -split ";" | Where-Object { $_ -ne "" }
    if ($Parts -notcontains $InstallDir) {
        $NewPath = ($Parts + $InstallDir) -join ";"
        [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
        $env:Path = "$env:Path;$InstallDir"
        Write-MBLog "Added $InstallDir to your user PATH."
    }

    $GuiExe = Join-Path $InstallDir "ModelBank-Studio.exe"
    $CliExe = Join-Path $InstallDir "modelbank.exe"

    if (Test-Path $GuiExe) {
        try {
            $StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
            if (-not (Test-Path $StartMenuDir)) {
                New-Item -ItemType Directory -Path $StartMenuDir -Force | Out-Null
            }
            $ShortcutPath = Join-Path $StartMenuDir "ModelBank Studio.lnk"
            $WshShell = New-Object -ComObject WScript.Shell
            $Shortcut = $WshShell.CreateShortcut($ShortcutPath)
            $Shortcut.TargetPath = $GuiExe
            $Shortcut.WorkingDirectory = $InstallDir
            $Shortcut.Description = "ModelBank Studio — 4-Tier Self-Evolving AI Studio"
            $Shortcut.Save()
            Write-MBLog "Created Start Menu shortcut: $ShortcutPath"
        } catch {
            Write-MBLog "Note: could not create Start Menu shortcut ($($_.Exception.Message))"
        }
    }

    Write-MBLog "Installed ModelBank $Tag successfully!"
    if (Test-Path $GuiExe) {
        Write-MBLog "Desktop App : $GuiExe"
    }
    if (Test-Path $CliExe) {
        Write-MBLog "CLI Tool    : $CliExe  (try: modelbank doctor)"
    }
} finally {
    if (Test-Path $TempDir) {
        Remove-Item -Path $TempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}
