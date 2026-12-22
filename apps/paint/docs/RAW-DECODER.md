# Which raw decoder, and why it is optional

PAINTcanvas gained camera raw support in JAN-789 (guide ch. 4, p. 38). This file
is the decision that had to be taken before the Import Raw dialog was drawn,
written down rather than left to emerge from the diff — because the decoder adds
a dependency outside PySide6, Pillow and NumPy, and "we used `rawpy` because it
came up first" is not a reason anybody can check later.

No `VERSION` bump goes with it, deliberately: JAN-788's colour-modes branch is in
flight against the same file and already calls itself 1.34, and two unmerged
branches claiming one release number is the sort of conflict-by-construction this
project writes files like this one to avoid. Whoever merges second takes the
number.

Everything below is measured on this machine (CachyOS, Python 3.14, PySide6 from
the system) and dated 19 December 2026. Read guide pp. 38–41 first: it is
shorter than this file and it is the spec.

## The thing that has to be decided first

A raw file is not a picture. It is one undemosaiced sensor reading per pixel
behind a colour filter array, plus the black and white levels and the colour
matrix needed to turn it into one. Turning it into a picture is *the develop*,
and the guide's whole section is about controlling the develop — so the question
is not "what can read a `.dng`" but "what lets the dialog's controls *be* the
develop, rather than re-doing it afterwards on pixels somebody else already
developed".

The guide's Import Raw dialog (p. 40) is a fixed list:

| Guide's filter | What it has to reach |
| --- | --- |
| White balance | per-channel multipliers, before demosaic |
| Lighting | exposure, brightness, the auto-levelling of p. 39 |
| Highlight recovery | clip / unclip / blend / rebuild, and highlight preservation |
| Noise reduction | FBDD before demosaic, wavelet threshold, median passes |
| Chromatic aberration | red and blue rescaled against green |
| Output ▸ Bit Depth | 8 or 16 bits per channel |
| Output ▸ Colour Space | sRGB, AdobeRGB, ProPhoto, WideGamut |

Every one of those seven is a LibRaw postprocessing parameter. That is not a
coincidence — PhotoPlus X8 and LibRaw are both doing the same job to the same
sensor data — and it is the reason the decision is really only about *how* to
reach LibRaw, not whether.

## The candidates, measured

### 1. `rawpy` — LibRaw as a Python extension  ← **chosen**

```
$ pip install rawpy
Successfully installed rawpy-0.28.0        # 3.0 MB, one wheel, no build
>>> rawpy.libraw_version
(0, 22, 2)
```

* Every control in the table above is a keyword on `RawPy.postprocess()`:
  `use_camera_wb` / `use_auto_wb` / `user_wb`, `exp_shift` / `bright` /
  `no_auto_bright`, `highlight_mode` / `exp_preserve_highlights`,
  `fbdd_noise_reduction` / `noise_thr` / `median_filter_passes`,
  `chromatic_aberration`, `output_bps`, `output_color`. The dialog therefore
  *is* the develop. `_raw_params()` in `paint.py` is the whole translation and
  it is one function.
* It hands back a NumPy array, which is the shape the rest of this app's image
  pipeline already speaks.
* It exposes what the dialog has to show beside the preview — the colour filter
  array's description and the as-shot white balance — which a subprocess would
  only expose as text to be parsed.
* Wheels for manylinux, Windows and macOS with LibRaw bundled, so `install.ps1`
  and `install.sh` both get it from `pip install rawpy` — though *which
  interpreter* pip is asked about turned out not to be a free choice. See
  "Where the wheel goes" below.

### 2. Shelling out to `dcraw`

* **Not installed here.** `which dcraw` → nothing. It *is* still packaged
  (`extra/dcraw 9.28.0-5`), but 9.28 is where upstream stopped, so shipping
  against it means shipping against a frozen decoder — and a decoder is the one
  component that has to keep learning new cameras.
* What *is* installed is LibRaw's own `dcraw_emu`, which describes itself as
  *"almost complete dcraw emulator"*. Its option list covers the same
  parameters (`-w`/`-a`/`-r`, `-H`, `-C`, `-fbdd`, `-n`, `-m`, `-6`, `-o`,
  `-aexpo`), so on this machine shelling out would work. But `dcraw_emu` is
  shipped as a LibRaw *sample program*, not an interface with a compatibility
  promise, and nothing installs it on Windows.
* Cost of the subprocess either way: a temporary file or a pipe per preview
  keystroke, PPM or TIFF to parse back, exit codes instead of exceptions, a
  second thing to find on `PATH` and a second thing to tell Jan to install when
  it is not there. For a dialog that re-develops on every slider release, that
  is the wrong shape.

**Conclusion.** Both routes end at the same library. One of them reaches it with
a function call and a NumPy array; the other with a temporary file, a parser,
and a binary that is either frozen (`dcraw`) or explicitly a demo
(`dcraw_emu`). `rawpy`.

### 3. Pillow

