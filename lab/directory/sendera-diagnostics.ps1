$ErrorActionPreference = 'Continue'
$port = [System.IO.Ports.SerialPort]::new('COM1', 115200)
$lost = 0

function Write-Diagnostic([string] $Text) {
    $clean = ($Text -replace '\b\d{12}\b', '<account>' -replace '\b\d{1,3}(\.\d{1,3}){3}\b', '<address>' -replace '\s+', ' ').Trim()
    try {
        $port.Open()
        $port.WriteLine("orvessa-diag $(Get-Date -Format HH:mm:ss) $($clean.Substring(0, [Math]::Min(240, $clean.Length)))")
        $port.Close()
    }
    catch { $script:lost += 1 }
}

function Test-Port([string] $Name) {
    $client = [System.Net.Sockets.TcpClient]::new()
    try { $client.ConnectAsync($Name, 443).Wait(3000) } catch { $false } finally { $client.Dispose() }
}

foreach ($round in 1..25) {
    $agent = (Get-Service -Name AmazonSSMAgent -ErrorAction SilentlyContinue).Status
    $route = [bool](Get-NetRoute -DestinationPrefix '169.254.169.254/32' -ErrorAction SilentlyContinue)
    $imds = try { [bool](Invoke-RestMethod -Method Put -Uri 'http://169.254.169.254/latest/api/token' -Headers @{ 'X-aws-ec2-metadata-token-ttl-seconds' = '60' } -TimeoutSec 3) } catch { $false }
    $watch = [System.Diagnostics.Stopwatch]::StartNew()
    $dns = try { [bool](Resolve-DnsName -Name 'ssm.ap-southeast-5.amazonaws.com' -DnsOnly -ErrorAction Stop) } catch { $false }
    $resolved = $watch.ElapsedMilliseconds
    Write-Diagnostic "round=$round agent=$agent imds_route=$route imds=$imds dns=$dns dns_ms=$resolved ssm443=$(Test-Port 'ssm.ap-southeast-5.amazonaws.com') ec2messages443=$(Test-Port 'ec2messages.ap-southeast-5.amazonaws.com') ssmmessages443=$(Test-Port 'ssmmessages.ap-southeast-5.amazonaws.com') lost=$lost"
    $log = Join-Path $env:ProgramData 'Amazon\SSM\Logs\amazon-ssm-agent.log'
    Get-Content -Path $log -Tail 300 -ErrorAction SilentlyContinue | Where-Object { $_ -match 'ERROR|WARN' } | Select-Object -Last 3 | ForEach-Object { Write-Diagnostic "log $_" }
    Start-Sleep -Seconds 50
}
