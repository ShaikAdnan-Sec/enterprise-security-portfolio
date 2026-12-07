$ErrorActionPreference = 'Stop'

$sshDir = Join-Path $env:ProgramData 'ssh'
Set-Service -Name sshd -StartupType Disabled
Remove-Item -Path (Join-Path $sshDir 'administrators_authorized_keys') -Force -ErrorAction SilentlyContinue
Get-ChildItem -Path $sshDir -Filter 'ssh_host_*' -ErrorAction SilentlyContinue | Remove-Item -Force

$ec2launch = Join-Path $env:ProgramFiles 'Amazon\EC2Launch\ec2launch.exe'
& $ec2launch reset --block
& $ec2launch sysprep --shutdown --block