Does not read raw at all. `Image.open('fixture.dng')` →
`UnidentifiedImageError`. Not a candidate; recorded so nobody re-checks.

## The thing that was already there, which the register had wrong

**Qt reads camera raw on this machine.** KDE's kimageformats ships
`kimg_raw.so`, itself LibRaw-backed. It registers 26 of the 27 extensions in
`RAW_SUFFIXES` — everything but `ptx` — into
`QImageReader.supportedImageFormats()`. So:

```
QImageReader('shot.dng').format()  ->  b'raw'
```

and PAINTcanvas at `main` — with no raw code in it at all — opened a `.dng` and
built a document from it. Measured against the pristine file, not reasoned
about. The register's open box said *"no raw support of any kind: no raw
decoder, no `.dng`/`.cr2`/`.nef` path, no raw dialog"*; the first and third
clauses were true and the second was not.

Two things follow, and both are in the code:

1. **The raw check comes before `QImage` in `open_path`, not after it comes back
   null.** A raw file that fell through to `QImage` would open — at LibRaw's
   defaults, with none of guide p. 38 — and look like a success. Routing on the
   extension first is what makes the dialog reachable at all.
2. **Without `rawpy`, the file still opens.** `_open_raw_undeveloped()` hands it
   to `QImage` and marks the document undeveloped, because refusing a file the
   app can plainly read would be a regression against `main`. The status bar
   says, once, what was lost.

## Why it is optional and not required

The same arrangement OpenCV already has in this app: `install.sh` installs it
best-effort, a failed or offline install never aborts, and the feature that
needs it says what to install rather than vanishing. The difference from OpenCV
is that the fallback here is narrower — Smart Mask has a NumPy fallback that
does the same job less well, whereas an undeveloped raw open is the picture
without any of the adjusting. That is stated in the status bar and in the
register, not papered over.

A hard dependency would mean every PAINTcanvas install downloads a raw decoder
whether or not Jan owns a camera that writes raw — and on this evidence he does
not. A sweep of the whole of `/home/jan`, one filesystem, for 26 of the 27
extensions in `RAW_SUFFIXES` (all but the generic `.raw`, which would have hit
things that are not photographs) returns **nothing at all**, and `~/psp-archive`
is 184 `.psp` and 45 `.pspimage`, which is PaintShop Pro.

## Where the wheel goes

Added 22 December 2026 (JAN-926), because the paragraph above was written as if
`pip install rawpy` were a thing that works, and on this machine it is not:

```
$ python3 -m pip install rawpy
error: externally-managed-environment
```

CachyOS marks the system Python externally managed, which every current Arch,
Fedora and Debian-13-era distro does, and PEP 668 makes pip refuse **before it
opens a socket**. `install.sh` was sending both optional installs to
`/dev/null` and reporting the failure as *"not installed (offline?)"* — so the
measured state of Jan's own install was `HAS_RAWPY is False`, `HAS_CV2 is
False`, Import Raw unable to open a raw file, and a message blaming a network
that was working.

So the decoder does not go into the system Python at all. When pip refuses,
`install.sh` builds `$APPDIR/venv` with `--system-site-packages` — the system
PySide6, Pillow and NumPy still import from inside it, and only
`opencv-python-headless` and `rawpy` are added on top — and then points the
installed launcher at that interpreter, because an `import rawpy` that works
for the installer and not for the app is worth nothing. Measured here after the
change: `rawpy 0.28.0 / LibRaw 0.22.2` importable from `~/.local/bin/paint`'s
own interpreter.

Two things follow for anyone reading a failure message:

* **"(offline?)" is gone.** A failed optional install now prints pip's own last
  lines. PEP 668 is handled rather than reported; anything else is quoted.
* **The app's advice names the installer**, not `pip install rawpy`
  (`RAWPY_ADVICE` in `paint.py`). The bare pip line could not be followed on
  the distro this app is developed on.

There is no PEP 668 marker on a python.org Windows install, so `install.ps1`
needs no private environment for this — it only stopped discarding pip's output
and guessing.

## No raw file on this machine, and what the suite does about it

The parity cases cannot be ticked against a corpus that is not there, so the
suite builds one: `_dng_bytes()` in `test_parity.py` writes a minimal
uncompressed Bayer DNG — about 25 TIFF tags and 6 KB — which LibRaw accepts
through exactly the same content sniffing a Canon `.cr2` goes through. It is a
fixture and not a photograph, and the register says so.

Its content is chosen so each filter has something to bite on, which a
photograph would not have guaranteed: a dark third, a hard edge into a bright
field (chromatic aberration is a per-channel rescale — with no edge, nothing
moves), a corner at full sensor saturation (highlight recovery needs something
to recover), and a near-identity colour matrix so a white-balance shift is not
swallowed by matrix clipping. The one case that needs an underexposed frame —
the guide's levels preprocessing, which correctly does nothing to an
already-clipped picture — gets a second, dimmer fixture rather than a weakened
assertion.
