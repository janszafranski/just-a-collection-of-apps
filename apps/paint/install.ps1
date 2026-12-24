# install.ps1 — just a... PAINTcanvas: a tiny raster image editor. (Windows)
#
# This is the Windows counterpart of install.sh. It mirrors the same logic:
#   * find Python 3, or tell you exactly how to get it;
#   * use your system PySide6 if it imports, otherwise build a private venv under
#     %LOCALAPPDATA%\paint\venv (a one-off ~150 MB download);
#   * install the SAME dependencies install.sh uses — PySide6, Pillow, numpy —
#     plus the same two strictly OPTIONAL extras: OpenCV for the Smart Mask tool
#     and rawpy (LibRaw) for Import Raw. Exactly like install.sh, a failed
#     install of either never aborts the setup — and, since JAN-926, says what
#     pip actually said rather than guessing at "(offline?)";
#   * copy the app + its data beside it, register the bundled fonts for your
#     user, and make a launcher and a Start-Menu shortcut.
#
# Run as your normal user (no admin needed). From PowerShell:
#     powershell -ExecutionPolicy Bypass -File .\install.ps1
#
# NOTE: this installs FROM SOURCE and needs Python. If you'd rather not install
# Python at all, grab the prebuilt PAINTcanvas.exe from the project's Releases
# page — see packaging\windows\README.md.

$ErrorActionPreference = 'Stop'

# ----- this app's profile (the only thing that differs between the four) ------
$AppId       = 'paint'
$ProductName = 'just a... PAINTcanvas'
$MainPy      = 'paint.py'
$ExtraPy     = @()                                  # no extra python modules
$Deps        = @('PySide6', 'Pillow', 'numpy')      # same as install.sh
# Optional extras, in install.sh's order; never fatal. Probe is the import name.
$OptionalExtras = @(
  @{ Package = 'opencv-python-headless'; Probe = 'cv2';
     Adding  = 'Adding OpenCV for the sharpest Smart Mask edges (optional — safe to skip)...';
     Ready   = 'OpenCV ready.';
     Missing = 'OpenCV did not install — Smart Mask will use its built-in NumPy fallback.' },
  # rawpy is LibRaw, and it is what Import Raw develops a camera raw file with
  # (File > Import Raw…, guide ch. 4 p. 38). It matters more on Windows than on
  # Linux: there is no kimageformats raw plugin here, so without rawpy a .dng
  # does not open at all. See docs\RAW-DECODER.md.
  @{ Package = 'rawpy'; Probe = 'rawpy';
     Adding  = 'Adding rawpy for camera raw (Import Raw) (optional — safe to skip)...';
     Ready   = 'Raw decoder ready.';
     Missing = 'rawpy did not install — Import Raw will ask for it when you use it.' }
)

# -----------------------------------------------------------------------------
$Self = Split-Path -Parent $MyInvocation.MyCommand.Path
function Log  ($m) { Write-Host ":: $m"  -ForegroundColor Magenta }
function Warn ($m) { Write-Host "!! $m"  -ForegroundColor Yellow }
function Die  ($m) { Write-Host "xx $m"  -ForegroundColor Red; exit 1 }

$AppDir = Join-Path $env:LOCALAPPDATA $AppId
$BinDir = Join-Path $AppDir 'bin'

# ----- find a Python 3 launcher ----------------------------------------------
# On Windows the usual entry points are the 'py' launcher and 'python'.
function Find-Python {
  foreach ($cand in @('py', 'python', 'python3')) {
    $cmd = Get-Command $cand -ErrorAction SilentlyContinue
    if ($cmd) {
      $exe = $cmd.Source
      $pargs = @()
      if ($cand -eq 'py') { $pargs = @('-3') }      # force Python 3 via the launcher
      try {
        $v = & $exe @pargs '-c' 'import sys;print(sys.version_info[0])' 2>$null
        if ($LASTEXITCODE -eq 0 -and "$v".Trim() -eq '3') {
          return [pscustomobject]@{ Exe = $exe; Args = $pargs }
        }
      } catch { }
    }
  }
  return $null
}

