param(
  [string]$StateDirectory = (Join-Path $env:LOCALAPPDATA 'aseprite-live-mcp'),
  [switch]$Live,
  [switch]$Preview,
  [int]$Timeout = 10,
  [switch]$NoRegister
)
$ErrorActionPreference = 'Stop'
$state = [IO.Path]::GetFullPath($StateDirectory)
$python = Join-Path $state 'runtime\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) { throw 'Installed runtime missing; run install.ps1 first' }
$verification = (& (Join-Path $PSScriptRoot 'runtime.ps1') -Mode Verify -StateDirectory $state) | ConvertFrom-Json
if ($verification.state -ne 'verified') { throw 'Changed/unmanaged runtime; inspect inventory before executing Python' }
$previousPythonPath = $env:PYTHONPATH
try {
  Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
  $arguments = @('-m','aseprite_mcp.doctor','--manifest',(Join-Path $state 'install.json'),'--timeout',"$Timeout")
  if ($Live) { $arguments += '--live' }
  if ($Preview) { $arguments += '--preview' }
  if ($NoRegister) { $arguments += '--no-register' }
  & $python @arguments
  if ($LASTEXITCODE -ne 0) { throw 'Doctor reported failed checks; inspect JSON output' }
} finally {
  if ($null -eq $previousPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH = $previousPythonPath }
}
