param([Parameter(Mandatory)] [string] $Folder)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.DirectoryServices, System.DirectoryServices.Protocols
$failures = [System.Collections.Generic.List[string]]::new()
"Windows PowerShell $($PSVersionTable.PSVersion)"

foreach ($file in Get-ChildItem -Path $Folder -Filter *.ps1 | Sort-Object Name) {
    $tokens = $null
    $errors = $null
    $ast = [System.Management.Automation.Language.Parser]::ParseFile($file.FullName, [ref] $tokens, [ref] $errors)
    foreach ($problem in $errors) { $failures.Add("$($file.Name) line $($problem.Extent.StartLineNumber): $($problem.Message)") }
    $calls = $ast.FindAll({ param($node) $node -is [System.Management.Automation.Language.InvokeMemberExpressionAst] -and $node.Static }, $true)
    foreach ($call in $calls) {
        $type = $call.Expression.TypeName.GetReflectionType()
        $method = $call.Member.Value
        if ($null -eq $type) { $failures.Add("$($file.Name) line $($call.Extent.StartLineNumber): type [$($call.Expression.TypeName.FullName)] does not exist in .NET Framework"); continue }
        $found = if ($method -eq 'new') { $type.IsValueType -or $type.GetConstructors().Count -gt 0 } else { @($type.GetMethods() | Where-Object { $_.IsStatic -and $_.Name -eq $method }).Count -gt 0 }
        if (-not $found) { $failures.Add("$($file.Name) line $($call.Extent.StartLineNumber): [$($type.FullName)]::$method does not exist in .NET Framework") }
    }
    "{0}: parsed, {1} static calls checked" -f $file.Name, $calls.Count
}

$script = Get-Content -Raw -Path (Join-Path $Folder 'apply-manifest.ps1')
$start = $script.IndexOf('function ConvertTo-SecurePassword')
$end = $script.IndexOf('function Test-ADObjectPresent')
if ($start -lt 0 -or $end -lt $start) { $failures.Add('apply-manifest.ps1 no longer defines its password functions before Test-ADObjectPresent') }
else { . ([scriptblock]::Create($script.Substring($start, $end - $start))) }
try {
    foreach ($attempt in 1..2000) {
        $plain = [System.Net.NetworkCredential]::new('', (Get-RandomPassword)).Password
        $categories = @('[A-Z]', '[a-z]', '[0-9]', '[^A-Za-z0-9]' | Where-Object { $plain -cmatch $_ }).Count
        if ($plain.Length -lt 14 -or $categories -lt 3 -or $plain -match '[A-Za-z]{3}') { $failures.Add('Get-RandomPassword made a password AD can refuse'); break }
    }
    foreach ($application in 'Data Warehouse', 'Payment Switch', 'Merchant CRM') {
        $plain = [System.Net.NetworkCredential]::new('', (Get-WeakPassword $application)).Password
        $categories = @('[A-Z]', '[a-z]', '[0-9]', '[^A-Za-z0-9]' | Where-Object { $plain -cmatch $_ }).Count
        if ($plain.Length -lt 7 -or $categories -lt 3) { $failures.Add("Get-WeakPassword '$application' does not meet AD's complexity rule") }
    }
    "Passwords made in Windows PowerShell 5.1 were checked against AD's complexity rule"
}
catch { $failures.Add("The password functions fail in Windows PowerShell 5.1: $($_.Exception.Message)") }

try {
    . (Join-Path $Folder 'sendera-gpp.ps1')
    foreach ($plain in 'Aa1!' + [guid]::NewGuid().ToString('N'), 'Sendera#2023', 'x') {
        $cpassword = ConvertTo-GppPassword $plain
        if ($cpassword.EndsWith('=') -or $cpassword -notmatch '^[A-Za-z0-9+/]+$') { $failures.Add("ConvertTo-GppPassword made a cpassword Group Policy cannot read: $cpassword") }
        if ((ConvertFrom-GppPassword $cpassword) -cne $plain) { $failures.Add('A Group Policy Preferences password does not decrypt to what was encrypted') }
    }
    "Group Policy Preferences passwords made in Windows PowerShell 5.1 decrypt to what was encrypted"
}
catch { $failures.Add("The Group Policy Preferences functions fail in Windows PowerShell 5.1: $($_.Exception.Message)") }

if ($failures.Count) {
    $failures | ForEach-Object { "FAIL  $_" }
    exit 1
}
'All server scripts run in Windows PowerShell 5.1'
