[CmdletBinding()]
param(
    [Parameter(Mandatory, Position = 0)] [string] $Cipher,
    [Parameter(Mandatory, Position = 1)] [ValidateSet('yes', 'no')] [string] $DesktopAdmins
)

$ErrorActionPreference = 'Stop'
if (-not (Get-Module -ListAvailable -Name GroupPolicy)) { Install-WindowsFeature -Name GPMC | Out-Null }
Import-Module GroupPolicy
Import-Module ActiveDirectory

$domain = Get-ADDomain
$server = $domain.PDCEmulator
$root = "OU=Sendera,$($domain.DistinguishedName)"
$servers = "OU=Servers,$root"
$desktops = "OU=Computers,$root"
$registryExtension = '[{35378EAC-683F-11D2-A89A-00C04FBBCFA2}{D02B1F72-3407-48AE-BA88-E8213C6761F1}]'
$groupsExtension = '[{00000000-0000-0000-0000-000000000000}{79F92669-4224-476C-9C5C-6EFB4D87DF4A}][{17D89FEC-5C44-4972-B12D-241CAEF74509}{79F92669-4224-476C-9C5C-6EFB4D87DF4A}]'

function Get-SenderaGpo([string] $Name, [string] $Comment) {
    $gpo = Get-GPO -All -Server $server | Where-Object DisplayName -eq $Name
    if (-not $gpo) { $gpo = New-GPO -Name $Name -Comment $Comment -Server $server }
    $gpo
}

function Add-SenderaLink($Gpo, [string] $Target) {
    $links = (Get-GPInheritance -Target $Target -Server $server).GpoLinks
    if (-not ($links | Where-Object GpoId -eq $Gpo.Id)) { New-GPLink -Guid $Gpo.Id -Target $Target -LinkEnabled Yes -Server $server | Out-Null }
}

function Write-SenderaPreference($Gpo, [string] $Xml) {
    $folder = "\\$server\SYSVOL\$($domain.DNSRoot)\Policies\{$($Gpo.Id)}\Machine\Preferences\Groups"
    New-Item -ItemType Directory -Force -Path $folder | Out-Null
    [System.IO.File]::WriteAllText((Join-Path $folder 'Groups.xml'), $Xml, [System.Text.UTF8Encoding]::new($false))
    $container = "CN={$($Gpo.Id)},CN=Policies,CN=System,$($domain.DistinguishedName)"
    $present = [string](Get-ADObject -Identity $container -Properties gPCMachineExtensionNames -Server $server).gPCMachineExtensionNames
    $names = @([regex]::Matches($present + $groupsExtension + $registryExtension, '\[[^\]]+\]') | ForEach-Object { $_.Value.ToUpperInvariant() }) | Sort-Object -Unique
    Set-ADObject -Identity $container -Replace @{ gPCMachineExtensionNames = ($names -join '') } -Server $server
}

$updates = Get-SenderaGpo 'Sendera Update Settings' 'Automatic updates off: they restarted the loan server during business hours'
Set-GPRegistryValue -Guid $updates.Id -Key 'HKLM\Software\Policies\Microsoft\Windows\WindowsUpdate\AU' -ValueName NoAutoUpdate -Type DWord -Value 1 -Server $server | Out-Null
Add-SenderaLink $updates $domain.DistinguishedName

$machines = Get-SenderaGpo 'Sendera Machine Settings' 'Local administrator and file sharing settings for every member machine'
$user = '<?xml version="1.0" encoding="utf-8"?><Groups clsid="{3125E937-EB16-4b4c-9934-544FC6D24D26}"><User clsid="{DF5F1855-51E5-4d24-8B1A-D9BDE98BA1D1}" name="Administrator (built-in)" image="2" changed="2023-05-17 10:42:18" uid="{7A3C1E52-9B4D-4F0E-A1C6-3D2E8F5B9A14}"><Properties action="U" newName="" fullName="" description="" cpassword="' + $Cipher + '" changeLogon="0" noChange="0" neverExpires="1" acctDisabled="0" subAuthority="RID_ADMIN" userName="Administrator (built-in)"/></User></Groups>'
Write-SenderaPreference $machines $user
Set-GPRegistryValue -Guid $machines.Id -Key 'HKLM\System\CurrentControlSet\Services\LanmanServer\Parameters' -ValueName RequireSecuritySignature -Type DWord -Value 0 -Server $server | Out-Null
Add-SenderaLink $machines $servers
Add-SenderaLink $machines $desktops

$desktop = Get-SenderaGpo 'Sendera Desktop Settings' 'Settings for the branch and head office desktops'
if ($DesktopAdmins -eq 'yes') {
    $users = (Get-ADGroup -Identity 'Domain Users' -Server $server).SID.Value
    $group = '<?xml version="1.0" encoding="utf-8"?><Groups clsid="{3125E937-EB16-4b4c-9934-544FC6D24D26}"><Group clsid="{6D4A79E4-529C-4481-ABD0-F5BD7EA93BA7}" name="Administrators (built-in)" image="2" changed="2022-02-08 15:06:51" uid="{C41E7B0D-2F6A-4E83-9D5B-6A0F1C8E2B37}"><Properties action="U" newName="" description="" deleteAllUsers="0" deleteAllGroups="0" removeAccounts="0" groupSid="S-1-5-32-544" groupName="Administrators (built-in)"><Members><Member name="SENDERA\Domain Users" action="ADD" sid="' + $users + '"/></Members></Properties></Group></Groups>'
    Write-SenderaPreference $desktop $group
}
else {
    Remove-Item -Path "\\$server\SYSVOL\$($domain.DNSRoot)\Policies\{$($desktop.Id)}\Machine\Preferences\Groups\Groups.xml" -Force -ErrorAction SilentlyContinue
}
Set-GPRegistryValue -Guid $desktop.Id -Key 'HKLM\System\CurrentControlSet\Control\Lsa' -ValueName RunAsPPL -Type DWord -Value ([int]($DesktopAdmins -ne 'yes')) -Server $server | Out-Null
Add-SenderaLink $desktop $desktops

[pscustomobject]@{
    gpos = @(Get-GPO -All -Server $server | Where-Object DisplayName -like 'Sendera *' | ForEach-Object { $_.DisplayName } | Sort-Object)
    versions = @(@($updates, $machines, $desktop) | ForEach-Object { (Get-GPO -Guid $_.Id -Server $server).Computer.DSVersion })
} | ConvertTo-Json -Compress
