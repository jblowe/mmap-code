<#
rename_site_folders.ps1 - Windows version of rename_site_folders.sh.
Renames photo folders to match the revised tblSite names.

Usage (E: is the drive letter of the external drive):
  powershell -ExecutionPolicy Bypass -File rename_site_folders.ps1 E:\          # dry run
  powershell -ExecutionPolicy Bypass -File rename_site_folders.ps1 E:\ -Apply   # rename

1. Renames folders called "YYYY_MM_DD <old name>" (or YYYY-MM-DD), keeping the date,
   and undated folders called "<old name>" directly inside missing_site_name.
2. Makes the few renames and file moves already made by hand on EC2, so that a
   sync from the drive keeps them.
3. Moves each missing_site_name\<site> folder whose site is known up a level, to
   "YYYY_MM_DD <site>", using Site_Date in tblSite. If that folder is already
   there, the files are moved into it.
Never overwrites: if the new name already exists the folder or file is skipped.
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
    'SaNam Nor Chong Thor' = 'Sanam Nor Chong Thor'
    'Sa Nam Nor Chong Thor' = 'Sanam Nor Chong Thor'
    'Suan Bang On Duang Da La' = 'Suan Bangon Duangdala'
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
    'Tham Hua Phu' = 'Tham Huay Phu'
}

# renames of whole folder names (date included), as made on EC2
$Folders = @{
    '2025_12_30 Tham Kheo' = '2025_12_30 Tham Kheo (revisited 2025)'
    '2005_03_20 Phou That' = '2005_03_19 Phou That'
}
# folders that hold the site folders: whole-folder renames apply only in these
$SiteRoots = 'site photos', 'originals', 'derivatives', 'sites'

# Site_Date of the sites found in missing_site_name
$Days = @{
    'Ban Had Ya' = '2005_04_09'
    'Ban Khia Luang' = '2005_04_05'
    'Ban Phon Sa Waad' = '2005_03_26'
    'Ban Thin' = '2005_04_06'
    'Ban Viengsawan - near TVTL' = '2005_03_19'
    'Neup Hin Ban Kok Waan' = '2005_03_22'
    'Ou Swidden' = '2005_03_21'
    'Phra Cave' = '2005_03_23'
    'Phu Soi 1' = '2005_04_08'
    'Seaung river at Ban Nah Pho' = '2005_03_31'
    'Tham Ngiew' = '2005_04_08'
    'Tham Pha Vieng 1' = '2005_03_24'
    'Tham Pha Vieng 2' = '2005_03_24'
    'Tiger Cave' = '2005_03_29'
}

$Log = Join-Path $PSScriptRoot ("rename_site_folders_{0:yyyyMMdd_HHmmss}.tsv" -f (Get-Date))
$renamed = 0
$skipped = 0

# moves a folder or a file, unless something else is already at the target
function Move-One([string]$From, [string]$To) {
    $caseOnly = $From -eq $To
    if (-not $caseOnly -and (Test-Path -LiteralPath $To)) {
        Write-Warning "SKIPPED, already exists: $To  (left $From)"
        $script:skipped++
        return
    }
    if ($Apply) {
        try {
            $parent = [System.IO.Path]::GetDirectoryName($To)
            [void][System.IO.Directory]::CreateDirectory($parent)
            if ($caseOnly) {
                [System.IO.Directory]::Move($From, "$From.renaming")
                [System.IO.Directory]::Move("$From.renaming", $To)
            } elseif (Test-Path -LiteralPath $From -PathType Container) {
                [System.IO.Directory]::Move($From, $To)
            } else {
                [System.IO.File]::Move($From, $To)
            }
        } catch {
            Write-Warning "FAILED: $From - $($_.Exception.Message)"
            $script:skipped++
            return
        }
        Add-Content -LiteralPath $Log -Value ("{0}`t{1}" -f $From, $To)
        Write-Output "moved: $From -> $To"
    } else {
        Write-Output "would move: $From -> $To"
    }
    $script:renamed++
}