$py = Find-Python
if (-not $py) {
  Die @"
Python 3 was not found on your PATH.

Install it (either one works), then re-run this installer:
  * winget:        winget install Python.Python.3
  * or download:   https://www.python.org/downloads/windows/
                   (tick "Add python.exe to PATH" in the installer)
"@
}
function Py { param([Parameter(ValueFromRemainingArguments=$true)]$a) & $py.Exe @($py.Args + $a) }

# ----- make sure PySide6 is available, provisioning a venv if need be --------
$VenvPy = Join-Path $AppDir 'venv\Scripts\python.exe'
$Run = $null

Py '-c' 'import PySide6' 2>$null
if ($LASTEXITCODE -eq 0) {
  Log 'Found PySide6 — using your system Python.'
  $Run = @{ Exe = $py.Exe; Args = $py.Args; PyW = $null }
}
elseif ((Test-Path $VenvPy) -and ((& $VenvPy '-c' 'import PySide6' 2>$null); $LASTEXITCODE -eq 0)) {
  Log 'Using the private environment already set up for this app.'
  $Run = @{ Exe = $VenvPy; Args = @(); PyW = (Join-Path $AppDir 'venv\Scripts\pythonw.exe') }
}
else {
  Log "PySide6 isn't installed on this system — setting up a private environment for the app."
  Log '(a one-off download of ~150 MB; needs an internet connection)'
  $VenvDir = Join-Path $AppDir 'venv'
  if (Test-Path $VenvDir) { Remove-Item -Recurse -Force $VenvDir }
  Py '-m' 'venv' $VenvDir
  if ($LASTEXITCODE -ne 0) { Die "Could not create a Python environment at $VenvDir" }
  & $VenvPy '-m' 'pip' 'install' '--upgrade' 'pip' *> $null
  Log 'Downloading PySide6 (this can take a minute)...'
  & $VenvPy '-m' 'pip' 'install' @Deps
  if ($LASTEXITCODE -ne 0) {
    Remove-Item -Recurse -Force $VenvDir -ErrorAction SilentlyContinue
    Die "Could not download with pip. Check your internet connection and try again."
  }
  & $VenvPy '-c' 'import PySide6' 2>$null
  if ($LASTEXITCODE -ne 0) { Die "PySide6 still won't import after install." }
  $Run = @{ Exe = $VenvPy; Args = @(); PyW = (Join-Path $AppDir 'venv\Scripts\pythonw.exe') }
  Log 'Private environment ready.'
}

# ----- optional extras — NEVER abort on failure, like install.sh -------------
# pip's output is KEPT rather than sent to $null (JAN-926): a swallowed failure
# leaves nothing to say but a guess, and on Linux the guess — "(offline?)" —
# was wrong about every Arch/Fedora/Debian-13 install, where pip had refused to
# write to the system Python before reaching the network at all. There is no
# PEP 668 marker on a python.org Windows install, so there is no private
# environment to fall back to here; what this needs is to say what happened.
foreach ($extra in $OptionalExtras) {
  & $Run.Exe @($Run.Args + @('-c', "import $($extra.Probe)")) 2>$null
  if ($LASTEXITCODE -ne 0) {
    Log $extra.Adding
    $pipOut = & $Run.Exe @($Run.Args + @('-m', 'pip', 'install', $extra.Package)) 2>&1
    if ($LASTEXITCODE -eq 0) {
      Log $extra.Ready
    } else {
      Warn $extra.Missing
      Warn 'pip said:'
      $pipOut | Select-Object -Last 6 | ForEach-Object { Write-Host "     $_" }
    }
  }
}

