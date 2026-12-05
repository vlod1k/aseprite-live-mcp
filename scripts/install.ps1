param(
  [string]$Workspace,
  [int]$Port = 9896,
  [string]$AsepriteExe,
  [string]$AsepriteUserDirectory,
  [string]$StateDirectory = (Join-Path $env:LOCALAPPDATA 'aseprite-live-mcp'),
  [string]$SkillDirectory = (Join-Path $HOME '.agents\skills\aseprite-pixel-art'),
  [string]$Wheel,
  [string]$PythonVersion = '3.14.9',
  [switch]$NoRegister,
  [switch]$NoSkill
)
$ErrorActionPreference = 'Stop'
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$state = [IO.Path]::GetFullPath($StateDirectory)
if (-not $Workspace) { $Workspace = Join-Path $state 'assets' }
if (-not $AsepriteUserDirectory) { $AsepriteUserDirectory = Join-Path $env:APPDATA 'Aseprite' }
if ($Port -lt 1 -or $Port -gt 65535) { throw 'Port must be 1..65535' }
if (-not (Get-Command uv -ErrorAction SilentlyContinue)) { throw 'Install uv from https://docs.astral.sh/uv/getting-started/installation/ first' }
$runtime = Join-Path $state 'runtime'
$python = Join-Path $runtime 'Scripts\python.exe'
$ownerPath = Join-Path $state 'runtime-owner.json'
$runtimeHelper = Join-Path $PSScriptRoot 'runtime.ps1'
$cursor = $state
while ($cursor) {
  if ((Test-Path -LiteralPath $cursor) -and ((Get-Item -LiteralPath $cursor -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) { throw 'Linked state path rejected' }
  $cursor = [IO.Path]::GetDirectoryName($cursor)
}
if (Test-Path -LiteralPath $runtime) {
  if (-not (Test-Path -LiteralPath $ownerPath) -or -not (Test-Path -LiteralPath (Join-Path $state 'runtime-inventory.json'))) { throw 'UNMANAGED_OR_PARTIAL_RUNTIME: inspect it or choose a fresh StateDirectory' }
  $verification = (& $runtimeHelper -Mode Verify -StateDirectory $state) | ConvertFrom-Json
  if ($verification.state -ne 'verified') { throw 'Runtime contains changed/unmanaged files; preserving it' }
}
$previousCache = $env:UV_CACHE_DIR
$previousPythonPath = $env:PYTHONPATH
try {
  $env:UV_CACHE_DIR = Join-Path $state 'uv-cache'
  if (-not $Wheel) {
    $bundled = @(Get-ChildItem -LiteralPath $repo -Filter 'aseprite_live_mcp-*.whl')
    if ($bundled.Count -eq 1) { $Wheel = $bundled[0].FullName }
    elseif ($bundled.Count -gt 1) { throw 'Multiple bundled wheels; pass -Wheel explicitly' }
  }
  if (-not $Wheel) {
    $build = Join-Path $state 'build'
    & uv build $repo --wheel --out-dir $build
    if ($LASTEXITCODE -ne 0) { throw 'Wheel build failed' }
    $candidates = @(Get-ChildItem -LiteralPath $build -Filter 'aseprite_live_mcp-*.whl')
    if ($candidates.Count -ne 1) { throw 'Expected one project wheel; pass -Wheel explicitly' }
    $Wheel = $candidates[0].FullName
  }
  $Wheel = (Resolve-Path -LiteralPath $Wheel).Path
  if (-not (Test-Path -LiteralPath $python)) {
    & uv venv --python $PythonVersion $runtime
    if ($LASTEXITCODE -ne 0) { throw 'uv Python/runtime creation failed' }
    $identity = [Guid]::NewGuid().ToString('N')
    [IO.File]::WriteAllText($ownerPath,(@{schema=1; id=$identity; root=$runtime}|ConvertTo-Json),[Text.UTF8Encoding]::new($false))
    [IO.File]::WriteAllText((Join-Path $runtime '.aseprite-mcp-runtime-owner'),$identity)
  }
  & uv pip install --python $python --compile-bytecode --require-hashes -r (Join-Path $repo 'requirements.lock')
  if ($LASTEXITCODE -ne 0) { throw 'Locked runtime dependency installation failed' }
  & uv pip install --python $python --compile-bytecode --reinstall --no-deps $Wheel
  if ($LASTEXITCODE -ne 0) { throw 'Project wheel installation failed' }
  Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
  $arguments = @('-m','aseprite_mcp.install','install','--workspace',[IO.Path]::GetFullPath($Workspace),'--profile',[IO.Path]::GetFullPath($AsepriteUserDirectory),'--manifest',(Join-Path $state 'install.json'),'--port',"$Port",'--skill-dir',[IO.Path]::GetFullPath($SkillDirectory))
  if ($AsepriteExe) { $arguments += @('--aseprite-exe',[IO.Path]::GetFullPath($AsepriteExe)) }
  if ($NoRegister) { $arguments += '--no-register' }
  if ($NoSkill) { $arguments += '--no-skill' }
  & $python @arguments
  $deploymentExit = $LASTEXITCODE
  & $runtimeHelper -Mode Snapshot -StateDirectory $state
  if ($deploymentExit -ne 0) { throw 'Deployment failed; inspect error/manifest before retrying' }
} finally {
  if ($null -eq $previousPythonPath) { Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue } else { $env:PYTHONPATH = $previousPythonPath }
  if ($null -eq $previousCache) { Remove-Item Env:UV_CACHE_DIR -ErrorAction SilentlyContinue } else { $env:UV_CACHE_DIR = $previousCache }
}
Write-Output 'Installed. Save your work and restart Aseprite; open a new Codex chat. Run doctor.ps1 for diagnostics.'
