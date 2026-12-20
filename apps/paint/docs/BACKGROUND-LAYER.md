# Does PAINTcanvas have a Background layer?

Yes, from 1.36. This file is the decision, written before the first line of it
was built, because it is not a feature — it is a change to what a layer *is*,
and the register already had a tick resting on the old answer.

The question arrived as one clause of one box in section **H**: *"erasing on the
background layer exposes the background colour"*. It could not be closed as a
colour-panel line, because this app's bottom layer holds transparency and its
eraser is ticked in section **G** for clearing to transparent. One of the two had
to move. Deciding which is this file.

Everything below is measured against the published X8 user guide. The relevant
pages are 22–25 (what the layer is), 83–84 (the three erasers), 68 (canvas size)
and 13 (File ▸ New). Read those first; together they are shorter than this file
and they are the spec.

## What X8 actually says, which is more than the eraser clause

The card that commissioned this offered three answers and guessed that the first
was right. It is, and the reason is that the guide does not describe an eraser
behaviour — it describes a **kind of layer**, over five pages, with named
commands for converting in both directions:

| Guide | What it pins to the Background layer |
| --- | --- |
| p. 22 | *"one layer that behaves like a conventional 'flat' image … you can think of it as paint overlaid on an opaque, solid colour surface"*, with *standard* layers defined against it as *"transparent sheets"* |
| p. 25 | `Promote to Layer` — right-click "Background", convert to a standard layer *"(which supports transparency)"*; the name changes to "Layer \<number\>" |
| p. 25 | `Layer to Background` — the inverse, on any standard layer |
| p. 25 | Add Layer Mask, Add Layer Depth Map and Add Layer Effects are each qualified *"(not a Background layer)"* |
| p. 68 | canvas grown: the new area is filled *"(on the Background layer) with the current background colour and (on standard layers) with transparency"* |
| p. 83 | Standard Eraser: *"On the Background layer, erased pixels expose the current background colour. On other layers, they expose transparency."* |
| p. 83 | Background Eraser: *"If you use the tool on the Background layer, it's promoted to a standard layer."* |
| p. 84 | Flood Eraser: the same sentence again |
| p. 13 | File ▸ New's Background drop-down: White, Background Colour, Transparent — *"When creating an animation, Transparent is often ideal"* |

Two things fall out of that table that no amount of reasoning from the eraser
clause alone would have produced, and they are why the cheap option was not
taken.

**First, the three erasers do not agree with each other.** Only the Standard
Eraser paints the background colour. The Background Eraser and the Flood Eraser
*promote the layer* and then erase to transparency as normal. That is not a
quirk: both of them erase by colour similarity across a region, and a
region-shaped hole filled with one flat colour is not what either tool is for.
The card's option 2 — "the eraser gains the behaviour when the bottom layer
happens to be fully opaque" — has no way to express this. It has no layer kind
to promote *from*, so all three erasers would have behaved the same way, and two
of the three would have been wrong.

**Second, "fully opaque" is not the same property as "is the Background".** A
standard layer can be fully opaque by accident — paint over every pixel and it
is. Under option 2 that layer silently acquires Background-layer behaviour, and
loses it again the first time anything puts a transparent pixel in it. A tool
whose behaviour depends on a property the user cannot see and did not set is a
worse app than one without the feature, which is the real argument against the
cheap answer and not its cost.

## The decision

> **`Layer.background` is a boolean property of a layer, it means the layer's
> pixels are fully opaque, and the app keeps that true rather than hoping.**
>
> * Only `layers[0]` may carry it. There is exactly one Background layer in a
>   document, or none.
> * **None is a legal document.** `File ▸ New ▸ Transparent` produces a document
>   whose bottom layer is a standard layer, as X8's animation documents are.
>   This is the half of X8's model that the old register read as a conflict, and
>   it is not one: X8 has transparent-bottomed documents too.
> * The flag is *maintained*, not asserted. Every writer the guide names either
>   keeps the layer opaque (the Standard Eraser, a grown canvas) or clears the
>   flag first (`Promote to Layer`, the Background and Flood Erasers). Nothing
>   is permitted to put alpha into a layer that still claims to be a Background.
> * It serialises, so a `.pcanvas` reopens as the document it was saved as. A
>   file written before 1.36 has no such key and loads with the flag clear,
>   which is exactly what those documents were.

### Why a flag and not a derived property

Three candidates, two rejected:

* **`layers[0].name == 'Background'`** — a rename would change the behaviour of
  the eraser. The name is a label; this is not.
* **"every pixel has alpha 255"** — the option-2 answer, rejected above for the
  reason given there, and additionally because it costs a full-image scan at
  every stroke.
