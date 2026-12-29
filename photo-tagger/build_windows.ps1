# Build the app folder and the installer on Windows.
#   powershell -ExecutionPolicy Bypass -File build_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

# pinned: change the version and the checksum together (exiftool.org/checksums.txt)
$version = "13.71"
$sha256 = "5f3fbd6803f8e5850aa7c998e3d482b7c3cd6bd2729d642cfa3d7fd85953bd09"

function Check { if ($LASTEXITCODE -ne 0) { throw "the last command failed ($LASTEXITCODE)" } }

python -m pip install -r requirements.txt "pyinstaller>=6,<7"; Check
python build_data.py; Check
python -m unittest; Check

New-Item -ItemType Directory -Force build | Out-Null
$zip = "build\exiftool.zip"
curl.exe -fsSL -o $zip "https://downloads.sourceforge.net/project/exiftool/exiftool-${version}_64.zip"; Check
if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha256) { throw "ExifTool checksum does not match" }
Expand-Archive -Force $zip build\exiftool

python -m PyInstaller --noconfirm --clean --windowed --name MMAPPhotoTagger `
    --specpath build --add-data "$PSScriptRoot\build\data.json;." app.py; Check

$target = "dist\MMAPPhotoTagger\exiftool"
New-Item -ItemType Directory -Force $target | Out-Null
Copy-Item -Recurse -Force "build\exiftool\exiftool-${version}_64\*" $target
Rename-Item "$target\exiftool(-k).exe" "exiftool.exe"

# write Lao and Thai into a photo with the packaged app, and read it back
$run = Start-Process -Wait -PassThru "dist\MMAPPhotoTagger\MMAPPhotoTagger.exe" "--selftest"
if ($run.ExitCode -ne 0) {
    if (Test-Path selftest-error.txt) { Get-Content selftest-error.txt }
    throw "the self-test of the packaged app failed"
}

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (-not (Test-Path $iscc)) { choco install innosetup -y --no-progress; Check }
# APP_VERSION is set when GitHub builds a release
$appVersion = if ($env:APP_VERSION) { $env:APP_VERSION } else { "0.0.0" }
& $iscc "/DAppVersion=$appVersion" installer.iss; Check
