# Syncs photos and GIS data from the MMAP "white external drive" (WEH) to the AWS
# EC2 server. It runs on any Windows computer the drive is plugged into, whatever
# the drive letter: everything it needs is in this folder (sync\ on the drive).
# See README.txt for what to put here.
#
# Double-click, at the top of the drive:
#   preview_sync.cmd   lists what would be uploaded and deleted; changes nothing
#   sync_to_aws.cmd    syncs
#
# The server folders are made to match the drive: what is not on the drive is
# deleted there. A folder that is missing or empty on the drive is left alone.
param([switch]$Preview)

$here = $PSScriptRoot
$drive = Split-Path -Parent $here
$rclone = Join-Path $here 'rclone.exe'
$config = Join-Path $here 'rclone.conf'
$key = Join-Path $here 'key.pem'
$log = Join-Path $here $(if ($Preview) { 'preview.log' } else { 'aws.log' })

foreach ($file in $rclone, $config) {
    if (-not (Test-Path -LiteralPath $file)) {
        Write-Host "Missing: $file (see README.txt)"
        exit 2
    }
}

# how to reach the server: wherever the drive is, the key is beside this script
$auth = @('--config', $config)
if (Test-Path -LiteralPath $key) {
    $auth += @('--sftp-key-file', $key)
} elseif (Select-String -LiteralPath $config -Pattern '^\s*key_file\s*=' -Quiet) {
    Write-Host "Missing: $key (see README.txt)"
    exit 2
}
$hosts = Join-Path $here 'known_hosts'
if (Test-Path -LiteralPath $hosts) { $auth += @('--sftp-known-hosts-file', $hosts) }
$options = $auth + @('--log-file', $log, '-v')

# folder on the drive = folder on the server.  Tablet Backups is not synced.
$server = 'AWSjbl:/mnt/images'
$folders = [ordered]@{
    '2025-2026 photos downloads' = "$server/LaosPhotos/2026_photos_downloads"
    'site photos'                = "$server/LaosPhotos/originals"
    'GIS Data'                   = "$server/MMAP_GIS_data"
}

Get-Date
if ($Preview) {
    Write-Host 'Preview: nothing will be changed.'
    if (Test-Path -LiteralPath $log) { Remove-Item -LiteralPath $log }
    $options += '--dry-run'
} else {
    Write-Host 'Relax, this may take a while. Do not interrupt the process, please.'
    $options += @('--progress', '--stats-one-line')
}

$failed = 0
foreach ($name in $folders.Keys) {
    $source = Join-Path $drive $name
    $first = Get-ChildItem -LiteralPath $source -File -Recurse -ErrorAction SilentlyContinue |
        Select-Object -First 1
    if (-not $first) {
        Write-Host "Skipped '$name': missing or empty on this drive."
        continue
    }
    Write-Host "Syncing '$name'..."
    & $rclone sync $source $folders[$name] @options
    if ($LASTEXITCODE -ne 0) {
        Write-Host "FAILED: '$name' (see $log)"
        $failed++
    }
}

if ($Preview) {
    if (Test-Path -LiteralPath $log) {
        $uploads = @(Select-String -LiteralPath $log -Pattern 'Skipped copy').Count
        $deletes = @(Select-String -LiteralPath $log -Pattern 'Skipped delete').Count
        Write-Host "Would upload $uploads and delete $deletes files. The list is in $log"
    }
} else {
    & $rclone copy $log "$server/LaosPhotos" @auth
}

Get-Date
if ($failed) {
    Write-Host "Finished, but $failed folder(s) FAILED."
    exit 1
}
Write-Host 'Done!'
