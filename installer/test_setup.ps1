# Installs SkipMark with every option next to empty Emby and Jellyfin folders, checks it, then removes it.
# For throwaway computers only (GitHub runners): it refuses to run where a media server is already set up.
param([Parameter(Mandatory)][string]$Setup)
$ErrorActionPreference = "Stop"
$emby = "$env:APPDATA\Emby-Server\programdata"
$jelly = "$env:ProgramData\Jellyfin\Server"
if ((Test-Path $emby) -or (Test-Path $jelly)) { throw "a media server is set up on this computer, not testing here" }
New-Item -ItemType Directory -Force "$emby\plugins", "$jelly\plugins" | Out-Null

function Check($what, $ok) { if ($ok) { "ok    $what" } else { throw "FAILED $what" } }
function Health { try { Invoke-RestMethod http://127.0.0.1:8765/health -TimeoutSec 5 } catch { $null } }

$app = "$env:RUNNER_TEMP\SkipMark"
$log = "$env:RUNNER_TEMP\setup.log"
# not -Wait: that would also wait for the engine, which setup leaves running
$p = Start-Process $Setup -PassThru -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/LANG=ar",
    "/TASKS=endfirst,emby,jellyfin,autostart", "/DIR=$app", "/LOG=$log"
$null = $p.Handle                          # keeps the exit code readable
if (-not $p.WaitForExit(300000)) { Get-Content $log -Tail 40; throw "setup did not finish in 5 minutes" }
if ($p.ExitCode -ne 0) { Get-Content $log -Tail 40; throw "setup exit code $($p.ExitCode)" }

$startup = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Startup\SkipMark.lnk"
Check "Emby plugin" (Test-Path "$emby\plugins\SkipMark.Emby.dll")
Check "Jellyfin plugin" (Test-Path "$jelly\plugins\SkipMark\SkipMark.Jellyfin.dll")
Check "starts with Windows" (Test-Path $startup)
$h = $null
foreach ($i in 1..60) { $h = Health; if ($h) { break }; Start-Sleep 1 }
Check "engine answers right after setup" ($h.ok)
Check "end marker as soon as the story ends" ($h.refine)
Check "status page" ((Invoke-WebRequest http://127.0.0.1:8765/ -TimeoutSec 5).Content -match "SkipMark")

# the startup shortcut must bring the engine back by itself
& "$app\python\python.exe" "$app\engine\server.py" --stop
Check "engine stopped" (-not (Health))
Start-Process $startup
$h = $null
foreach ($i in 1..60) { $h = Health; if ($h) { break }; Start-Sleep 1 }
Check "startup shortcut starts the engine" ($h.ok -and $h.refine)

Start-Process "$app\unins000.exe" -Wait -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
foreach ($i in 1..30) { if (-not (Test-Path "$app\unins000.exe")) { break }; Start-Sleep 1 }
Check "uninstall stops the engine" (-not (Health))
Check "uninstall removes the program" (-not (Test-Path "$app\engine"))
Check "uninstall removes the plugins" (-not ((Test-Path "$emby\plugins\SkipMark.Emby.dll") -or (Test-Path "$jelly\plugins\SkipMark\SkipMark.Jellyfin.dll")))
Check "uninstall removes the startup shortcut" (-not (Test-Path $startup))
