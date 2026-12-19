# Where the depth lives

PAINTcanvas gained colour modes in 1.34. This file is the decision that had to be
taken before the first dialog was drawn, written down rather than left to emerge
from the diff — because a document that is "16-bit" in a flag and 8-bit in its
buffer is worse than a document that is honestly 8-bit, and nothing in the code
would have said which one had been built.

Everything below is measured against guide ch. 8, pp. 104–105. Read that first:
it is shorter than this file and it is the spec.

## What X8 actually offers, which is not what the register said

The register's open box read *"no CMYK, no indexed colour, no duotone, no
16-bit-per-channel"*. Three of those four are not X8 features. The guide's own
`Image ▸ Colour Mode` table (p. 105) has exactly six entries:

```
RGB 8 Bits/Channel          Lab 8 Bits/Channel          Greyscale 8 Bits/Channel
RGB 16 Bits/Channel         Lab 16 Bits/Channel         Greyscale 16 Bits/Channel
```

Three spaces × two depths. There is no CMYK document mode in X8, no indexed
colour mode and no duotone mode. **CMYK in X8 is a picking model, not a document
mode** — p. 100, the Colour tab's working-colour-model drop-down, which offers
RGB, CMYK, HSB, HSL, HSL Colour Wheel, HSL Colour Box, Greyscale and Lab *for
choosing a colour*, and converts nothing about the document. That drop-down is
the **only** occurrence of the word CMYK in the whole 123-page guide; the words
*indexed* and *duotone* do not occur in it at all, in any case.

So the gap was never "four missing modes". It was two spaces (Lab, Greyscale as
a *mode* rather than as an adjustment) and one depth (16). That is what got
built. The register's section H now says so, and the mis-attributed items were
moved to the boxes that own them.

## The decision

> **The depth lives in `Layer.img`, as the QImage format, and nowhere else.**
>
> * An **8-bit** document: every `Layer.img` is `Format_ARGB32`. Byte for byte
>   what the app did before 1.34.
> * A **16-bit** document: every `Layer.img` is `Format_RGBA64`.
>
> **The space lives in the pixels too.** `Canvas.space` says how to *read* the
> buffer; switching space **rewrites every pixel**. A Greyscale document really
> has R=G=B in every layer. A Lab document really stores L\*/a\*/b\* in the three
> channels, under the encoding below, and is decoded to sRGB for display and
> export. The mode field never claims something the pixels do not back.

### Why `Format_RGBA64` and not Pillow

Pillow has no 16-bit RGB mode. `I;16` and `F` are single-band; there is no
`RGBA;16`. A 16-bit pipeline through Pillow would have meant carrying four
separate single-band images per layer, which is a different application.

`Format_RGBA64` is native to Qt, `QPainter` composites onto it directly (so
every brush, shape, gradient and blend mode keeps working with no change), and
it **round-trips exactly through PNG** — checked, not assumed:

```python
QImage(4, 4, QImage.Format_RGBA64)   # a pixel set to (40000, 1234, 65535, 65535)
img.save(buf, 'PNG')                 # -> 99 bytes
QImage().loadFromData(...)           # comes back Format_RGBA64, same four numbers
```

That matters because `.pcanvas` already stores each layer as a base64 PNG. A
16-bit document therefore saves and loads at 16 bits with a two-line change to
`b64png_to_q`, instead of a new container format.

### The Lab encoding

Lab has a negative range and PAINTcanvas's buffers do not, so a Lab document
stores, per channel, in whatever depth the document has:

```
channel 0  <-  L* / 100            L* is 0..100
channel 1  <-  (a* + 128) / 255    a* is about -128..127
channel 2  <-  (b* + 128) / 255    b* likewise
channel 3  <-  alpha, unchanged
```

`encode_lab()` / `decode_lab()` are the only two places that know this, and they
sit on top of the `_rgb_to_lab` / `_lab_to_rgb` pair that `adj_transfer_colour`
has used since 1.31 — one conversion, not two that can drift.

A consequence worth saying out loud: in Lab mode, Curves and Levels move L\*,
not R/G/B. That is not a side effect, it is the entire reason the guide offers
the mode ("professional yet natural edits", p. 104).

## The consequence: the restricted filter set, which is X8's own behaviour

Every `adj_*` and `flt_*` function in `paint.py` takes and returns an 8-bit
Pillow image. There are about sixty of them. Rewriting all sixty in NumPy was
not on the table for one phase, so a 16-bit document cannot run them — and that
turns out to be the right answer rather than a compromise, because it is what
PhotoPlus does. Guide p. 105, unprompted:

> If you don't need to work at the highest level of colour or detail (Lab or RGB
> 16 Bits/channel), you can use RGB 8-bit mode, which results in smaller file
> sizes **and allows you to use PhotoPlus's full range of special filter
> effects**.

X8's deep modes are restricted modes. So are this app's. Concretely:

