; Inno Setup script, run by build_windows.ps1. Installs for one user, no admin rights.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6F0B2C7E-3D0A-4B7E-9C55-9A1E4C2D7B31}
AppName=MMAP Photo Tagger
AppVersion={#AppVersion}
AppPublisher=Middle Mekong Archaeological Project
DefaultDirName={autopf}\MMAP Photo Tagger
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer-output
OutputBaseFilename=MMAPPhotoTagger-setup
Compression=lzma2
SolidCompression=yes
UninstallDisplayIcon={app}\MMAPPhotoTagger.exe

[Tasks]
Name: desktopicon; Description: "Create a desktop shortcut (photos can be dropped on it)"

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\exiftool"

[Files]
Source: "dist\MMAPPhotoTagger\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\MMAP Photo Tagger"; Filename: "{app}\MMAPPhotoTagger.exe"
Name: "{autodesktop}\MMAP Photo Tagger"; Filename: "{app}\MMAPPhotoTagger.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\MMAPPhotoTagger.exe"; Description: "Start MMAP Photo Tagger"; Flags: nowait postinstall skipifsilent
