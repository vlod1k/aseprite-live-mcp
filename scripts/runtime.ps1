param(
  [Parameter(Mandatory=$true)][ValidateSet('Snapshot','Verify','Cleanup')][string]$Mode,
  [Parameter(Mandatory=$true)][string]$StateDirectory
)
$ErrorActionPreference = 'Stop'
$state = [IO.Path]::GetFullPath($StateDirectory)
$runtime = [IO.Path]::GetFullPath((Join-Path $state 'runtime'))
function Assert-NoLinks([string]$Path) {
  $cursor = [IO.Path]::GetFullPath($Path)
  while ($cursor) {
    if (Test-Path -LiteralPath $cursor) {
      $item = Get-Item -LiteralPath $cursor -Force
      if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'LINKED_RUNTIME_PATH' }
    }
    $parent = [IO.Path]::GetDirectoryName($cursor)
    if ($parent -eq $cursor) { break }
    $cursor = $parent
  }
}
Assert-NoLinks $runtime
$ownerPath = Join-Path $state 'runtime-owner.json'
$inventoryPath = Join-Path $state 'runtime-inventory.json'
$marker = Join-Path $runtime '.aseprite-mcp-runtime-owner'
$owner = Get-Content -LiteralPath $ownerPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($owner.schema -ne 1 -or $owner.id -notmatch '^[a-f0-9]{32}$' -or [IO.Path]::GetFullPath($owner.root) -ne $runtime -or (Get-Content -LiteralPath $marker -Raw).Trim() -ne $owner.id) { throw 'RUNTIME_OWNERSHIP_MISMATCH' }
$files = @{}
$directories = [Collections.Generic.List[string]]::new()
$links = [Collections.Generic.List[string]]::new()
function FileHash([string]$Path) {
  $stream=[IO.File]::OpenRead($Path)
  $algorithm=[Security.Cryptography.SHA256]::Create()
  try { return [BitConverter]::ToString($algorithm.ComputeHash($stream)).Replace('-','').ToLowerInvariant() }
  finally { $stream.Dispose(); $algorithm.Dispose() }
}
function Scan([string]$Folder) {
  foreach ($item in Get-ChildItem -LiteralPath $Folder -Force) {
    $relative = $item.FullName.Substring($runtime.TrimEnd('\').Length+1)
    if ($relative -eq '.aseprite-mcp-runtime-owner') { continue }
    if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) { $links.Add($relative); continue }
    if ($item.PSIsContainer) { $directories.Add($relative); Scan $item.FullName }
    else { $files[$relative] = FileHash $item.FullName }
  }
}
Scan $runtime
if ($Mode -eq 'Snapshot') {
  if ($links.Count) { throw 'LINKED_RUNTIME_PATH' }
  $inventory = @{schema=1; id=$owner.id; root=$runtime; files=$files; directories=@($directories)}
  [IO.File]::WriteAllText($inventoryPath,($inventory | ConvertTo-Json -Depth 6),[Text.UTF8Encoding]::new($false))
  @{state='snapshotted'; files=$files.Count} | ConvertTo-Json -Compress
  exit 0
}
$inventory = Get-Content -LiteralPath $inventoryPath -Raw -Encoding UTF8 | ConvertFrom-Json
if ($inventory.schema -ne 1 -or $inventory.id -ne $owner.id -or [IO.Path]::GetFullPath($inventory.root) -ne $runtime) { throw 'RUNTIME_INVENTORY_MISMATCH' }
function OwnedPath([string]$Relative) {
  if ([IO.Path]::IsPathRooted($Relative) -or ($Relative -split '[/\\]' | Where-Object {$_ -in @('','.','..')})) { throw 'INVALID_RUNTIME_INVENTORY_PATH' }
  $path = [IO.Path]::GetFullPath((Join-Path $runtime $Relative))
  if (-not $path.StartsWith($runtime.TrimEnd('\')+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'RUNTIME_PATH_ESCAPE' }
  return $path
}
$preserved = [Collections.Generic.List[string]]::new()
$removed = 0
foreach ($property in $inventory.files.PSObject.Properties) {
  $path = OwnedPath $property.Name
  if ($property.Value -notmatch '^[a-f0-9]{64}$') { throw 'INVALID_RUNTIME_HASH' }
  if ($files.ContainsKey($property.Name) -and $files[$property.Name] -eq $property.Value) {
    if ($Mode -eq 'Cleanup') { Assert-NoLinks $path; Remove-Item -LiteralPath $path -Force; $removed++ }
  } else { $preserved.Add($property.Name) }
}
foreach ($relative in $files.Keys) {
  if (-not ($inventory.files.PSObject.Properties.Name -contains $relative)) { $preserved.Add($relative) }
}
foreach ($relative in $links) { $preserved.Add($relative) }
foreach ($relative in $directories) {
  if (-not ($inventory.directories -contains $relative)) { $preserved.Add($relative) }
}
if ($Mode -eq 'Cleanup') {
  foreach ($relative in ($inventory.directories | Sort-Object Length -Descending)) {
    $path = OwnedPath $relative
    if ((Test-Path -LiteralPath $path) -and -not (@($links) -contains $relative)) {
      Assert-NoLinks $path
      if (-not @(Get-ChildItem -LiteralPath $path -Force).Count) { Remove-Item -LiteralPath $path -Force }
    }
  }
  if (-not $preserved.Count) {
    Remove-Item -LiteralPath $marker
    Remove-Item -LiteralPath $runtime
    Remove-Item -LiteralPath $ownerPath,$inventoryPath
  }
}
$status = if ($preserved.Count) {'partial'} elseif ($Mode -eq 'Cleanup') {'removed'} else {'verified'}
@{state=$status; files_removed=$removed; preserved=@($preserved)} | ConvertTo-Json -Depth 4 -Compress