* **`Canvas.apply_region()` refuses** when the document is not RGB 8-bit. One
  guard at the one funnel every Pillow op goes through, so an op that is added
  later and forgets about colour modes fails loudly instead of quietly
  truncating a 16-bit layer to 8 bits.
* **The Filter, Photo FX and Effects menus are disabled** in a deep mode, and
  so are the Adjust entries with no depth-aware form. The reason is on the
  menu's tooltip, in the guide's own terms.
* **A depth-aware tier exists** so a deep document is not read-only:
  `deep_levels`, `deep_curves`, `deep_brightness`, `deep_contrast`,
  `deep_invert` and `deep_greyscale` run the per-pixel maths in float32 over the
  native buffer and quantise back to the document's depth. `Canvas.apply_deep()`
  is their funnel, and the Adjust menu routes to it automatically whenever the
  document is deep and the adjustment has a deep form.

### Two boundaries that are real, and are not pretending otherwise

1. **Adjustment layers render at 8-bit over a deep document.**
   `_apply_adjust_layer` runs on the *composite*, through Pillow, and there is
   one for each of the fifteen `ADJ_LAYER_TYPES`. Over a 16-bit document the
   composite it hands back is 8-bit. The stored layer pixels keep their depth —
   an adjustment layer is non-destructive, so nothing is lost from the document
   — but the picture on screen and in an export is 8-bit while one is present.
   This is a precision cost on the *view*, not on the data, and it is the next
   thing to fix if the register ever needs it to be.
2. **A selection mask is 8-bit.** `Format_Grayscale8`, as it has always been.
   A 16-bit document's feathered selection therefore has 256 steps of
   feathering. PhotoPlus's does too.

## What the title bar says, and why

Guide p. 105, last line of the chapter:

> To check which mode is currently set, the Title bar shows the mode after the
> file name, zoom, and image size.

So it does now, in that order:

```
Untitled — 100% — 1000 × 700 — RGB 8 Bits/Channel — just a... PAINTcanvas
```

Before 1.34 the bar held the file name and the app name and nothing else, so
this is three facts the guide asked for, not one.

## What is deliberately not here

* **A saveable palette / swatch set.** Separable from all of the above and
  split out — the Colour panel's sixteen swatches are a hard-coded list, and
  giving them a save/load path touches no pixel code at all. See the register's
  section H.
* **ICC colour management and soft-proofing.** The register cited p. 105 for
  this and p. 105 does not mention it. The only colour-management sentence in
  the whole guide is on p. 40, about Import Raw's Colour Space drop-down
  (sRGB / AdobeRGB / ProPhoto / WideGamut): *"you'll need to enable colour
  management and pick the same colour space as your chosen workspace."* There is
  no soft-proofing chapter, no proof-colours command and no profile dialog
  anywhere in the 123 printed pages. The box has been re-cited to p. 40 and
  narrowed to what the guide actually describes.
* **The Colour tab's working colour model** (p. 100) — RGB / CMYK / HSB / HSL /
  HSL Wheel / HSL Box / Greyscale / Lab for *picking*. A new open box, because
  the old register had no box for it at all and the CMYK claim it did have
  pointed at the wrong feature.

## What became of those three — JAN-816, 19 December 2026

All three are closed, and none of them turned out to need anything from this
file's depth decision, which is worth recording because 1.34 expected two of
them to.

* **The saveable palette** landed with 1.34 itself.
* **The Colour tab's working colour model** is built in 1.35: the guide's eight,
  the Colour Spectrum, the HSL wheel and box, and the foreground/background pair
  the tab is a pair of. `COLOUR_MODELS` and `colour_to_channels` /
  `colour_from_channels` in `paint.py` are the whole of it, and it is twelve
  cases in section H of the register. **It converts nothing**, which is the
  point: the drop-down above and this file's six document modes never meet, and
  that is why CMYK is on one list and not the other.
* **ICC colour management** is declined rather than built, and the reason is
  that there is nothing left to build. The p. 40 sentence this file re-cited it
  to is *about* Import Raw's Colour Space drop-down — and JAN-789 built that
  dialog between 1.34 and 1.35, so the drop-down, its four spaces and the Bit
  Depth list beside it are all ticked in register section D. The two words the
  old p. 105 citation invented, *soft-proofing* and *profile*, have no feature
  anywhere in the guide to be held up by. See [`RAW-DECODER.md`](RAW-DECODER.md)
  for the raw-importer scope decision, which was taken there and not here.

One correction to 1.34's expectation while it is in view: this file said the raw
importer's Bit Depth list was where the 16-bit work would "have somewhere to
land". It landed the other way round — JAN-789 built the develop at 16 bits and
the join between a 16-bit develop and a 16-bit *document* is still the one open
box in section D's raw block. The depth decision in this file held; what moved
was which card did the joining.
