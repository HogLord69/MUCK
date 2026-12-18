@echo off
rem Installs M.U.C.K. with everything it needs, or updates it: it downloads the parts of the latest release
rem (https://github.com/HogLord69/MUCK/releases/latest), checks each against the release's list, unpacks them
rem into a folder called MUCK beside this file and opens it. Run from inside that folder it updates it: only the
rem parts that changed are downloaded, and your own mod, maps and settings are left as they are.
rem Nothing else on this PC is changed but for a shortcut on the desktop.
setlocal EnableDelayedExpansion
set "MUCK_HERE=%~dp0"
set "MUCK_SELF=%~f0"
rem in one piece: an update writes this file anew while it runs
(
    "%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create(((Get-Content -Raw -LiteralPath $env:MUCK_SELF) -split '(?m)^#--- PowerShell ---\r?$', 2)[1]))"
    set "MUCK_CODE=!errorlevel!"
    if not "!MUCK_CODE!"=="0" (
        echo.
        echo M.U.C.K. is not all there yet. Run this file again to carry on from where it stopped.
    )
    if not defined MUCK_QUIET pause
    exit /b !MUCK_CODE!
)
#--- PowerShell ---
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem

# where the release's parts are; a folder instead of the address is for trying this out (MUCK_FROM)
$from = if ($env:MUCK_FROM) { $env:MUCK_FROM } else { 'https://github.com/HogLord69/MUCK/releases/latest/download' }
$here = $env:MUCK_HERE.TrimEnd('\')
# run from inside an install it updates that one (gecko.exe is the program in an install from before 2026-12-17)
$root = if ((Test-Path -LiteralPath "$here\MUCK.exe") -or (Test-Path -LiteralPath "$here\gecko.exe")) { $here } else { Join-Path $here 'MUCK' }
$state = Join-Path $root 'installed'            # which parts are here, and the files of each
$temp = Join-Path $root '_download'

# the user's own: never written over, and never taken away
function Test-Own([string]$rel) {
    $r = $rel.Replace('\', '/').ToLower()
    return ($r -eq 'workflow/config.json') -or $r.StartsWith('workflow/mod/') -or $r.StartsWith('workflow/scripts_src/foc/') `
        -or $r.StartsWith('workflow/base/mods/foc/') -or $r.StartsWith('workflow/build/')
}

function Get-Part([string]$name, [string]$to, [string]$base) {
    if ($base -notmatch '^https?://') { Copy-Item -LiteralPath (Join-Path $base $name) -Destination $to -Force; return }
    $curl = Join-Path $env:SystemRoot 'System32\curl.exe'
    if (Test-Path -LiteralPath $curl) {
        & $curl --location --fail --retry 8 --retry-delay 5 --continue-at - --progress-bar --output $to "$base/$name"
        if ($LASTEXITCODE -ne 0) { throw "$name could not be downloaded (curl says $LASTEXITCODE). Is the internet on?" }
    } else {
        Invoke-WebRequest -UseBasicParsing -Uri "$base/$name" -OutFile $to
    }
}

function Get-Size([double]$bytes) { if ($bytes -ge 1GB) { '{0:N1} GB' -f ($bytes / 1GB) } else { '{0:N0} MB' -f ($bytes / 1MB) } }

try {
    Write-Host 'M.U.C.K., the Modernized Universal Creation Kit' -ForegroundColor Green
    Write-Host "Folder: $root"
    $exe = Join-Path $root 'MUCK.exe'
    $old = Join-Path $root 'gecko.exe'              # the program's name before 2026-12-17; an update takes it away
    while (Get-Process MUCK, gecko -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $exe -or $_.Path -eq $old }) {
        if ($env:MUCK_QUIET) { throw 'M.U.C.K. is open. Close it first.' }
        Read-Host 'M.U.C.K. is open. Close it, then press Enter'
    }
    New-Item -ItemType Directory -Force -Path $root, $state, $temp | Out-Null

    $listFile = Join-Path $temp 'MUCK-parts.json'
    Remove-Item -LiteralPath $listFile -ErrorAction SilentlyContinue
    Get-Part 'MUCK-parts.json' $listFile $from
    $list = Get-Content -Raw -LiteralPath $listFile -Encoding UTF8 | ConvertFrom-Json
    $base = if ($env:MUCK_FROM) { $from } else { $list.address }     # this release's own files, should a newer come out meanwhile
    Write-Host "Version: $($list.version)"

    $needed = @($list.parts | Where-Object {
            $mark = Join-Path $state ($_.name + '.sha256')
            -not ((Test-Path -LiteralPath $mark) -and ((Get-Content -Raw -LiteralPath $mark).Trim() -eq $_.sha256)) })
    if (-not $needed) {
        Write-Host 'Everything is here and up to date.'
    } else {
        $bytes = ($needed | Measure-Object size -Sum).Sum
        $room = (($needed | Measure-Object unpacked -Sum).Sum) + (($needed | Measure-Object size -Maximum).Maximum) + 500MB
        $free = (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($root))).AvailableFreeSpace
        Write-Host ("{0} part(s) to download, {1} in all. It can be stopped and run again: it carries on." -f $needed.Count, (Get-Size $bytes))
        if ($free -lt $room) { throw ("There is not enough room on {0}: {1} is needed and {2} is free." -f [IO.Path]::GetPathRoot($root), (Get-Size $room), (Get-Size $free)) }
    }

    $n = 0
    foreach ($part in $needed) {
        $n++
        $zip = Join-Path $temp $part.name
        Write-Host ''
        Write-Host ("[{0} of {1}] {2} ({3})" -f $n, $needed.Count, $part.what, (Get-Size $part.size)) -ForegroundColor Cyan
        foreach ($try in 1, 2) {
            if (-not ((Test-Path -LiteralPath $zip) -and (Get-Item -LiteralPath $zip).Length -eq $part.size)) { Get-Part $part.name $zip $base }
            if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -eq $part.sha256) { break }
            Remove-Item -LiteralPath $zip
            if ($try -eq 2) { throw "$($part.name) came broken twice. Run this again later." }
            Write-Host 'It came broken: downloading it again.'
        }
        Write-Host 'Unpacking...'
        $filesNow = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
        $archive = [IO.Compression.ZipFile]::OpenRead($zip)
        try {
            foreach ($entry in $archive.Entries) {
                if ($entry.FullName.EndsWith('/')) { continue }
                $rel = $entry.FullName.Substring($entry.FullName.IndexOf('/') + 1).Replace('/', '\')
                $to = [IO.Path]::GetFullPath((Join-Path $root $rel))
                if (-not $to.StartsWith($root + '\', [StringComparison]::OrdinalIgnoreCase)) { throw "$($part.name) has a file outside its folder." }
                [void]$filesNow.Add($rel)
                if ((Test-Own $rel) -and (Test-Path -LiteralPath $to)) { continue }
                [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($to))
                [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $to, $true)
            }
        } finally { $archive.Dispose() }
        # what the part had before and has no more
        $filesList = Join-Path $state ($part.name + '.txt')
        if (Test-Path -LiteralPath $filesList) {
            foreach ($rel in [IO.File]::ReadAllLines($filesList)) {
                if ($rel -and -not $filesNow.Contains($rel) -and -not (Test-Own $rel)) { Remove-Item -LiteralPath (Join-Path $root $rel) -Force -ErrorAction SilentlyContinue }
            }
        }
        [IO.File]::WriteAllLines($filesList, [string[]]@($filesNow))
        [IO.File]::WriteAllText((Join-Path $state ($part.name + '.sha256')), $part.sha256)
        Remove-Item -LiteralPath $zip
    }
    Remove-Item -LiteralPath $temp -Recurse -Force -ErrorAction SilentlyContinue

    Write-Host ''
    Write-Host 'M.U.C.K. is ready.' -ForegroundColor Green
    $desktop = if ($env:MUCK_DESKTOP) { $env:MUCK_DESKTOP } else { [Environment]::GetFolderPath('Desktop') }
    $link = Join-Path $desktop 'M.U.C.K.lnk'
    if (Test-Path -LiteralPath $link) {
        # the shortcut an install from before 2026-12-17 made opens gecko.exe, which is gone
        $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
        if ($shortcut.TargetPath -eq $old) {
            $shortcut.TargetPath = $exe
            $shortcut.Save()
            Write-Host 'The shortcut on the desktop opens MUCK.exe now.'
        }
    }
    if (-not $env:MUCK_QUIET) {
        if (-not (Test-Path -LiteralPath $link)) {
            $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
            $shortcut.TargetPath = $exe
            $shortcut.WorkingDirectory = $root
            $shortcut.Description = 'M.U.C.K., the Modernized Universal Creation Kit'
            $shortcut.Save()
        }
        Start-Process -FilePath $exe -WorkingDirectory $root
    }
    exit 0
} catch {
    Write-Host ''
    Write-Host $_.Exception.Message -ForegroundColor Red
    exit 1
}
