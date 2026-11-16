@echo off
rem Unzips every "HogLord Gecko - *.zip" next to this file into one folder, "HogLord Gecko".
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$zips = Get-ChildItem -LiteralPath '.' -Filter 'HogLord Gecko - *.zip' | Sort-Object Name;" ^
  "if (-not $zips) { Write-Host 'No HogLord Gecko zips next to this file.'; exit 1 };" ^
  "Add-Type -AssemblyName System.IO.Compression.FileSystem;" ^
  "foreach ($z in $zips) { Write-Host ('Unzipping ' + $z.Name + '...');" ^
  "  $a = [IO.Compression.ZipFile]::OpenRead($z.FullName);" ^
  "  try { foreach ($e in $a.Entries) { $to = Join-Path (Get-Location) $e.FullName;" ^
  "    if ($e.FullName.EndsWith('/')) { [void][IO.Directory]::CreateDirectory($to); continue };" ^
  "    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($to));" ^
  "    [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $to, $true) } } finally { $a.Dispose() } };" ^
  "Write-Host ''; Write-Host 'Done. Open the HogLord Gecko folder and run Start gecko.bat.'"
pause
