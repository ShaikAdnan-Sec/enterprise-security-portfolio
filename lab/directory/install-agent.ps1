[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $Archive,
    [Parameter(Mandatory)] [string] $Sha512,
    [Parameter(Mandatory)] [string] $ConfigFile
)

$ErrorActionPreference = 'Stop'
if ((Get-FileHash -Path $Archive -Algorithm SHA512).Hash -ne $Sha512.ToUpperInvariant()) { throw "$Archive does not match the published SHA-512" }

$installed = Join-Path $env:ProgramFiles 'Elastic\Agent'
if (Get-Service -Name 'Elastic Agent' -ErrorAction SilentlyContinue) {
    Copy-Item -Path $ConfigFile -Destination (Join-Path $installed 'elastic-agent.yml') -Force
    Restart-Service -Name 'Elastic Agent'
}
else {
    $folder = Join-Path $env:ProgramData 'Orvessa\agent\unpacked'
    if (Test-Path $folder) { Remove-Item -Path $folder -Recurse -Force }
    Expand-Archive -Path $Archive -DestinationPath $folder
    $root = (Get-ChildItem -Path $folder -Directory | Select-Object -First 1).FullName
    Copy-Item -Path $ConfigFile -Destination (Join-Path $root 'elastic-agent.yml') -Force
    & (Join-Path $root 'elastic-agent.exe') install --non-interactive --force | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "elastic-agent install ended with code $LASTEXITCODE" }
    Remove-Item -Path $folder -Recurse -Force
}

$service = Get-Service -Name 'Elastic Agent'
if ($service.Status -ne 'Running') { throw "Elastic Agent is $($service.Status)" }
[pscustomobject]@{ agent = 'running'; config = (Join-Path $installed 'elastic-agent.yml') } | ConvertTo-Json -Compress
