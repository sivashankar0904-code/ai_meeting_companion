<#
.SYNOPSIS
Runs the meeting-documenter Claude Code agent without a chat (headless), or schedules that run in Windows Task
Scheduler for the current user (no admin rights needed).

.DESCRIPTION
The agent (.claude/agents/meeting-documenter.md) writes structured notes for recorded sessions into
meeting_notes/ and keeps meeting_notes/INDEX.md. It uses your Claude Code sign-in, not the app's API key.
Each run's output is logged to meeting_notes/.logs/.

.EXAMPLE
.\scripts\meeting_notes.ps1                         # document every pending (ended, not yet documented) session now
.\scripts\meeting_notes.ps1 -Target latest          # only the newest session
.\scripts\meeting_notes.ps1 -Target a02fcbc3        # one session (id or prefix), even if already documented
.\scripts\meeting_notes.ps1 -Schedule               # every day at 21:00 (a missed run starts when the laptop is back on)
.\scripts\meeting_notes.ps1 -Schedule -At 18:30
.\scripts\meeting_notes.ps1 -Schedule -EveryHours 2
.\scripts\meeting_notes.ps1 -Unschedule
#>
param(
    [string]$Target = "pending",
    [switch]$Schedule,
    [string]$At = "21:00",
    [int]$EveryHours = 0,
    [switch]$Unschedule,
    [string]$TaskName = "AI Meeting Companion - meeting notes"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

function Find-Claude {
    $cmd = Get-Command claude -ErrorAction SilentlyContinue
    if ($null -ne $cmd) { return $cmd.Source }
    # The VS Code extension bundles the CLI; its folder name carries the version, so take the newest.
    $dirs = Get-ChildItem "$env:USERPROFILE\.vscode\extensions" -Directory -Filter "anthropic.claude-code-*" -ErrorAction SilentlyContinue
    $best = $null
    $bestVersion = [version]"0.0"
    foreach ($d in $dirs) {
        $exe = Join-Path $d.FullName "resources\native-binary\claude.exe"
        if (-not (Test-Path $exe)) { continue }
        if ($d.Name -match "claude-code-(\d+\.\d+\.\d+)") {
            $v = [version]$Matches[1]
            if ($v -gt $bestVersion) { $bestVersion = $v; $best = $exe }
        }
    }
    if ($null -ne $best) { return $best }
    throw "Claude Code CLI not found: install it (claude on PATH) or the Claude Code VS Code extension."
}

if ($Unschedule) {
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Output "Removed scheduled task '$TaskName'."
    } else {
        Write-Output "No scheduled task '$TaskName'."
    }
    return
}

if ($Schedule) {
    $script = Join-Path $PSScriptRoot "meeting_notes.ps1"
    $arguments = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$script`" -Target pending"
    $action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument $arguments -WorkingDirectory $Root
    if ($EveryHours -gt 0) {
        $trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddHours((Get-Date).Hour + 1) -RepetitionInterval (New-TimeSpan -Hours $EveryHours)
        $when = "every $EveryHours h"
    } else {
        $trigger = New-ScheduledTaskTrigger -Daily -At $At
        $when = "daily at $At"
    }
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 1) -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Force `
        -Description "Runs the meeting-documenter Claude Code agent on pending AI Meeting Companion sessions ($Root)." | Out-Null
    Write-Output "Scheduled '$TaskName' $when. Notes: $Root\meeting_notes. Remove with: .\scripts\meeting_notes.ps1 -Unschedule"
    return
}

$claude = Find-Claude
$logDir = Join-Path $Root "meeting_notes\.logs"
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir ("{0:yyyy-MM-dd_HHmmss}.log" -f (Get-Date))
$offset = Get-Date -Format "zzz"
$prompt = "Document these meeting sessions: $Target. Local time offset: $offset. You are running unattended: do not ask questions."
# Only what the agent needs: reading the sessions through the app's CLI, the clock, and writing under meeting_notes/.
$allowed = @(
    "Read", "Write", "Edit", "Glob", "Grep",
    "Bash(uv run ai_meeting_companion sessions)",
    "Bash(uv run ai_meeting_companion export:*)",
    "Bash(date:*)"
)

Push-Location $Root
# Windows PowerShell turns a native program's stderr into errors; with "Stop" the first one would end the run.
$ErrorActionPreference = "Continue"
try {
    "[$(Get-Date -Format s)] $claude -p `"$prompt`" --agent meeting-documenter" | Out-File $log -Encoding utf8
    $output = & $claude -p $prompt --agent meeting-documenter --permission-mode acceptEdits --allowedTools $allowed 2>&1
    $code = $LASTEXITCODE
    $output | ForEach-Object { "$_" } | Out-File $log -Append -Encoding utf8
    $output | ForEach-Object { "$_" }
} finally {
    Pop-Location
}
Write-Output "Log: $log"
exit $code
