param(
  [string]$StateDirectory = (Join-Path $env:LOCALAPPDATA 'aseprite-live-mcp'),
  [switch]$NoRegister,
  [switch]$KeepRuntime
)
$ErrorActionPreference = 'Stop'
$state = [IO.Path]::GetFullPath($StateDirectory)
$python = Join-Path $state 'runtime\Scripts\python.exe'
$manifest = Join-Path $state 'install.json'
$runtimeHelper = Join-Path $PSScriptRoot 'runtime.ps1'
if (-not (Test-Path -LiteralPath $python) -or -not (Test-Path -LiteralPath $manifest)) { throw 'Owned runtime/manifest missing; do not delete arbitrary paths' }
$verification = (& $runtimeHelper -Mode Verify -StateDirectory $state) | ConvertFrom-Json
# A changed runtime must never be executed automatically to uninstall itself.
if ($verification.state -ne 'verified') { throw 'Runtime changed; preserving it. Review ownership inventory before executing Python' }
$previousPythonPath = $env:PYTHONPATH
try {
  Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
  $arguments = @('-m','aseprite_mcp.install','uninstall','--manifest',$manifest)
  if ($NoRegister) { $arguments += '--no-register' }
  & $python @arguments
  if ($LASTEXITCODE -ne 0) { throw 'Some changed/unmanaged items were preserved; review uninstall report' }
} finally {
  if ($null -eq $previousPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH = $previousPythonPath }
}
if (-not $KeepRuntime) {
  # Python has exited. Delete only matching inventoried files below verified root.
  & $runtimeHelper -Mode Cleanup -StateDirectory $state
}
Write-Output 'Owned extension/registration removed. Workspace assets and checkpoints preserved.'