# ----- install the app + its data beside it ----------------------------------
Log 'Installing the app'
New-Item -ItemType Directory -Force -Path $AppDir | Out-Null
Copy-Item -Force (Join-Path $Self $MainPy) (Join-Path $AppDir $MainPy)
foreach ($m in $ExtraPy) {
  if (Test-Path (Join-Path $Self $m)) { Copy-Item -Force (Join-Path $Self $m) (Join-Path $AppDir $m) }
}
foreach ($d in @('banner.png', 'manual.pdf', 'quickstart.pdf', 'manual.html', 'quickstart.html',
                 'icon-32.png', 'icon-48.png', 'icon-64.png', 'icon-128.png', 'icon-256.png')) {
  if (Test-Path (Join-Path $Self $d)) { Copy-Item -Force (Join-Path $Self $d) (Join-Path $AppDir $d) }
}

# The How to pictures (JAN-1008), read from a howto folder beside the program.
$HowSrc = Join-Path $Self 'howto'
if (Test-Path $HowSrc) {
  $HowDst = Join-Path $AppDir 'howto'
  if (Test-Path $HowDst) { Remove-Item -Recurse -Force $HowDst }
  New-Item -ItemType Directory -Force -Path $HowDst | Out-Null
  Copy-Item -Force (Join-Path $HowSrc '*.png') $HowDst
}

# ----- bundled fonts: copy beside the app AND register them for this user ----
$FontSrc = Join-Path $Self 'fonts'
if (Test-Path $FontSrc) {
  $ttfs = Get-ChildItem -Path $FontSrc -Filter '*.ttf' -ErrorAction SilentlyContinue
  if ($ttfs) {
    Log 'Installing the bundled fonts'
    $AppFonts = Join-Path $AppDir 'fonts'
    New-Item -ItemType Directory -Force -Path $AppFonts | Out-Null
    Copy-Item -Force (Join-Path $FontSrc '*.ttf') $AppFonts
    if (Test-Path (Join-Path $FontSrc 'README.txt')) { Copy-Item -Force (Join-Path $FontSrc 'README.txt') $AppFonts }
    # Per-user font install: copy into the user Fonts store and register in HKCU
    # so no admin rights are needed. (If a font is already there this is a no-op.)
    $UserFonts = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'
    New-Item -ItemType Directory -Force -Path $UserFonts | Out-Null
    $regKey = 'HKCU:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts'
    foreach ($f in $ttfs) {
      try {
        $dest = Join-Path $UserFonts $f.Name
        Copy-Item -Force $f.FullName $dest
        New-ItemProperty -Path $regKey -Name ($f.BaseName + ' (TrueType)') -Value $dest -PropertyType String -Force | Out-Null
      } catch { Warn "Could not register font $($f.Name) — the app still loads it from its own folder." }
    }
  }
}

# ----- Jan's licensed typefaces (assets\fonts) -------------------------------
# Repository resources like any other (assets\README.md). Installed per-user,
# no admin: copied into the user font store and registered in HKCU, exactly the
# way the bundled display faces above are.
$Assets = $null
foreach ($c in @((Join-Path $Self '..\..\assets'), (Join-Path $Self 'assets'))) {
  if (Test-Path $c) { $Assets = (Resolve-Path $c).Path; break }
}
if ($Assets -and (Test-Path (Join-Path $Assets 'fonts'))) {
  $lic = Get-ChildItem -Path (Join-Path $Assets 'fonts') -Recurse -File -Include *.ttf, *.otf, *.ttc -ErrorAction SilentlyContinue
  if ($lic) {
    Log "Installing $($lic.Count) licensed typefaces"
    $UserFonts = Join-Path $env:LOCALAPPDATA 'Microsoft\Windows\Fonts'
    New-Item -ItemType Directory -Force -Path $UserFonts | Out-Null
    $regKey = 'HKCU:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts'
    $failed = 0
    foreach ($f in $lic) {
      try {
        $dest = Join-Path $UserFonts $f.Name
        Copy-Item -Force $f.FullName $dest
        $kind = if ($f.Extension -ieq '.otf') { ' (OpenType)' } else { ' (TrueType)' }
        New-ItemProperty -Path $regKey -Name ($f.BaseName + $kind) -Value $dest -PropertyType String -Force | Out-Null
      } catch { $failed++ }
    }
    if ($failed) { Warn "$failed typeface(s) could not be registered." }
  }
}

