@echo off
rem ============================================================
rem  Get Folder Pictures
rem  Put this file in the folder that holds your folders (Movies,
rem  Pictures and so on), then double-click it.
rem
rem  It gets the newest pictures from
rem  https://github.com/QuickSwitchLK/kodi-mods and copies them
rem  into the folders with the same names.
rem
rem  It only ever writes these six files, and only in folders that
rem  are already there. It never deletes or renames anything:
rem    folder.jpg  landscape.jpg  fanart.jpg  fanart-soft.jpg
rem    banner.jpg  clearlogo.png
rem ============================================================
title Get Folder Pictures
set "KM_ME=%~f0"
set "KM_HERE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "& ([scriptblock]::Create(([IO.File]::ReadAllText($env:KM_ME) -split '#PS-START')[-1]))"
echo.
pause
exit /b
#PS-START
$ErrorActionPreference = 'Stop'
$from  = 'https://raw.githubusercontent.com/QuickSwitchLK/kodi-mods/main/folder-pictures/'
$files = 'folder.jpg', 'landscape.jpg', 'fanart.jpg', 'fanart-soft.jpg', 'banner.jpg', 'clearlogo.png'
$here  = $env:KM_HERE
Write-Host ''
Write-Host '  Get Folder Pictures'
Write-Host ''
try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $web = New-Object Net.WebClient
    try { $list = $web.DownloadString($from + 'folders.txt') }
    catch { throw "Couldn't reach GitHub. Check the internet is working and try again." }
    # Plain folder names only, so nothing can be written anywhere else
    $names = @($list -split "`n" | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^[A-Za-z0-9][A-Za-z0-9 _-]*$' })
    $found = 0; $changed = 0; $problems = 0
    foreach ($name in $names) {
        $folder = Join-Path $here $name
        if (-not (Test-Path -LiteralPath $folder -PathType Container)) {
            Write-Host "  $name - no folder with that name here, skipped"
            continue
        }
        $found++
        try {
            # Get all six before writing any, so a dropped connection can't leave a folder half done
            $got = @{}
            foreach ($file in $files) { $got[$file] = $web.DownloadData($from + [Uri]::EscapeDataString($name) + '/' + $file) }
            $new = 0
            foreach ($file in $files) {
                $target = Join-Path $folder $file
                if ((Test-Path -LiteralPath $target) -and ([Convert]::ToBase64String([IO.File]::ReadAllBytes($target)) -eq [Convert]::ToBase64String($got[$file]))) { continue }
                [IO.File]::WriteAllBytes($target, $got[$file])
                $new++
            }
            $changed += $new
            if ($new) { Write-Host "  $name - $new copied" -ForegroundColor Green } else { Write-Host "  $name - already up to date" }
        } catch {
            $problems++
            Write-Host "  $name - didn't work: $($_.Exception.Message)" -ForegroundColor Red
        }
    }
    Write-Host ''
    if (-not $found) { Write-Host '  None of the folders are here. Move this file into the folder that holds them, then run it again.' -ForegroundColor Yellow }
    elseif ($problems) { Write-Host '  Finished, but not everything worked. See the red lines above.' -ForegroundColor Yellow }
    elseif ($changed) { Write-Host '  All done.' -ForegroundColor Green }
    else { Write-Host '  Nothing new. Everything was already up to date.' }
} catch {
    Write-Host "  $($_.Exception.Message)" -ForegroundColor Red
}