* **a flag** — what X8 has. `Promote to Layer` and `Layer to Background` are
  commands precisely because the property is set, not sensed.

The flag is not folded into `Layer.kind`. `kind` already carries
`raster | adjust | group | text | shape`, and those are mutually exclusive
*content* kinds, where a Background layer **is** a raster layer with one extra
property. A sixth `kind` would have had to answer "is a Background layer a
raster layer?" everywhere `kind == 'raster'` is tested, and the answer is yes
every time.

## What that costs, surface by surface

| Surface | Before | After |
| --- | --- | --- |
| `File ▸ New`, white or a chosen colour | `Layer(img, 'Background')`, a label | a real Background layer |
| `File ▸ New ▸ Transparent` | the same label, on a transparent layer | `Layer 1`, a standard layer, no Background |
| Opening a flat file | label | a real Background layer |
| Opening a file *with* alpha | label | `Layer 1`, standard — see below |
| Standard Eraser on it | alpha → 0 | the background colour, at the brush's own coverage |
| Background / Flood Eraser on it | alpha → 0, layer still called "Background" | layer promoted first, then alpha → 0 |
| `Image ▸ Canvas Size`, grown | new area transparent on every layer | the background colour on the Background layer, transparent on the rest |
| Add Mask, Add Effects | offered on every layer | refused on a Background layer, as p. 25 has them |
| Layers panel | "Background" | "Background ▪", the mark being the thing a rename cannot forge |
| `Layer ▸` | — | `Promote to Layer`, `Layer to Background` |

### Opening a file that has transparency in it

The guide's Background layer is *"a standard bitmap file you've opened"* — a
conventional flat image. A PNG with an alpha channel is not one, and the guide
does not say what happens to it. The two honest readings are "flatten the alpha
onto the background colour on open" and "open it as a standard layer". **This
app takes the second**, and the reason is not parity but damage: the first reading
destroys information the file carried, on open, before the user has done
anything, with no undo entry that means anything to them. A cut-out opened to be
composited would arrive already composited onto white.

So the rule is: **an opened image becomes a Background layer when it is fully
opaque, and a standard layer when it is not.** That is a single scan, once, at
open, on a path that has already decoded a whole file — not a per-stroke cost —
and it is the only place in this design where the flag is derived from pixels
rather than set. It is written here because it is a deviation and the next
person should find it as one.

The same rule covers a PhotoPlus `.spp` arriving through `load_layers`: that
file *has* a Background layer in it, PhotoPlus's own, and it is bottom-first in
the list the reader hands back, so the flag lands on the layer that held it.

## The tick that had to move, and how

Section **G** carried *"An eraser stroke takes it off —
`test_an_eraser_stroke_takes_paint_off`"*. The case built a one-layer document
through the suite's `fresh_doc` helper, named that layer `'Background'`, ran an
eraser over it and asserted alpha < 255 on `layers[0]`.

Under this decision that case asserts standard-layer behaviour on a layer
labelled as the Background. Both halves of that are now wrong to leave alone, so
both were fixed in the commit that changed the code:

* `fresh_doc` builds `Layer 1`, a standard layer, and says so. It always was
  one — nothing read the name — and 160-odd cases that paint on `layers[0]` are
  testing standard-layer behaviour, correctly, and now say which behaviour they
  are testing. The helper gained `fresh_bg_doc`, which goes through the real
  `Canvas.new_image` and therefore produces a genuine Background layer, for the
  cases that want one.
* The register's **G** box became two boxes, one per branch of p. 83's sentence,
  because one box cannot hold a conditional. The old case keeps its name and its
  assertion — the transparency half is still true and still proved — and the
  background-colour half is a new case beside it.

That is the opposite of loosening it: the assertion is unchanged and the claim
above it got narrower and true.

## What this deliberately does not do

* **No layer locking.** X8 greys out a painting tool on a locked layer; this app
  has no locks (section **G** carries that as an open box of its own). The
  Background layer's refusals here are the three p. 25 ones and no more.
* **No `Layer ▸ Flatten`.** This app has `Merge Down` and no Flatten command, so
  there is no "flatten produces a Background layer" rule to write. A merge onto
  the Background layer keeps it the Background, which is the only part of the
  question that exists here.
* **No right-click menu on the Layers tab.** X8 reaches both commands by
  right-clicking the layer row. This app reaches every other layer command from
  the `Layer` menu and has no row context menu at all; adding one is a panel
  change for a panel card, not for this one. The commands are on the `Layer`
  menu, where this app's user will look for them.
* **Add Layer Depth Map** is gated nowhere, because this app has no depth maps.
  The p. 25 sentence that names it is noted and has nothing to gate.
