# Dot-sourced by Install.ps1 and Uninstall.ps1 before they write under %LOCALAPPDATA%.
#
# A shell started by an MSIX-packaged app (the Claude desktop app is one) can have its %LOCALAPPDATA% writes
# redirected into %LOCALAPPDATA%\Packages\<app>\LocalCache\Local. Inside that app both views merge, so an install
# looks fine there; every other terminal sees no launcher. Seen 2026-12-01 in a shell whose process reported no
# package identity, so the write probe below is the decisive check, not GetCurrentPackageFullName alone.

function Get-AppDataRedirect {
  # Returns why %LOCALAPPDATA% writes from this process do not land in the real folder, or $null when they do.
  $local = $env:LOCALAPPDATA
  if (-not $local) { return 'LOCALAPPDATA is not set' }
  if ($local -match '\\Packages\\[^\\]+\\LocalCache(\\|$)') { return "LOCALAPPDATA is inside a package folder ($local)" }
  try {
    $sig = '[DllImport("kernel32.dll")] public static extern int GetCurrentPackageFullName(ref uint len, System.Text.StringBuilder name);'
    $k = Add-Type -MemberDefinition $sig -Name K32 -Namespace MrforgeAppDataGuard -PassThru -ErrorAction Stop
    $n = [uint32]0
    $rc = $k::GetCurrentPackageFullName([ref]$n, $null)
    if ($rc -ne 15700) { return "this process runs with an app package identity (GetCurrentPackageFullName rc $rc)" }
  } catch { }  # no compiler available: the write probe still decides
  $packages = Join-Path $local 'Packages'
  if (-not (Test-Path $packages)) { return $null }
  $name = 'mrforge-appdata-probe-' + [guid]::NewGuid().ToString('N') + '.tmp'
  $probe = Join-Path $local $name
  try {
    [IO.File]::WriteAllText($probe, 'probe')
  } catch {
    return "cannot write to $local ($($_.Exception.Message))"
  }
  $hit = $null
  foreach ($p in Get-ChildItem $packages -Directory -ErrorAction SilentlyContinue) {
    $copy = Join-Path $p.FullName ("LocalCache\Local\" + $name)
    if (Test-Path -LiteralPath $copy) {
      $hit = $p.Name
      Remove-Item -LiteralPath $copy -Force -ErrorAction SilentlyContinue
    }
  }
  Remove-Item -LiteralPath $probe -Force -ErrorAction SilentlyContinue
  if ($hit) { return "writes to $local are redirected into Packages\$hit\LocalCache\Local" }
  return $null
}

function Assert-RealAppData {
  $why = Get-AppDataRedirect
  if ($why) {
    [Console]::Error.WriteLine("MarvelRivals-Forge: run this installer from a terminal the Claude desktop app did not start (Start menu " +
      "PowerShell, or the app's Terminal panel): $why. Nothing was changed.")
    exit 3
  }
}
