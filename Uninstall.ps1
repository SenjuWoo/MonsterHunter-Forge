[CmdletBinding()]
param()
# Removes the agent skill copies and this folder from the user PATH. Projects and this checkout are left alone.
$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
foreach ($t in @((Join-Path $env:USERPROFILE '.claude\skills\monsterhunter-forge'), (Join-Path $env:USERPROFILE '.agents\skills\monsterhunter-forge'))) {
  if (Test-Path $t) { Remove-Item -Recurse -Force $t; Write-Host "removed $t" }
}
# Read as stored (%VARS% not expanded), written back with the same registry type and only when this folder was listed.
$key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
$userPath = [string]$key.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
if ($userPath) {
  $parts = @($userPath -split ';' | Where-Object { $_ })
  $keep = @($parts | Where-Object { [Environment]::ExpandEnvironmentVariables($_).TrimEnd('\') -ine $root.TrimEnd('\') })
  if ($keep.Count -ne $parts.Count) {
    $key.SetValue('Path', ($keep -join ';'), $key.GetValueKind('Path'))
    [Environment]::SetEnvironmentVariable('MHFORGE_PATH_SIGNAL', $null, 'User')   # tells open programs the environment changed
    Write-Host "removed $root from the user PATH"
  }
}
$key.Close()
Write-Host 'done. A bundle shim (if any) is removed by: python <bundle>\TOOLS\app_paths.py --fix --prune-dead'
