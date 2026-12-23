$ErrorActionPreference = 'Stop'
$base = $PSScriptRoot
$backend = Join-Path $base 'backend'
$logs = Join-Path $base 'logs'
$python = Join-Path $backend 'venv\Scripts\python.exe'
$stdout = Join-Path $logs 'servidor.log'
$stderr = Join-Path $logs 'servidor-error.log'

New-Item -ItemType Directory -Path $logs -Force | Out-Null
try {
    $response = Invoke-WebRequest -Uri 'http://127.0.0.1:5000/' -TimeoutSec 2
    if ($response.StatusCode -gt 0) { exit 0 }
} catch { }

if (-not (Test-Path -LiteralPath $python)) {
    Add-Content -LiteralPath (Join-Path $logs 'inicializacao.log') -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Falha: Python da aplicacao nao encontrado."
    exit 1
}

try {
    Start-Process -FilePath $python -ArgumentList '-u app.py' -WorkingDirectory $backend `
        -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden
} catch {
    Add-Content -LiteralPath $stderr -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Falha ao iniciar backend: $($_.Exception.Message)"
    exit 1
}
