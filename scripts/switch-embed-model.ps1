param(
  [Parameter(Mandatory=$true)]
  [string]$ModelFile,

  [string]$ContainerName = "llamacpp-dev",
  [string]$ServerBin = "/workspace/build-out/bin/llama-server",
  [string]$ModelDir = "/models",
  [int]$Port = 8080,
  [int]$HostPort = 18080,
  [int]$CtxSize = 4096,
  [string]$GpuLayers = "999",
  [int]$HealthTimeoutSec = 300
)

$ErrorActionPreference = "Stop"

Write-Host "[1/5] Checking container status..."
$running = docker ps --filter "name=^$ContainerName$" --format "{{.Names}}"
if (-not $running) {
  throw "Container '$ContainerName' is not running. Start it first: docker compose -f docker-compose.llamacpp.yml up -d"
}

Write-Host "[2/5] Checking model file in container..."
$containerModelPath = "$ModelDir/$ModelFile"
$exists = docker exec $ContainerName bash -lc "test -f '$containerModelPath' && echo OK || echo MISSING"
if ($exists.Trim() -ne "OK") {
  throw "Model file not found in container: $containerModelPath"
}

Write-Host "[3/5] Stopping existing llama-server process (if any)..."
docker exec $ContainerName bash -lc "pkill -f 'llama-server' || true" | Out-Null
Start-Sleep -Seconds 1

Write-Host "[4/5] Starting llama-server with model: $ModelFile"
$startCmd = @"
nohup $ServerBin \
  -m $containerModelPath \
  --embeddings \
  --host 0.0.0.0 \
  --port $Port \
  -ngl $GpuLayers \
  -c $CtxSize \
  > /tmp/llama-server.log 2>&1 &
echo STARTED
"@

docker exec $ContainerName bash -lc $startCmd | Out-Null

Write-Host "[5/5] Waiting for health check..."
$healthUrl = "http://127.0.0.1:$HostPort/health"
$ok = $false
$maxTries = [Math]::Max(1, [int]([Math]::Ceiling($HealthTimeoutSec * 2)))

for ($i = 1; $i -le $maxTries; $i++) {
  try {
    $raw = Invoke-WebRequest -Method Get -Uri $healthUrl -TimeoutSec 3 -UseBasicParsing
    if ($raw.StatusCode -eq 200) {
      $resp = $raw.Content | ConvertFrom-Json
      if ($resp.status -eq "ok") {
        $ok = $true
        break
      }
    }
  } catch {
    if ($i % 10 -eq 0) {
      Write-Host ("  waiting... {0}/{1}s" -f [int]($i / 2), $HealthTimeoutSec)
    }
    Start-Sleep -Milliseconds 500
  }
}

if (-not $ok) {
  Write-Host "Health check failed. Last 120 log lines:"
  docker exec $ContainerName bash -lc "tail -n 120 /tmp/llama-server.log"
  throw "llama-server did not become healthy at $healthUrl within ${HealthTimeoutSec}s"
}

Write-Host "Switch successful."
Write-Host "Model: $containerModelPath"
Write-Host "Health: $healthUrl"
Write-Host "To inspect logs: docker exec -it $ContainerName bash -lc 'tail -f /tmp/llama-server.log'"