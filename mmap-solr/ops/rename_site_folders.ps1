<#
rename_site_folders.ps1 - Windows version of rename_site_folders.sh.
Renames photo folders to match the revised tblSite names.

Usage (E: is the drive letter of the external drive):
  powershell -ExecutionPolicy Bypass -File rename_site_folders.ps1 E:\          # dry run
  powershell -ExecutionPolicy Bypass -File rename_site_folders.ps1 E:\ -Apply   # rename

Renames folders called "YYYY_MM_DD <old name>" (or YYYY-MM-DD), keeping the date,
and undated folders called "<old name>" directly inside missing_site_name.
Never overwrites: if the new name already exists the folder is skipped.
Safe to run more than once. With -Apply, a log is written next to this script.
Keep the name list in step with rename_site_folders.sh.
#>
param(
    [Parameter(Mandatory = $true, Position = 0)][string]$TopDir,
    [switch]$Apply
)

if (-not (Test-Path -LiteralPath $TopDir -PathType Container)) {
    Write-Error "Not a directory: $TopDir"
    exit 2
}

# old folder name (without date) = new name; matching ignores case
$Names = @{
    'Ban Hadkor' = 'Ban Had Kor'
    'Ban Hadya' = 'Ban Had Ya'
    'Ban Hat Sangou' = 'Ban Hat Sang Ou'
    'Ban Huaykor' = 'Ban Huay Kor'
    'Ban Lesivilay' = 'Ban Le Sivilay'
    'Ban Phanom-near' = 'Ban Pha Nom-near'
    'Ban Phonsawaad' = 'Ban Phon Sa Waad'
    'Ban Sanghai' = 'Ban Sang Hai'
    'Ban Sanghai - near' = 'Ban Sang Hai - near'
    'Ban Sanghai East [Phu Saithong]' = 'Ban Sang Hai East [Phu Sai Thong]'
    'Ban Sanghai East - Phu Saithong' = 'Ban Sang Hai East [Phu Sai Thong]'
    'Ban Sopchek' = 'Ban Sop Chek'
    'Ban Vieng Sawan - near TVTL' = 'Ban Viengsawan - near TVTL'
    'Phokang mountain' = 'Pho Kang mountain'
    'Phuseesied Cave' = 'Phu See Sied Cave'
    'SaNam Nor Chong Thor' = 'Sa Nam Nor Chong Thor'
    'Suan Bangon Duangdala' = 'Suan Bang On Duang Da La'
    'Tham Pageo 1' = 'Tham Pa Geo 1'
    'Tham Pageo 2' = 'Tham Pa Geo 2'
    'Tham Pakeng' = 'Tham Pa Keng'
    'Tham Phavieng 1' = 'Tham Pha Vieng 1'
    'Tham Phavieng 2' = 'Tham Pha Vieng 2'
    'Tham Phouphathoon' = 'Tham Phou Pha Thoon'
    'Tham Saking' = 'Tham Sa King'
    'Tham Talo' = 'Tham Ta Lo'
    'Wat Hangkao' = 'Wat Hang Kao'
    'Seuang River at Ban Na Pho' = 'Seaung river at Ban Nah Pho'
    'Pha Tad Kae ComPlex' = 'Pha Tad Kae Cave Complex'
    'Pha Xot Rockshelter' = 'Pha Xot Rock shelter'
    'Ban Huangkor' = 'Ban Huay Kor'
    'Ban Sanghai East' = 'Ban Sang Hai East [Phu Sai Thong]'
    'Tham Pha Lum' = 'Tham Pha Noi Lum'
    'Pha Xot Rockshelter 2' = 'Pha Xot 02'
}

$Log = Join-Path $PSScriptRoot ("rename_site_folders_{0:yyyyMMdd_HHmmss}.tsv" -f (Get-Date))
$renamed = 0
$skipped = 0

# Longest paths first, so children are renamed before their parents
$folders = Get-ChildItem -LiteralPath $TopDir -Directory -Recurse -ErrorAction SilentlyContinue |
    Sort-Object { $_.FullName.Length } -Descending

foreach ($dir in $folders) {
    if ($dir.Name -match '^(\d{4}[-_]\d{2}[-_]\d{2} +)(.*)$') {
        $prefix = $Matches[1]
        $site = $Matches[2]
    } elseif ($dir.Parent.Name -eq 'missing_site_name') {
        $prefix = ''
        $site = $dir.Name
    } else {
        continue
    }
    if (-not $Names.ContainsKey($site)) { continue }

    $newName = $prefix + $Names[$site]
    if ($dir.Name -ceq $newName) { continue }
    $target = Join-Path $dir.Parent.FullName $newName
    $caseOnly = $dir.Name -eq $newName

    if (-not $caseOnly -and (Test-Path -LiteralPath $target)) {
        Write-Warning "SKIPPED, already exists: $target  (left $($dir.FullName))"
        $skipped++
        continue
    }

    if ($Apply) {
        try {
            if ($caseOnly) {
                $temp = $dir.FullName + '.renaming'
                [System.IO.Directory]::Move($dir.FullName, $temp)
                [System.IO.Directory]::Move($temp, $target)
            } else {
                [System.IO.Directory]::Move($dir.FullName, $target)
            }
        } catch {
            Write-Warning "FAILED: $($dir.FullName) - $($_.Exception.Message)"
            $skipped++
            continue
        }
        Add-Content -LiteralPath $Log -Value ("{0}`t{1}" -f $dir.FullName, $target)
        Write-Output "renamed: $($dir.FullName) -> $newName"
    } else {
        Write-Output "would rename: $($dir.FullName) -> $newName"
    }
    $renamed++
}

if ($Apply) {
    Write-Output "$renamed folder(s) renamed, $skipped skipped."
    if ($renamed -gt 0) { Write-Output "Log: $Log" }
} else {
    Write-Output "Dry run: $renamed folder(s) would be renamed, $skipped skipped. Use -Apply to do it."
}
if ($skipped -gt 0) { exit 1 }
