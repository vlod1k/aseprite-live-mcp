param([string]$OutputDirectory = (Join-Path $PSScriptRoot '..\dist'))
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$output = [IO.Path]::GetFullPath($OutputDirectory)
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'uv is required' }
& uv build $repo --out-dir $output
if ($LASTEXITCODE -ne 0) { throw 'Build failed' }
$wheels = @(Get-ChildItem -LiteralPath $output -Filter 'aseprite_live_mcp-*.whl')
if ($wheels.Count -ne 1) { throw 'Use an output directory containing one release version' }
$wheel = $wheels[0]
$version = $wheel.Name.Split('-')[1]
$sdist = Join-Path $output "aseprite_live_mcp-$version.tar.gz"
if (-not (Test-Path -LiteralPath $sdist)) { throw 'Source distribution missing' }
$zipPath = Join-Path $output "aseprite-live-mcp-$version-windows.zip"
if (Test-Path -LiteralPath $zipPath) { throw 'Release zip exists; choose a fresh output directory' }
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$stream = [IO.File]::Open($zipPath,[IO.FileMode]::CreateNew)
$archive = [IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Create)
try {
  $files = @('requirements.lock','LICENSE','THIRD_PARTY_NOTICES.md','README.md',
    'scripts/install.ps1','scripts/uninstall.ps1','scripts/doctor.ps1','scripts/runtime.ps1',
    'docs/PHASE7.md','docs/RELEASE_NOTES.md')
  $demo = 'examples/phase7/knight'
  $files += @("$demo/README.md","$demo/trace.jsonl","$demo/measurements.json",
    "$demo/run.json","$demo/codex-vision.json","$demo/unity/sheet.png","$demo/unity/manifest.json")
  foreach ($stage in 0..3) {
    foreach ($suffix in @('-1x.png','-4x.png','-contact.png','-metrics.json','.aseprite')) {
      $files += "$demo/pass-$stage$suffix"
    }
  }
  foreach ($name in $files) {
    [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive,(Join-Path $repo $name),$name) | Out-Null
  }
  [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive,$wheel.FullName,$wheel.Name) | Out-Null
} finally { $archive.Dispose(); $stream.Dispose() }
$checksums = foreach ($path in @($wheel.FullName,$sdist,$zipPath)) {
  $inputStream = [IO.File]::OpenRead($path)
  $sha = [Security.Cryptography.SHA256]::Create()
  try { $hash = [BitConverter]::ToString($sha.ComputeHash($inputStream)).Replace('-','').ToLowerInvariant() }
  finally { $inputStream.Dispose(); $sha.Dispose() }
  "$hash  $([IO.Path]::GetFileName($path))"
}
[IO.File]::WriteAllLines((Join-Path $output 'SHA256SUMS'),[string[]]$checksums,[Text.UTF8Encoding]::new($false))
Write-Output "Built local release $version in $output"
