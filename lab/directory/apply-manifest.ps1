[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $ManifestPath,
    [Parameter(Mandatory)] [pscredential] $Credential
)

$ErrorActionPreference = 'Stop'
Import-Module ActiveDirectory
$PSDefaultParameterValues['*-AD*:Credential'] = $Credential
New-PSDrive -Name OrvessaAD -PSProvider ActiveDirectory -Root '//RootDSE/' -Credential $Credential | Out-Null
$manifest = Get-Content -Raw -Path $ManifestPath | ConvertFrom-Json
$domain = Get-ADDomain

function ConvertTo-SecurePassword([char[]] $Characters) {
    $secure = [System.Security.SecureString]::new()
    foreach ($character in $Characters) { $secure.AppendChar($character) }
    $secure.MakeReadOnly()
    $secure
}

$random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
$alphabet = '0123456789!#$%&*+-=?@^_~'.ToCharArray()

function Get-RandomPassword {
    $characters = [System.Collections.Generic.List[char]]::new()
    $characters.AddRange([char[]] 'Aa')
    $byte = [byte[]]::new(1)
    while ($characters.Count -lt 34) {
        $random.GetBytes($byte)
        if ($byte[0] -lt 240) { $characters.Add($alphabet[$byte[0] % 24]) }
    }
    ConvertTo-SecurePassword $characters.ToArray()
}

function Get-WeakPassword([string] $Application) {
    $word = ($Application -replace '[^A-Za-z]', '')
    ConvertTo-SecurePassword (($word.Substring(0, [Math]::Min(12, $word.Length)) + '2024!').ToCharArray())
}

function Test-ADObjectPresent([string] $Filter, [string] $SearchBase) {
    $null -ne (Get-ADObject -LDAPFilter $Filter -SearchBase $SearchBase -SearchScope Subtree -ResultSetSize 1)
}

foreach ($ou in $manifest.organizational_units) {
    $name, $parent = $ou -split ',', 2
    if (-not (Test-ADObjectPresent "(distinguishedName=$ou)" $domain.DistinguishedName)) {
        New-ADOrganizationalUnit -Name ($name -replace '^OU=') -Path $parent -ProtectedFromAccidentalDeletion $true
    }
}

$existing = @{}
Get-ADGroup -Filter * | ForEach-Object { $existing[$_.SamAccountName] = $true }
foreach ($group in $manifest.groups) {
    if (-not $existing.ContainsKey($group.name)) {
        New-ADGroup -Name $group.name -SamAccountName $group.name -GroupScope Global -GroupCategory $group.category -Description $group.description -Path $manifest.groups_ou
    }
}

$accounts = @{}
Get-ADUser -Filter * | ForEach-Object { $accounts[$_.SamAccountName] = $true }
foreach ($user in $manifest.users) {
    if ($accounts.ContainsKey($user.sam)) { continue }
    $properties = @{
        Name = $user.cn; SamAccountName = $user.sam; UserPrincipalName = $user.upn; GivenName = $user.given; Surname = $user.surname
        DisplayName = $user.name; Title = $user.title; Department = $user.department; EmployeeID = $user.employee_id; EmailAddress = $user.mail
        Path = $user.ou; AccountPassword = (Get-RandomPassword); Enabled = [bool] $user.enabled
    }
    if ($user.expires) { $properties.AccountExpirationDate = [datetime] $user.expires }
    New-ADUser @properties
}
foreach ($admin in $manifest.admins) {
    if ($accounts.ContainsKey($admin.sam)) { continue }
    New-ADUser -Name $admin.sam -SamAccountName $admin.sam -UserPrincipalName $admin.upn -EmployeeID $admin.employee_id -Path $admin.ou `
        -AccountPassword (Get-RandomPassword) -Enabled ([bool] $admin.enabled)
}
foreach ($service in $manifest.services) {
    if ($accounts.ContainsKey($service.sam)) { continue }
    $password = if ($service.password -eq 'weak') { Get-WeakPassword $service.application } else { Get-RandomPassword }
    New-ADUser -Name $service.sam -SamAccountName $service.sam -UserPrincipalName "$($service.sam)@$($manifest.domain)" -Description "Service account for $($service.application)" `
        -Path $manifest.service_ou -AccountPassword $password -Enabled $true -PasswordNeverExpires ([bool] $service.never_expires)
    if ($service.spn) { Set-ADUser -Identity $service.sam -ServicePrincipalNames @{ Add = $service.spn } }
}

$manifest.memberships | Group-Object -Property group | ForEach-Object {
    Add-ADGroupMember -Identity $_.Name -Members ($_.Group | ForEach-Object { $_.member })
}
foreach ($nest in $manifest.nested) { Add-ADGroupMember -Identity $nest.group -Members $nest.member }
if ($manifest.protected_users) { Add-ADGroupMember -Identity 'Protected Users' -Members $manifest.protected_users }

foreach ($entry in $manifest.acl) {
    $target = if ($entry.target -like 'OU=*') { $entry.target } elseif ($entry.target -eq 'AdminSDHolder') { "CN=AdminSDHolder,CN=System,$($domain.DistinguishedName)" } else { (Get-ADGroup -Identity $entry.target).DistinguishedName }
    $rights = [System.DirectoryServices.ActiveDirectoryRights] $entry.right
    $principal = (Get-ADGroup -Identity $entry.principal).SID
    $acl = Get-Acl -Path "OrvessaAD:$target"
    $acl.AddAccessRule([System.DirectoryServices.ActiveDirectoryAccessRule]::new($principal, $rights, [System.Security.AccessControl.AccessControlType]::Allow))
    Set-Acl -Path "OrvessaAD:$target" -AclObject $acl
}

$rootDse = [System.DirectoryServices.DirectoryEntry]::new("LDAP://$($domain.PDCEmulator)/RootDSE", $Credential.UserName, $Credential.GetNetworkCredential().Password)
$rootDse.Put('runProtectAdminGroupsTask', 1)
$rootDse.SetInfo()

foreach ($sam in $manifest.no_preauth) { Set-ADAccountControl -Identity $sam -DoesNotRequirePreAuth $true }

if ($manifest.recycle_bin -and -not (Get-ADOptionalFeature -Filter "Name -eq 'Recycle Bin Feature'").EnabledScopes) {
    Enable-ADOptionalFeature -Identity 'Recycle Bin Feature' -Scope ForestOrConfigurationSet -Target $domain.Forest -Confirm:$false
}

[pscustomobject]@{
    users = (Get-ADUser -Filter * -SearchBase "OU=Orvessa,$($domain.DistinguishedName)").Count
    groups = (Get-ADGroup -Filter * -SearchBase "OU=Orvessa,$($domain.DistinguishedName)").Count
} | ConvertTo-Json -Compress
