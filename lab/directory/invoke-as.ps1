[CmdletBinding()]
param(
    [Parameter(Mandatory)] [pscredential] $Credential,
    [Parameter(Mandatory)] [string] $ScriptPath,
    [string[]] $Arguments = @(),
    [int] $Minutes = 20
)

$ErrorActionPreference = 'Stop'
$name = 'Orvessa build step ' + [guid]::NewGuid().ToString('N')
$folder = Join-Path $env:ProgramData 'Orvessa\steps'
New-Item -ItemType Directory -Force -Path $folder | Out-Null
$output = Join-Path $folder "$name.out"
$quote = { param($text) "'" + ($text -replace "'", "''") + "'" }
$call = (@(& $quote $ScriptPath) + @($Arguments | ForEach-Object { & $quote $_ })) -join ' '
$step = "try { & $call *> $(& $quote $output); exit `$LASTEXITCODE } catch { `$_ | Out-String | Add-Content -Path $(& $quote $output); exit 1 }"
$encoded = [Convert]::ToBase64String([System.Text.Encoding]::Unicode.GetBytes($step))
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -ExecutionPolicy Bypass -EncodedCommand $encoded"
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes $Minutes) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
try {
    Register-ScheduledTask -TaskName $name -Action $action -Settings $settings -RunLevel Highest -User $Credential.UserName -Password $Credential.GetNetworkCredential().Password | Out-Null
    $before = (Get-ScheduledTaskInfo -TaskName $name).LastRunTime
    Start-ScheduledTask -TaskName $name
    $deadline = (Get-Date).AddMinutes($Minutes)
    $started = $false
    do {
        Start-Sleep -Seconds 3
        $state = (Get-ScheduledTask -TaskName $name).State
        $started = $started -or $state -eq 'Running' -or (Get-ScheduledTaskInfo -TaskName $name).LastRunTime -ne $before
    } while ((-not $started -or $state -ne 'Ready') -and (Get-Date) -lt $deadline)
    $result = (Get-ScheduledTaskInfo -TaskName $name).LastTaskResult
    if (Test-Path $output) { Get-Content -Path $output }
    if (-not $started -or $state -ne 'Ready') { throw "The step did not finish within $Minutes minutes" }
    if ($result -ne 0) { throw "The step ended with code $result" }
}
finally {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Remove-Item -Path $output -Force -ErrorAction SilentlyContinue
}
