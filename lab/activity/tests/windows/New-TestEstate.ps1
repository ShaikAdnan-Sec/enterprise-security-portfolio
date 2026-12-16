[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$PlanFile,
    [Parameter(Mandatory)][string]$LogonStore,
    [string]$Root = 'C:\LabShares'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version 3.0
if ($env:GITHUB_ACTIONS -ne 'true') { throw 'This script creates local accounts and shares and runs only on a disposable GitHub runner.' }

$sessions = Get-Content -LiteralPath $PlanFile -Encoding UTF8 | ForEach-Object { $_ | ConvertFrom-Json }
$lab = Join-Path $env:ProgramData 'Orvessa'
$system = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$administrators = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
$users = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-545')
$inherit = [System.Security.AccessControl.InheritanceFlags]'ContainerInherit, ObjectInherit'
$none = [System.Security.AccessControl.PropagationFlags]::None
$null = New-Item -ItemType Directory -Force -Path $lab, $Root
$labAcl = [System.Security.AccessControl.DirectorySecurity]::new()
$labAcl.SetOwner($administrators)
$labAcl.SetAccessRuleProtection($true, $false)
foreach ($identity in $system, $administrators) {
    $labAcl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($identity, 'FullControl', $inherit, $none, 'Allow'))
}
$labAcl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($users, 'ReadAndExecute', $inherit, $none, 'Allow'))
Set-Acl -LiteralPath $lab -AclObject $labAcl
$marker = Join-Path $lab 'lab-host.txt'
Set-Content -LiteralPath $marker -Value $env:COMPUTERNAME
$markerAcl = Get-Acl -LiteralPath $marker
$markerAcl.SetOwner($administrators)
Set-Acl -LiteralPath $marker -AclObject $markerAcl

$credentials = @{}
foreach ($session in $sessions) {
    $password = [securestring]::new()
    'Aa1!'.ToCharArray() | ForEach-Object { $password.AppendChar($_) }
    1..28 | ForEach-Object { $password.AppendChar([char][System.Security.Cryptography.RandomNumberGenerator]::GetInt32(97, 123)) }
    $null = New-LocalUser -Name $session.account -Password $password -AccountNeverExpires
    Add-LocalGroupMember -SID 'S-1-5-32-545' -Member $session.account
    $credentials[$session.account] = [pscredential]::new("$env:COMPUTERNAME\$($session.account)", $password)
}
$credentials | Export-Clixml -LiteralPath $LogonStore

foreach ($share in $sessions.files.share | Sort-Object -Unique) {
    $folder = Join-Path $Root $share
    $group = "$share-RW"
    $null = New-Item -ItemType Directory -Force -Path $folder
    $null = New-LocalGroup -Name $group
    $members = $sessions | Where-Object { $_.files.share -contains $share } | ForEach-Object { $_.account }
    Add-LocalGroupMember -Name $group -Member $members
    $acl = [System.Security.AccessControl.DirectorySecurity]::new()
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($identity in $system, $administrators) {
        $acl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($identity, 'FullControl', $inherit, $none, 'Allow'))
    }
    $acl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new("$env:COMPUTERNAME\$group", 'Modify', $inherit, $none, 'Allow'))
    Set-Acl -LiteralPath $folder -AclObject $acl
    foreach ($path in $sessions.files | Where-Object { $_.share -eq $share } | ForEach-Object { $_.path } | Sort-Object -Unique) {
        $file = Join-Path $folder $path.Replace('/', '\')
        $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $file)
        Set-Content -LiteralPath $file -Value 'time,account,entry' -Encoding UTF8
    }
    $null = New-SmbShare -Name $share -Path $folder -ChangeAccess "$env:COMPUTERNAME\$group" -FullAccess 'Administrators'
}

wevtutil.exe set-log Security /maxsize:268435456
$subcategories = @(
    '{0CCE9215-69AE-11D9-BED3-505054503030}'
    '{0CCE9216-69AE-11D9-BED3-505054503030}'
    '{0CCE9224-69AE-11D9-BED3-505054503030}'
    '{0CCE9244-69AE-11D9-BED3-505054503030}'
)
foreach ($subcategory in $subcategories) {
    auditpol.exe /set "/subcategory:$subcategory" /success:enable /failure:enable
    if ($LASTEXITCODE -ne 0) { throw "Auditing could not be enabled for $subcategory." }
}
