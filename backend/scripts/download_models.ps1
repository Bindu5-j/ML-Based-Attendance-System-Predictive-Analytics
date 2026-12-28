# Downloads the two OpenCV face models into backend\models\
# Run from the backend folder:   powershell -ExecutionPolicy Bypass -File .\scripts\download_models.ps1
#
#   face_detection_yunet_2023mar.onnx   (YuNet, MIT licence)       ~0.2 MB
#   face_recognition_sface_2021dec.onnx (SFace, Apache-2.0 licence) ~37 MB
# Source: https://github.com/opencv/opencv_zoo

$ErrorActionPreference = "Stop"
$models = Join-Path $PSScriptRoot "..\models"
New-Item -ItemType Directory -Force -Path $models | Out-Null

$files = @(
  @{ Name = "face_detection_yunet_2023mar.onnx";   Url = "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx";   MinBytes = 100000 },
  @{ Name = "face_recognition_sface_2021dec.onnx"; Url = "https://github.com/opencv/opencv_zoo/raw/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx"; MinBytes = 30000000 }
)

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
foreach ($f in $files) {
  $dest = Join-Path $models $f.Name
  if ((Test-Path $dest) -and ((Get-Item $dest).Length -ge $f.MinBytes)) {
    Write-Host "Already present: $($f.Name)" -ForegroundColor Green
    continue
  }
  Write-Host "Downloading $($f.Name) ..." -ForegroundColor Cyan
  Invoke-WebRequest -Uri $f.Url -OutFile $dest -UseBasicParsing
  $size = (Get-Item $dest).Length
  if ($size -lt $f.MinBytes) {
    Remove-Item $dest
    throw "$($f.Name) is only $size bytes - the download failed (you may have received an HTML page). Download it manually from $($f.Url)"
  }
  Write-Host ("  OK ({0:N1} MB)" -f ($size / 1MB)) -ForegroundColor Green
}
Write-Host "Models ready in $models"
