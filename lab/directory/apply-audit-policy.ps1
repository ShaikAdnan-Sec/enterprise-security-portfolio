[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)] [string] $PolicyFile
)

$ErrorActionPreference = 'Stop'
if (-not (Get-Module -ListAvailable -Name GroupPolicy)) { Install-WindowsFeature -Name GPMC | Out-Null }
Import-Module GroupPolicy
Import-Module ActiveDirectory

$domain = Get-ADDomain
$name = 'Orvessa Domain Controllers Audit'
$target = $domain.DomainControllersContainer
$auditExtension = '[{F3CCC681-B74C-4060-9F26-CD84525DCA2A}{0F3F3735-573D-9804-99E4-AB2A69BA5FD4}]'

$gpo = Get-GPO -All -Server $domain.PDCEmulator | Where-Object DisplayName -eq $name
if (-not $gpo) { $gpo = New-GPO -Name $name -Comment 'Advanced audit policy of the domain controllers' -Server $domain.PDCEmulator }

$folder = "\\$($domain.PDCEmulator)\SYSVOL\$($domain.DNSRoot)\Policies\{$($gpo.Id)}\Machine\Microsoft\Windows NT\Audit"
New-Item -ItemType Directory -Force -Path $folder | Out-Null
Copy-Item -Path $PolicyFile -Destination (Join-Path $folder 'audit.csv') -Force

$container = "CN={$($gpo.Id)},CN=Policies,CN=System,$($domain.DistinguishedName)"
$present = [string](Get-ADObject -Identity $container -Properties gPCMachineExtensionNames -Server $domain.PDCEmulator).gPCMachineExtensionNames
if ($present -notlike '*F3CCC681-B74C-4060-9F26-CD84525DCA2A*') {
    $names = @([regex]::Matches($present, '\[[^\]]+\]') | ForEach-Object Value) + $auditExtension | Sort-Object -Unique
    Set-ADObject -Identity $container -Replace @{ gPCMachineExtensionNames = ($names -join '') } -Server $domain.PDCEmulator
}

$registry = @(
    @{ Key = 'HKLM\System\CurrentControlSet\Control\Lsa'; ValueName = 'SCENoApplyLegacyAuditPolicy' },
    @{ Key = 'HKLM\Software\Microsoft\Windows\CurrentVersion\Policies\System\Audit'; ValueName = 'ProcessCreationIncludeCmdLine_Enabled' },
    @{ Key = 'HKLM\Software\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging'; ValueName = 'EnableScriptBlockLogging' }
)
foreach ($setting in $registry) {
    Set-GPRegistryValue -Guid $gpo.Id -Key $setting.Key -ValueName $setting.ValueName -Type DWord -Value 1 -Server $domain.PDCEmulator | Out-Null
}

$present = [string](Get-ADObject -Identity $container -Properties gPCMachineExtensionNames -Server $domain.PDCEmulator).gPCMachineExtensionNames
if ($present -notlike '*F3CCC681-B74C-4060-9F26-CD84525DCA2A*') { throw 'The audit policy extension is missing from the GPO' }

$links = (Get-GPInheritance -Target $target -Server $domain.PDCEmulator).GpoLinks
if (-not ($links | Where-Object GpoId -eq $gpo.Id)) {
    New-GPLink -Guid $gpo.Id -Target $target -LinkEnabled Yes -Order 1 -Server $domain.PDCEmulator | Out-Null
}

[pscustomobject]@{ gpo = $name; linked_to = $target; version = (Get-GPO -Guid $gpo.Id -Server $domain.PDCEmulator).Computer.DSVersion } | ConvertTo-Json -Compress