# full paths, so that moves do not depend on PowerShell's current folder
$Top = (Get-Item -LiteralPath $TopDir).FullName

# 1 and 2. renames. Longest paths first, so children are renamed before their parents
$all = Get-ChildItem -LiteralPath $Top -Directory -Recurse -ErrorAction SilentlyContinue |
    Sort-Object { $_.FullName.Length } -Descending

foreach ($dir in $all) {
    if ($SiteRoots -contains $dir.Parent.Name -and $Folders.ContainsKey($dir.Name)) {
        Move-One $dir.FullName (Join-Path $dir.Parent.FullName $Folders[$dir.Name])
        continue
    }
    if ($dir.Name -match '^(\d{4}[-_]\d{2}[-_]\d{2} +)(.*)$') {
        $prefix = $Matches[1]
        $site = $Matches[2]
    } elseif ($dir.Parent.Name -eq 'missing_site_name') {
        $prefix = ''
        $site = $dir.Name
        # these are renamed as they are moved, below
        $known = if ($Names.ContainsKey($site)) { $Names[$site] } else { $site }
        if ($Days.ContainsKey($known)) { continue }
    } else {
        continue
    }
    if (-not $Names.ContainsKey($site)) { continue }

    $newName = $prefix + $Names[$site]
    if ($dir.Name -ceq $newName) { continue }
    Move-One $dir.FullName (Join-Path $dir.Parent.FullName $newName)
}

# 2. single files moved on EC2
$files = Get-ChildItem -LiteralPath $Top -File -Recurse -Filter 'IMG_0488.JPG' -ErrorAction SilentlyContinue |
    Where-Object { $_.Directory.Name -eq '2005_04_01 Pha Kaew Cave 2' -and $_.Directory.Parent.Name -ne 'sites' }    # Box has no Action-process
foreach ($file in $files) {
    Move-One $file.FullName (Join-Path (Join-Path $file.DirectoryName 'Action-process') $file.Name)
}

# 3. out of missing_site_name
$homeless = Get-ChildItem -LiteralPath $Top -Directory -Recurse -ErrorAction SilentlyContinue |
    Where-Object { $_.Parent.Name -eq 'missing_site_name' }
foreach ($dir in $homeless) {
    $site = if ($Names.ContainsKey($dir.Name)) { $Names[$dir.Name] } else { $dir.Name }
    if (-not $Days.ContainsKey($site)) { continue }
    $target = Join-Path $dir.Parent.Parent.FullName ("{0} {1}" -f $Days[$site], $site)
    if (-not (Test-Path -LiteralPath $target)) {
        Move-One $dir.FullName $target
        continue
    }
    # the dated folder is there already: move the files into it, one by one
    Get-ChildItem -LiteralPath $dir.FullName -File -Recurse |
        Where-Object { $_.Name -ne 'Thumbs.db' -and $_.Name -ne '.DS_Store' } |
        ForEach-Object { Move-One $_.FullName ($target + $_.FullName.Substring($dir.FullName.Length)) }
    # remove what is now empty; anything left keeps its folder
    if ($Apply) {
        @(Get-ChildItem -LiteralPath $dir.FullName -Directory -Recurse |
            Sort-Object { $_.FullName.Length } -Descending) + $dir |
            Where-Object { -not (Get-ChildItem -LiteralPath $_.FullName -Force) } |
            ForEach-Object { [System.IO.Directory]::Delete($_.FullName) }
    }
}

if ($Apply) {
    Write-Output "$renamed renamed or moved, $skipped skipped."
    if ($renamed -gt 0) { Write-Output "Log: $Log" }
} else {
    Write-Output "Dry run: $renamed would be renamed or moved, $skipped skipped. Use -Apply to do it."
}
if ($skipped -gt 0) { exit 1 }
