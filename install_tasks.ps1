# Register boot-start, watchdog, the delivery task (one trigger per configured
# send time, e.g. every 2 hours 08:00-16:00) and a pre-warm wake, so the mail
# goes out on time even while the machine sleeps between runs.
# All paths are derived from this script's own folder, so the project can move.
$ErrorActionPreference = "Stop"
$dir = $PSScriptRoot

function Resolve-Pythonw {
    foreach ($name in @("pythonw.exe", "python.exe")) {
        $cmd = Get-Command $name -ErrorAction SilentlyContinue
        if ($cmd) {
            if ($name -eq "python.exe") {
                $candidate = Join-Path (Split-Path $cmd.Source) "pythonw.exe"
                if (Test-Path $candidate) { return $candidate }
            }
            return $cmd.Source
        }
    }
    return "pythonw.exe"
}

$py = Resolve-Pythonw
Set-Content -Path (Join-Path $dir "paths.txt") -Value $py -Encoding ASCII

schtasks /create /tn "IndustryDashboard" /tr "`"$py`" `"$dir\service.py`"" /sc onstart /ru SYSTEM /rl highest /f | Out-Host
schtasks /create /tn "IndustryDashboardWatchdog" /tr "wscript.exe `"$dir\watchdog.vbs`"" /sc minute /mo 5 /ru SYSTEM /rl highest /f | Out-Host

# Delivery is a standalone task with one trigger per slot: it wakes the machine,
# sends once, and the machine is free to sleep again. dashboard.py --if-due
# dedupes on the slot key in state.json, so this task and the in-service
# scheduler can never double-send the same slot.
$cfg = Get-Content (Join-Path $dir "config.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$times = @($cfg.schedule.email_times)
if ($times.Count -eq 0) { $times = @($cfg.schedule.email_time) }

$sendAct = New-ScheduledTaskAction -Execute "cmd.exe" `
    -Argument "/c cd /d `"$dir`" && `"$py`" dashboard.py --if-due >> logs\task.log 2>&1"
$sendTriggers = @()
foreach ($t in $times) { $sendTriggers += New-ScheduledTaskTrigger -Daily -At $t }
$sendSet = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 20)
Register-ScheduledTask -TaskName "IndustryDashboardSend" -Action $sendAct -Trigger $sendTriggers `
    -Settings $sendSet -User "SYSTEM" -RunLevel Highest -Force | Out-Null

# Pre-warm: wake 15 minutes before each send so the NIC is up when it fires.
$wakeAct = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c curl -s -m 20 http://127.0.0.1:8770/health >nul"
$wakeTriggers = @()
foreach ($t in $times) {
    $at = ([datetime]::ParseExact($t, "HH:mm", [System.Globalization.CultureInfo]::InvariantCulture)).AddMinutes(-15).ToString("HH:mm")
    $wakeTriggers += New-ScheduledTaskTrigger -Daily -At $at
}
$wakeSet = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable
Register-ScheduledTask -TaskName "IndustryDashboardWake" -Action $wakeAct -Trigger $wakeTriggers `
    -Settings $wakeSet -User "SYSTEM" -RunLevel Highest -Force | Out-Null

# AC standby disabled: the dashboard stays awake as long as the machine has power.
powercfg /change standby-timeout-ac 0

schtasks /query /tn "IndustryDashboard" /fo LIST | Out-Host
schtasks /query /tn "IndustryDashboardWatchdog" /fo LIST | Out-Host
schtasks /query /tn "IndustryDashboardSend" /fo LIST | Out-Host
schtasks /query /tn "IndustryDashboardWake" /fo LIST | Out-Host