# ----- the reader that opens a .Spp (assets\serif-reader) --------------------
# A pre-X3 PhotoPlus image is an OLE2 compound file, not something Qt can load,
# and `serif.photoplus` is what turns one into layers. On Linux that can come
# from a serif-linux checkout; on Windows there is no checkout, so without this
# a .spp opens as a blank page — the bug JAN-271 was raised for.
if ($Assets -and (Test-Path (Join-Path $Assets 'serif-reader'))) {
  Log 'Installing the PhotoPlus reader'
  $rdst = Join-Path $AppDir 'serif-reader'
  New-Item -ItemType Directory -Force -Path $rdst | Out-Null
  Copy-Item -Recurse -Force (Join-Path $Assets 'serif-reader\*') $rdst
}

# ----- launchers: a silent .vbs (runs pythonw, no console) + a .cmd ----------
Log 'Installing the launcher'
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
$MainPath = Join-Path $AppDir $MainPy
# Prefer pythonw from the venv if we made one, else the console python; the .vbs
# keeps a black console window from flashing up.
$PyExe  = if ($Run.PyW -and (Test-Path $Run.PyW)) { $Run.PyW } else { $Run.Exe }
$PyWExe = $PyExe
# If we're on the system interpreter, swap python.exe -> pythonw.exe for the GUI.
if (-not $Run.PyW) {
  $cand = $Run.Exe -replace 'python\.exe$', 'pythonw.exe'
  if ($cand -ne $Run.Exe -and (Test-Path $cand)) { $PyWExe = $cand }
}
$runArgs = if ($Run.Args.Count) { ($Run.Args -join ' ') + ' ' } else { '' }

$CmdPath = Join-Path $BinDir "$AppId.cmd"
@"
@echo off
"$PyWExe" $runArgs"$MainPath" %*
"@ | Set-Content -Encoding ASCII -Path $CmdPath

$VbsPath = Join-Path $BinDir "$AppId.vbs"
@"
' Silent launcher for $ProductName (no console window)
Set sh = CreateObject("WScript.Shell")
sh.Run """$PyWExe"" $runArgs""$MainPath""", 0, False
"@ | Set-Content -Encoding ASCII -Path $VbsPath

# add our bin to the *user* PATH (so `paint` works from a new terminal)
$userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (($userPath -split ';') -notcontains $BinDir) {
  $newPath = if ([string]::IsNullOrEmpty($userPath)) { $BinDir } else { "$userPath;$BinDir" }
  [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
  Warn "Added $BinDir to your PATH — open a NEW terminal for the '$AppId' command to work."
}

# ----- Start-Menu shortcut (.lnk) via WScript.Shell --------------------------
Log 'Installing the Start-Menu shortcut'
$Programs = [Environment]::GetFolderPath('Programs')
New-Item -ItemType Directory -Force -Path $Programs | Out-Null
$Lnk = Join-Path $Programs "$ProductName.lnk"
$ico = Join-Path $AppDir 'icon-256.png'   # .png; Windows prefers .ico but will show the exe/pyw icon otherwise
try {
  $ws = New-Object -ComObject WScript.Shell
  $sc = $ws.CreateShortcut($Lnk)
  $sc.TargetPath = $PyWExe
  $sc.Arguments = (($Run.Args + @("`"$MainPath`"")) -join ' ')
  $sc.WorkingDirectory = $AppDir
  $sc.Description = $ProductName
  if (Test-Path (Join-Path $AppDir 'icon.ico')) { $sc.IconLocation = (Join-Path $AppDir 'icon.ico') }
  $sc.Save()
} catch { Warn "Could not create the Start-Menu shortcut: $_" }

Log "Done. Open `"$ProductName`" from the Start Menu, or run: $AppId"
