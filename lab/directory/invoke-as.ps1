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
$quoted = ($Arguments | ForEach-Object { '"' + ($_ -replace '"', '\"') + '"' }) -join ' '
$command = "-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command `"& '$ScriptPath' $quoted *> '$output'; exit `$LASTEXITCODE`""
$action = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument $command
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Minutes $Minutes) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
try {
    Register-ScheduledTask -TaskName $name -Action $action -Settings $settings -RunLevel Highest -User $Credential.UserName -Password $Credential.GetNetworkCredential().Password | Out-Null
    Start-ScheduledTask -TaskName $name
    $deadline = (Get-Date).AddMinutes($Minutes)
    do {
        Start-Sleep -Seconds 3
        $state = (Get-ScheduledTask -TaskName $name).State
    } while ($state -ne 'Ready' -and (Get-Date) -lt $deadline)
    $result = (Get-ScheduledTaskInfo -TaskName $name).LastTaskResult
    if (Test-Path $output) { Get-Content -Path $output }
    if ($state -ne 'Ready') { throw "The step did not finish within $Minutes minutes" }
    if ($result -ne 0) { throw "The step ended with code $result" }
}
finally {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Remove-Item -Path $output -Force -ErrorAction SilentlyContinue
}
