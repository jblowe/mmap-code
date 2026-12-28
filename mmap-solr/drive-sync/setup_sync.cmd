@echo off
rem setup_sync.cmd - puts everything needed to sync onto the WEH.
rem
rem Run once, on the computer that has been doing the syncing, signed in as the
rem user who runs it, with the drive plugged in. Keep the other files of this
rem folder beside it. If it cannot tell which drive is the WEH, name it:
rem   setup_sync.cmd D:\
set "SELF=%~f0"
set "TARGET=%~1"
powershell -NoProfile -ExecutionPolicy Bypass -Command "$t = [IO.File]::ReadAllText($env:SELF); Invoke-Expression $t.Substring($t.IndexOf('#PS' + 'START'))"
pause
exit /b

#PSSTART
$ErrorActionPreference = 'Stop'

function Fail($message) {
    Write-Host "STOPPED: $message" -ForegroundColor Red
    exit 1
}

function Exists($path) {
    [bool](Test-Path -LiteralPath $path -ErrorAction SilentlyContinue)
}

$from = Split-Path -Parent $env:SELF
$files = 'sync_to_aws.cmd', 'preview_sync.cmd', 'sync\sync.ps1', 'sync\README.txt'
foreach ($f in $files) {
    if (-not (Exists (Join-Path $from $f))) { Fail "missing beside this script: $f" }
}

# the drive: as given, or the one holding "site photos"
$drive = $env:TARGET
if (-not $drive) {
    $found = @([IO.DriveInfo]::GetDrives() |
        Where-Object { $_.IsReady -and (Exists (Join-Path $_.Name 'site photos')) })
    if ($found.Count -ne 1) {
        Fail "found $($found.Count) drives with a 'site photos' folder. Run: setup_sync.cmd D:\"
    }
    $drive = $found[0].Name
}
if (-not (Exists (Join-Path $drive 'site photos'))) { Fail "no 'site photos' folder in $drive" }
$drive = (Get-Item -LiteralPath $drive).FullName
$sync = Join-Path $drive 'sync'
Write-Host "Setting up $drive"

# rclone and its settings, as this computer uses them now
$places = @(
    (Join-Path $env:USERPROFILE 'Downloads\rclone\rclone.exe'),
    'C:\Users\mmap-user\Downloads\rclone\rclone.exe',
    (Join-Path $sync 'rclone.exe'))
$onPath = Get-Command rclone.exe -ErrorAction SilentlyContinue
if ($onPath) { $places += $onPath.Source }
$rclone = $places | Where-Object { Exists $_ } | Select-Object -First 1
if (-not $rclone) { Fail 'rclone.exe not found. Run this on the computer that does the syncing.' }

$config = [string](& $rclone config file | Where-Object { $_.Trim() } | Select-Object -Last 1)
$config = $config.Trim()
if (-not (Exists $config)) { Fail "no rclone settings at $config. Sign in as the user who runs the sync." }
$lines = [IO.File]::ReadAllLines($config)
if ($lines -match '^RCLONE_ENCRYPT_V') { Fail 'rclone.conf is encrypted, so this script cannot copy it.' }

# only the server's own section goes on the drive
$section = @()
$in = $false
foreach ($line in $lines) {
    if ($line -match '^\s*\[') { $in = $line.Trim() -eq '[AWSjbl]' }
    if ($in) { $section += $line }
}
if (-not $section) { Fail "no [AWSjbl] section in $config" }

# the file named on a "name = path" line of that section, or nothing
function Get-NamedFile($name) {
    $line = $section | Where-Object { $_ -match "^\s*$name\s*=\s*\S" } | Select-Object -First 1
    if (-not $line) { return $null }
    $path = ($line -split '=', 2)[1].Trim().Trim('"')
    $path = [Environment]::ExpandEnvironmentVariables($path)
    $path = [regex]::Replace($path, '\$\{?(\w+)\}?', {
        param($m) [Environment]::GetEnvironmentVariable($m.Groups[1].Value) })
    $path = $path -replace '^~', $env:USERPROFILE
    # the old sync.ps1 ran from this folder
    if (-not [IO.Path]::IsPathRooted($path)) { $path = Join-Path 'C:\Users\mmap-user' $path }
    if (-not (Exists $path)) { Fail "the $name named in rclone.conf is not there: $path" }
    return $path
}

$key = Get-NamedFile 'key_file'
$hosts = Get-NamedFile 'known_hosts_file'
if (-not $key -and -not ($section -match '^\s*(key_pem|pass)\s*=\s*\S')) {
    Fail 'rclone.conf has no key or password, so it would not work on another computer.'
}

New-Item -ItemType Directory -Force -Path $sync | Out-Null

# keep the previous sync.ps1, out of the way
$oldScript = Join-Path $drive 'sync.ps1'
if (Exists $oldScript) {
    $old = Join-Path $sync 'old'
    New-Item -ItemType Directory -Force -Path $old | Out-Null
    Move-Item -LiteralPath $oldScript -Destination $old -Force
}

foreach ($f in $files) {
    $source = (Get-Item -LiteralPath (Join-Path $from $f)).FullName
    $target = Join-Path $drive $f
    if ($source -ne $target) { Copy-Item -LiteralPath $source -Destination $target -Force }
}

$rcloneTo = Join-Path $sync 'rclone.exe'
if ($rclone -ne $rcloneTo) { Copy-Item -LiteralPath $rclone -Destination $rcloneTo -Force }
$configTo = Join-Path $sync 'rclone.conf'
[IO.File]::WriteAllLines($configTo, [string[]]$section)

$options = @('--config', $configTo)
if ($key) {
    $keyTo = Join-Path $sync 'key.pem'
    if ($key -ne $keyTo) { Copy-Item -LiteralPath $key -Destination $keyTo -Force }
    $options += @('--sftp-key-file', $keyTo)
}
if ($hosts) {
    $hostsTo = Join-Path $sync 'known_hosts'
    if ($hosts -ne $hostsTo) { Copy-Item -LiteralPath $hosts -Destination $hostsTo -Force }
    $options += @('--sftp-known-hosts-file', $hostsTo)
}

Write-Host 'Testing the connection to the server...'
& $rcloneTo lsd AWSjbl:/mnt/images/LaosPhotos @options
if ($LASTEXITCODE -ne 0) { Fail 'the files are in place, but the server could not be reached with them.' }

Write-Host "Done. Next: double-click preview_sync.cmd on $drive" -ForegroundColor Green
