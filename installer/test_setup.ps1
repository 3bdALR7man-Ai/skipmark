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

function Run-Setup($log, $tasks = "endfirst,emby,jellyfin,autostart", $dir = $app) {
    $p = Start-Process $Setup -PassThru -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CURRENTUSER", "/LANG=ar",
        "/TASKS=$tasks", "/DIR=$dir", "/LOG=$log"
    $null = $p.Handle
    if (-not $p.WaitForExit(300000)) { Get-Content $log -Tail 40; throw "setup did not finish in 5 minutes" }
    $p.ExitCode
}
function Writable($file) { try { [IO.File]::Open($file, "Open", "Write").Close(); $true } catch { $false } }

# update while the engine runs and a media server holds its plugin file
$dll = "$jelly\plugins\SkipMark\SkipMark.Jellyfin.dll"
$held = "$env:RUNNER_TEMP\held.txt"
$server = Start-Process pwsh -PassThru -WindowStyle Hidden -ArgumentList "-NoProfile", "-Command",
    "`$null = [Reflection.Assembly]::LoadFile('$dll'); Set-Content '$held' 1; Start-Sleep 900"
foreach ($i in 1..60) { if (Test-Path $held) { break }; Start-Sleep 1 }
Check "the plugin file is held, as by a running server" (-not (Writable $dll))
$before = (Health).pid
Check "update over a running engine" ((Run-Setup "$env:RUNNER_TEMP\again.log") -eq 0)
$h = $null
foreach ($i in 1..60) { $h = Health; if ($h) { break }; Start-Sleep 1 }
Check "the new engine answers" ($h.ok -and $h.pid -ne $before)
Check "the held plugin file was replaced" ((Test-Path $dll) -and (Writable $dll))
Stop-Process $server.Id

# a copy started from another folder keeps the port: setup must say so and change nothing
& "$app\python\python.exe" "$app\engine\server.py" --stop
$other = "$env:RUNNER_TEMP\OtherCopy"
Copy-Item $app $other -Recurse
Start-Process "$other\python\pythonw.exe" -ArgumentList "$other\engine\server.py"
foreach ($i in 1..60) { if (Health) { break }; Start-Sleep 1 }
Check "setup stops when another copy runs" ((Run-Setup "$env:RUNNER_TEMP\other.log") -ne 0)
Check "the other copy is left running" ((Health).home -like "*OtherCopy*")
& "$other\python\python.exe" "$other\engine\server.py" --stop

# a folder with somebody's own files is refused and stays as it is
$own = "$env:RUNNER_TEMP\OwnFiles"
New-Item -ItemType Directory -Force "$own\python" | Out-Null
Set-Content "$own\python\mine.txt" "keep"
Check "setup refuses a folder with other files" ((Run-Setup "$env:RUNNER_TEMP\own.log" -dir $own) -ne 0)
Set-Content "$own\unins000.exe" "the uninstaller of some other program"
Check "setup refuses the folder of another program" ((Run-Setup "$env:RUNNER_TEMP\own2.log" -dir $own) -ne 0)
Check "those files are untouched" ((Get-Content "$own\python\mine.txt") -eq "keep")

# an update with options switched off removes what they had added
Check "update without the startup option and the Emby plugin" ((Run-Setup "$env:RUNNER_TEMP\off.log" -tasks "endfirst,jellyfin") -eq 0)
Check "the old startup shortcut is gone" (-not (Test-Path $startup))
Check "the Emby plugin is gone, the Jellyfin plugin stays" (-not (Test-Path "$emby\plugins\SkipMark.Emby.dll") -and (Test-Path $dll))

# removal works while the engine runs
Check "update with both plugins again" ((Run-Setup "$env:RUNNER_TEMP\on.log" -tasks "endfirst,emby,jellyfin") -eq 0)
Check "the Emby plugin is back" (Test-Path "$emby\plugins\SkipMark.Emby.dll")
$h = $null
foreach ($i in 1..60) { $h = Health; if ($h) { break }; Start-Sleep 1 }
Check "the engine runs before the removal" ($h.ok)

Set-Content "$app\python\mine.txt" "keep"       # a file somebody put there
Set-Content "$dll.old" "keep"
Start-Process "$app\unins000.exe" -Wait -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"
foreach ($i in 1..30) { if (-not (Test-Path "$app\unins000.exe")) { break }; Start-Sleep 1 }
Check "uninstall stops the engine" (-not (Health))
Check "uninstall removes the program" (-not (Test-Path "$app\engine"))
Check "uninstall removes the plugins" (-not ((Test-Path "$emby\plugins\SkipMark.Emby.dll") -or (Test-Path "$jelly\plugins\SkipMark\SkipMark.Jellyfin.dll")))
Check "uninstall leaves no old plugin file" (-not (Test-Path "$dll.skipmark-old"))
Check "uninstall keeps files that are not its own" ((Test-Path "$app\python\mine.txt") -and (Test-Path "$dll.old"))
Check "nothing else is left" (@(Get-ChildItem $app -Recurse -File).Count -eq 1)
Check "uninstall removes the startup shortcut" (-not (Test-Path $startup))
