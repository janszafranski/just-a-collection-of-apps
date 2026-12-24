<#
  build-windows-exe.ps1 — build standalone Windows .exe files for the four
  "just a..." apps with PyInstaller.

  WHERE THIS RUNS: on WINDOWS only (it produces native Windows .exe files, which
  cannot be cross-compiled from Linux/macOS). The GitHub Actions workflow
  .github/workflows/windows-build.yml runs this on a `windows-latest` runner —
  that CI job is what genuinely produces the downloadable Windows versions.

  WHAT IT DOES: for each app it runs PyInstaller as a ONE-FILE, WINDOWED (no
  console) build, bundling the app's .py (and helper modules) plus its data
  (fonts\, banner.png, icon-*.png, manual.pdf, quickstart.pdf, and any app
  extras) via --add-data, with the app icon, producing dist\<ProductName>.exe.

  USAGE (from the repo root, on Windows, with PyInstaller + each app's deps
  already pip-installed — the CI workflow does that for you):
      pwsh -File tools\build-windows-exe.ps1
      pwsh -File tools\build-windows-exe.ps1 -App paint      # just one app
#>
param(
  [ValidateSet('paint', 'draw', 'pagecreator', 'webcreator', 'movie', 'collectionofapps', 'all')]
  [string]$App = 'all'
)
$ErrorActionPreference = 'Stop'

$RepoRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$AppsRoot = Join-Path $RepoRoot 'apps'
$DistDir  = Join-Path $RepoRoot 'dist'
$WorkDir  = Join-Path $RepoRoot 'build'
# On Windows, --add-data uses ';' between SRC and DEST (':' on *nix).
$Sep = ';'

# ----- per-app build matrix ---------------------------------------------------
# product  = nice Windows product name -> dist\<product>.exe
# main     = entry-point .py
# modules  = extra .py files to --add-data alongside the entry point
# data     = extra data files (banner/manual/etc) copied into the bundle root
$Matrix = @(
  # assets/serif-reader, for the third app that needs it: a pre-X3 PhotoPlus
  # .Spp is an OLE2 compound file and `serif.photoplus` is what turns one into
  # layers. Same argument as PAGEdesigner's below — a Windows .exe has no
  # serif-linux checkout and never will, so without this a .spp opens here as a
  # blank page, which is the bug JAN-271 was raised for.
  @{ id = 'paint';       product = 'just a... PAINTcanvas';  main = 'paint.py';
     modules = @();
     data = @('banner.png', 'manual.pdf', 'quickstart.pdf', 'manual.html', 'quickstart.html');
     appdirs = @('howto');
     assets = @(@{ from = 'serif-reader'; to = 'serif-reader' }) },
  # Renamed from 'just a... DRAWmaster' for v1.0.4. The product name is what
  # names the .exe, and the .exe name is what the website's Windows button and
  # the launcher's winexe fetch by, so the three move together with a release.
  # appdirs: folders beside the program that the app reads by name, bundled
  # under the same name (data files land in the bundle root instead).
  @{ id = 'draw';        product = 'just a... GRAPHICartist'; main = 'draw.py';
     modules = @();
     data = @('banner.png', 'manual.pdf', 'quickstart.pdf', 'manual.html', 'quickstart.html');
     appdirs = @('howto') },
  # assets/pageplus-templates travels inside this one: the catalogue is the
  # index and these are the files it indexes, and PAGEdesigner hides the whole
  # section unless both are present. Licensed Serif content, committed and
  # shipped on Jan's instruction of 3 Dec 2026 — see assets/README.md.
  #
  # assets/serif-reader is what OPENS them. A .ppp is read for real by the
  # `serif` package, which on Linux can come from a serif-linux checkout; a
  # Windows .exe has no checkout and never will, so without this the 698
  # templates would install and none of them would open. 224 KB of pure Python.
  #
  # assets/theme-assets is what Serif installed with ITSELF: a theme background
  # or social icon was linked rather than embedded, so the publication carries a
  # C:\Program Files path and no pixels, and these 14 files (292 KB, off Jan's
  # own install media) are the only way to get them back.
  @{ id = 'pagecreator'; product = 'just a... PAGEdesigner'; main = 'pagecreator.py';
     modules = @('page_templates.py', 'page_assets.py');
     data = @('banner.png', 'manual.pdf', 'quickstart.pdf', 'manual.html', 'quickstart.html',
              'pageplus-templates.json');
     assets = @(@{ from = 'pageplus-templates'; to = 'pageplus-templates' },
                @{ from = 'serif-reader';       to = 'serif-reader' },
                @{ from = 'theme-assets';       to = 'theme-assets' }) },
  # Same reader and the same theme images, for Open > WebPlus Site: a .wpp needs
  # both exactly as a .ppp does, and the six background bands of Jan's 2015 site
  # are the case that made it matter.
  @{ id = 'webcreator';  product = 'just a... WEBcreator';   main = 'webcreator.py';
     modules = @('test_webplus_import.py');
     data = @('banner.png', 'manual.pdf', 'quickstart.pdf', 'manual.html', 'quickstart.html',
              'serif-templates.json', 'guide_example_site.png');
     appdirs = @('howto');
     assets = @(@{ from = 'serif-reader'; to = 'serif-reader' },
                @{ from = 'theme-assets'; to = 'theme-assets' }) },
  # MOVIEeditor renders with ffmpeg, so its .exe bundles ffmpeg.exe + ffprobe.exe
  # (placed in <repo>\ffmpeg\ by the CI workflow before this script runs).
  @{ id = 'movie';       product = 'just a... MOVIEeditor';  main = 'movie.py';
     modules = @();
     data = @('banner.png', 'manual.pdf', 'quickstart.pdf', 'manual.html', 'quickstart.html');
     appdirs = @('howto');
     ffmpeg = $true },
  # The launcher carries assets/fonts for the whole suite and unpacks it to
  # LOCALAPPDATA on first run (win_install_fonts). One copy, not six: these are
  # one-file builds, and a one-file build unpacks its WHOLE bundle to %TEMP% on
  # every launch, so 55 MB of typefaces inside each app is 55 MB unpacked every
  # time any app starts.
  @{ id = 'collectionofapps'; product = 'just a... CREATORsuite'; main = 'collectionofapps.py';
     modules = @();
     data = @('banner.png', 'manual.html', 'quickstart.pdf', 'quickstart.html');
     assets = @(@{ from = 'fonts'; to = 'licensed-fonts' }) }
)

