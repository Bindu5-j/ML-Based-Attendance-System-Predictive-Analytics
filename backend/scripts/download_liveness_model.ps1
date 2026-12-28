# Download MiniFASNetV2 ONNX from the model publisher's Apache-2.0 project release.
# Run from backend: powershell -ExecutionPolicy Bypass -File .\scripts\download_liveness_model.ps1
$ErrorActionPreference = "Stop"
$models = Join-Path $PSScriptRoot "..\models"
New-Item -ItemType Directory -Force -Path $models | Out-Null

$name = "MiniFASNetV2.onnx"
$url = "https://github.com/yakhyo/face-anti-spoofing/releases/download/weights/$name"
$expectedBytes = 1743581
$expectedSha256 = "b32929adc2d9c34b9486f8c4c7bc97c1b69bc0ea9befefc380e4faae4e463907"
$dest = Join-Path $models $name
$temporary = "$dest.download"

if (Test-Path -LiteralPath $dest) {
  $existing = Get-FileHash -LiteralPath $dest -Algorithm SHA256
  if ((Get-Item -LiteralPath $dest).Length -eq $expectedBytes -and
      $existing.Hash.ToLowerInvariant() -eq $expectedSha256) {
    Write-Host "Verified model already present: $dest" -ForegroundColor Green
    exit 0
  }
}

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
try {
  Invoke-WebRequest -Uri $url -OutFile $temporary -UseBasicParsing
  $download = Get-Item -LiteralPath $temporary
  $hash = (Get-FileHash -LiteralPath $temporary -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($download.Length -ne $expectedBytes -or $hash -ne $expectedSha256) {
    throw "Downloaded model failed integrity verification (bytes=$($download.Length), sha256=$hash)"
  }
  Move-Item -LiteralPath $temporary -Destination $dest -Force
  Write-Host "Verified MiniFASNetV2 model installed: $dest" -ForegroundColor Green
}
finally {
  if (Test-Path -LiteralPath $temporary) {
    Remove-Item -LiteralPath $temporary -Force
  }
}
