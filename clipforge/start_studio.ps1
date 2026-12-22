Write-Host "Starting ClipForge AI — UGC & SBV E-Com Video Editor..." -ForegroundColor Cyan

$port = 8910
while ($port -lt 8960) {
    $inUse = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
    if (-not $inUse) { break }
    $port++
}

$env:CLIPFORGE_PORT = "$port"
$url = "http://127.0.0.1:$port"
Write-Host "Starting server on $url ..." -ForegroundColor Yellow

$proc = Start-Process -FilePath "python" -ArgumentList "server.py" -WorkingDirectory "$PSScriptRoot\backend" -PassThru -NoNewWindow

# Wait until /api/health responds before launching the browser
$ready = $false
for ($i = 0; $i -lt 40; $i++) {
    if ($proc.HasExited) { break }
    try {
        $resp = Invoke-WebRequest -Uri "$url/api/health" -UseBasicParsing -TimeoutSec 1
        if ($resp.StatusCode -eq 200) {
            $ready = $true
            break
        }
    } catch {
        Start-Sleep -Milliseconds 300
    }
}

if ($ready) {
    Write-Host "ClipForge AI is ready at $url" -ForegroundColor Green
    Start-Process $url
    Wait-Process -Id $proc.Id
} else {
    Write-Host "Server failed to start on $url." -ForegroundColor Red
}