function Log  ($m) { Write-Host ":: $m" -ForegroundColor Cyan }
function Warn ($m) { Write-Host "!! $m" -ForegroundColor Yellow }

# Turn the 256px PNG icon into a multi-size .ico (PyInstaller wants .ico on
# Windows). Pillow is installed for paint, and PyInstaller pulls it in anyway;
# if conversion fails for any reason we just build without a custom icon.
function Make-Ico {
  param($AppDir)
  $png = Join-Path $AppDir 'icon-256.png'
  $ico = Join-Path $AppDir 'icon.ico'
  if (-not (Test-Path $png)) { return $null }
  if (Test-Path $ico) { return $ico }
  $py = @"
from PIL import Image
im = Image.open(r'''$png''').convert('RGBA')
im.save(r'''$ico''', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)])
"@
  try {
    $py | & python -
    if (Test-Path $ico) { return $ico }
  } catch { Warn "Icon conversion failed ($_) — building $AppDir without a custom icon." }
  return $null
}

function Build-One {
  param($entry)
  $AppDir = Join-Path $AppsRoot $entry.id
  $Main   = Join-Path $AppDir $entry.main
  if (-not (Test-Path $Main)) { Warn "Skipping $($entry.id): $Main not found."; return }

  Log "Building $($entry.product)  (dist\$($entry.product).exe)"

  $pyargs = @(
    '--noconfirm', '--clean',
    '--onefile', '--windowed',
    '--name', $entry.product,
    '--distpath', $DistDir,
    '--workpath', $WorkDir,
    '--specpath', $WorkDir
  )

  # custom icon (best effort)
  $ico = Make-Ico $AppDir
  if ($ico) { $pyargs += @('--icon', $ico) }

  # helper python modules travel with the bundle
  foreach ($m in $entry.modules) {
    $src = Join-Path $AppDir $m
    if (Test-Path $src) { $pyargs += @('--add-data', "$src$Sep.") }
  }

  # app icons (so the app can load its own window icon at runtime)
  foreach ($sz in @(32, 48, 64, 128, 256)) {
    $src = Join-Path $AppDir "icon-$sz.png"
    if (Test-Path $src) { $pyargs += @('--add-data', "$src$Sep.") }
  }

  # data files
  foreach ($d in $entry.data) {
    $src = Join-Path $AppDir $d
    if (Test-Path $src) { $pyargs += @('--add-data', "$src$Sep.") }
    else { Warn "  (data file $d not present — skipping)" }
  }

  # folders out of the app's own directory, kept as folders (the How to
  # pictures, JAN-1006/JAN-1007/JAN-1008/JAN-1009): DRAW, MOVIE, PAINT and WEB read
  # howto\<name>.png beside themselves.
  foreach ($d in @($entry.appdirs)) {
    if (-not $d) { continue }
    $src = Join-Path $AppDir $d
    if (Test-Path $src) { $pyargs += @('--add-data', ($src + $Sep + $d)) }
    else { Warn "  (folder $d not present — skipping)" }
  }

  # Shared resources out of <repo>\assets\ — Jan's typefaces and the PagePlus
  # template pack. These are whole directory trees rather than single files, so
  # they go in with SOURCE<sep>DESTDIR and land under that name in the bundle.
  foreach ($a in @($entry.assets)) {
    if (-not $a) { continue }
    $src = Join-Path (Join-Path $RepoRoot 'assets') $a.from
    if (Test-Path $src) {
      $n = (Get-ChildItem -Recurse -File $src | Measure-Object).Count
      Log "  bundling assets\$($a.from) -> $($a.to) ($n files)"
      $pyargs += @('--add-data', ($src + $Sep + $a.to))
    } else {
      Warn "  (assets\$($a.from) not present — $($entry.id) will ship without it)"
    }
  }

  # MOVIEeditor: bundle ffmpeg.exe + ffprobe.exe (its render engine) from <repo>\ffmpeg\
  if ($entry.ffmpeg) {
    $FfDir = Join-Path $RepoRoot 'ffmpeg'
    $found = $false
    foreach ($tool in @('ffmpeg.exe', 'ffprobe.exe')) {
      $src = Join-Path $FfDir $tool
      if (Test-Path $src) { $pyargs += @('--add-binary', "$src$Sep."); $found = $true }
      else { Warn "  ($tool not found in $FfDir — the MOVIEeditor .exe will need ffmpeg on PATH)" }
    }
    if ($found) { Log "  bundling ffmpeg for $($entry.id)" }
  }

  # bundled fonts: each app's fonts\ is a symlink into pagecreator\fonts, which
  # git on Windows checks out as a text stub (so Resolve-Path yields an empty
  # source and PyInstaller rejects the --add-data). Bundle the REAL directory.
  $FontDir  = Join-Path $AppDir 'fonts'
  $FontReal = Join-Path (Join-Path $AppsRoot 'pagecreator') 'fonts'
  if ((Test-Path $FontDir) -and (Test-Path $FontReal)) {
    # NB: build the value in a variable — `"$x$Sep" + 'fonts'` inside @(...) is
    # parsed by PowerShell as THREE array elements, which mangles the args.
    $fontArg = $FontReal + $Sep + 'fonts'
    $pyargs += @('--add-data', $fontArg)
  }

  $pyargs += $Main

  # Diagnose + repair: log and drop any --add-data/--add-binary whose value isn't
  # exactly SOURCE<sep>DEST with both sides non-empty (PyInstaller 6 rejects those
  # with "You have to specify both SOURCE and DEST" and fails the whole build).
  $safe = New-Object System.Collections.ArrayList
  $i = 0
  while ($i -lt $pyargs.Count) {
    $a = [string]$pyargs[$i]
    if (($a -eq '--add-data' -or $a -eq '--add-binary') -and ($i + 1 -lt $pyargs.Count)) {
      $v = [string]$pyargs[$i + 1]
      $parts = $v.Split($Sep)
      if ($parts.Length -eq 2 -and $parts[0] -ne '' -and $parts[1] -ne '') {
        [void]$safe.Add($a); [void]$safe.Add($v)
      } else {
        Warn "  dropping malformed $a value: '$v'"
      }
      $i += 2
    } else {
      [void]$safe.Add($a); $i += 1
    }
  }
  $pyargs = $safe.ToArray()

  & python -m PyInstaller @pyargs
  if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed for $($entry.id)" }
  Log "Built $($entry.product).exe"
}

New-Item -ItemType Directory -Force -Path $DistDir | Out-Null

$todo = if ($App -eq 'all') { $Matrix } else { $Matrix | Where-Object { $_.id -eq $App } }
foreach ($e in $todo) { Build-One $e }

Log 'All requested builds complete. The .exe files are in dist\'
Get-ChildItem -Path $DistDir -Filter '*.exe' | ForEach-Object { Write-Host "   $($_.Name)" }
