# Feature parity checklist — PAINTcanvas

The target is **Serif PhotoPlus X8**, the last PhotoPlus. Sections **A**–**I**
below follow the chapters of the published X8 user guide
(`~/Documents/photoplus-reference/PhotoPlus-X8-User-Guide.pdf`, 128 PDF pages,
printed numbering to 123; the extracted text is beside it as `guide.txt`). Page
numbers refer to that guide.

Section **J** is X8's own *New features* list, taken off guide pp. 3–5 — it is
separate because "the latest version is the target" is the standard this app is
held to, and a register that ticks X5 behaviour as X8 parity has missed the
point. Section **K** is the other axis: what PAINTcanvas has that PhotoPlus
never had, pinned so a refactor cannot drop it quietly. Section **L** is
PhotoStack X8, the bundled sibling — a photo organiser, which Jan decided on
JAN-793 is a *mode of this application* rather than a second one, so it follows
the chapters of its own guide (`PhotoStack-X8-Guide.pdf`, 8 Aug 2013) and its
page numbers are that guide's. Section **M** is Serif's PhotoPlus videos, read in full by
JAN-784 and carrying one verdict per video; section **N** is the forum, read
and triaged by JAN-785, and the boxes it produced are folded into **A**–**K**
above it. With both of those read, no source this register names is still
unread.

## The precedence rule, which this app needs and WEBcreator did not

Three sources describe PhotoPlus and they do not agree, so the order matters:

1. **The X8 user guide wins on behaviour.** It is the only source written
   about X8.
2. **Serif's videos win on intent**, and on anything the guide does not cover.
   They do **not** win on behaviour, and here is why: of the **88** videos on
   this machine whose subject is PhotoPlus (measured off caption *content*, not
   titles — JAN-226), the spoken version spread is X3×10, X4×2, X5×11, X6×9,
   X7×7 and **X8×1**. Exactly one video is about the target version. The rest
   are a product two to five releases older, and several demonstrate controls
   X8 moved or removed.
3. **The forum says what users asked for**, which is neither of the above, and
   is the only evidence of what was missing.

WEBcreator's register did not need this rule, because its videos were
X7/X8-labelled. Writing it down is the difference between reading 61 tutorials
as lineage and ticking them as parity.

## What holds a tick up

**Every ticked box names a case in `test_parity.py`, and every case drives
something**: it builds the real `Main` window, or it pushes pixels through the
real adjustment, filter and compositing code and reads the pixels that come
out. Nothing in that file asserts that a function exists. A register built on
`grep` is a register that says what somebody remembered, which is the mistake
this file is written to make impossible — and it is the mistake WEBcreator's
register made twice before JAN-677 undid it.

```
cd ~/src/just-a-collection-of-apps/apps/paint && python3 -m unittest -v test_parity
```

**How many cases, ticks and open boxes there are is not written on this page.**
It is counted:

```
python3 tools/parity-counts.py --app paint
```

Why it is a command and not a number is in that file's own docstring, at
length: a total kept by hand is a total that drifted, and it is also the one
place in a register where any two cards conflict by construction.

The suite needs nothing installed beyond PySide6, Pillow and NumPy — all three
of which `paint.py` already needs to run at all — and runs headless under
`QT_QPA_PLATFORM=offscreen`. Five cases need the Serif reader and a `.spp` to
read, and each steps aside with a reason when one is absent; on this machine all
five ran. Four of those want a file of Jan's or a Serif-shipped asset; the
fifth writes its own container through `tools/make_photoplus.py` in
`serif-linux`, so it needs no corpus and no JPEG XR decoder.

**One exception, section D's raw cases.** They need `rawpy`, which is the raw
decoder and is the app's only optional dependency besides OpenCV (see
`docs/RAW-DECODER.md` for why it is that one and why it is optional). They skip
with a reason when it is absent, so a machine without it still runs the other
161 cases — but a skipped case is not evidence, and the raw boxes below are
ticked on a run where it was installed. They need no raw *file*: there is not
one on this machine, so the suite synthesises a Bayer DNG and LibRaw decodes it
through the same recognition a Canon `.cr2` goes through. How, and why that is
honest, is at `_dng_bytes` in `test_parity.py`.

**What offscreen cannot say.** With no compositor, anything about where a
*window* lands is untestable, so no box below claims a window position.

## How a box is addressed

Every box opens with its own id — its section's letter and a two-digit number:

```
- [x] `A-07` The JAN-204 theme rule: flat, follows light/dark on its own, ...
```

**An id is written once and never reused.** A card, a commit message or a branch
says *tick `E-04`*, *add `E-19`*, *reword `H-03`* and means one box, and which
box it means does not change when the prose does.

That is what they are for. On JAN-835 six open pull requests all conflicted on
this file and on nothing else, and seven of the twelve conflicting regions were
not appends — they were two branches editing the *same box*, because both had
learned something about it. Before the ids the only way a branch could say which
box it meant was to quote the prose, so two branches that agreed about a box
could not both touch it without colliding on its text; and a reader could not
tell "the same box, reworded" from "a second box about the same thing" without
reading both. Two branches touching different ids now touch different lines,
even inside one section.

So, to change a box:

- **Tick, reword or correct one** — edit the line carrying that id and leave the
  id alone. Rewording never renumbers: the id is the only handle a card written
  last week still has.
- **Add one** — take the next free id for its section, which
  `python3 tools/parity-counts.py` prints at the end of each section's row. One
  *past the highest* written there, never the first gap.
- **Remove one** — the id retires with it. Nothing takes `G-12` again.
- **Move one between sections** — it takes a new id in the section it arrives
  in, because the letter *is* the section. The old id is retired, not
  re-pointed; say which it was in the commit message.

Two branches that add a box to the same section on the same day will be given
the same next id and will collide on one line. **That is the right failure.** A
conflict over an id costs thirty seconds; two boxes for one gap merging clean is
what JAN-784 and JAN-785 did twice over, and it took reading both to notice.

`python3 tools/check-parity-register.py` refuses a register with a box carrying
no id, an id used twice, an id whose letter is not the section it sits in, a box
ticked in one place and open in another, or a conflict marker left behind — and
it asks the one question the ids cannot answer, which is whether two boxes with
*different* ids open the same way. `--self-test` breaks the register six ways on
purpose and requires every break to be caught.
---

## A. The window and its chrome  (guide ch. 1, p. 1)

- [x] `A-01` The application window builds, with every menu, dock and panel wired —
      `test_window_builds`
- [x] `A-02` A menu for each of the guide's working chapters: File, Edit, Image,
      Adjust, Filter, Select, Layer, Effects, View, Help —
      `test_menu_bar_chapters`
- [x] `A-03` A tool palette with the guide's tools on it — `test_tool_palette_populated`
- [x] `A-04` Every tool carries a label and a glyph, so it can be found —
      `test_every_tool_has_a_label_and_a_glyph`
- [x] `A-05` Dockable tabs (Layers, Colour, Info, History) — `test_docks_exist`
- [x] `A-06` Quick Start and User Guide both reachable from Help, as guide ch. 1
      "Installation" promises — `test_help_offers_both_guides`
- [x] `A-07` The JAN-204 theme rule: flat, follows light/dark on its own, with a
      three-way View ▸ Appearance override — `test_appearance_override_present`
- [x] `A-08` Customisable toolbars and palettes (guide p. 7) —
      `test_the_tool_rail_and_the_palettes_are_the_users_to_change`,
      `test_the_tools_own_controls_appear_with_the_tool`. The docks
      could already be moved and pinned; what was fixed was which *controls* sat
      on them, because `Main.TOOLS` was walked literally and every panel was
      built unconditionally. View ▸ Customise Toolbars and Palettes… is two
      checkable lists: which tools are on the rail and in what order, and which
      palettes the window has. A tool taken off the rail keeps its action and its
      menu entry — off the rail is not out of the app, which the case asserts by
      reaching a removed tool with `set_tool`. The rail stores two lists rather
      than one, and that is the part worth knowing: a single list cannot tell "the
      user removed this" from "this did not exist when they chose", so an upgrade
      that added a tool would either hide it or undo their rail. `toolrail_known`
      records what was on offer at the time, so a new tool is appended and a
      removed one stays removed (JAN-792). The second case is the repair that came
      out of building the first: the *top* bar's per-tool groups never appeared or
      disappeared with their tool at all, because a widget on a `QToolBar` is shown
      and hidden by the `QWidgetAction` `addWidget` returns and every group here
      hid the widget instead. The wand, Smart Mask and shape controls therefore sat
      on the bar whatever tool was in hand, and the whole Crop group was invisible
      — found photographing the crop definitions, which land in it (JAN-792).
- [x] `A-09` A Studio-style workspace preset the user can save and restore by name —
      `test_a_workspace_is_saved_and_restored_by_name`. Four workspace tours show
      it as a named drop-down with a Window ▸ Studio Tabs ▸ Reset Workspace Tabs
      beside it (`RE4zKqHtRcQ`, `lbEx81rbWdo`, `4sW5xL0OxEE`, `I7xuRDPqBmA`), and
      that is what it is: the drop-down is on the View toolbar beside the pin, the
      entries are under View ▸ Studio Tabs. A workspace is the whole arrangement
      under a name — geometry, Qt's panel state, the rail and the palette set.
      JAN-741 already remembered *one* unnamed arrangement across a quit; what was
      missing was a second one, so the case saves two and asserts that coming back
      to the first returns the first. Reset rebuilds the shipped arrangement from
      the code rather than restoring a stored blob, because the default is the
      code (JAN-792).
- [ ] `A-10` A Macros tab: record a sequence of edits, replay it on another picture,
      and a shipped library to start from. It is one of the seven studio tabs
      in X7's own workspace tour (`lbEx81rbWdo`), X3 shipped 200 of them
      (`LSFf1uYgNbc`), and a working photographer names macros as how he
      reproduces a film look on demand (`xJfYotsghSE`). Carried by rule 2 of
      the precedence rule — the extracted guide text does not cover it. Nothing
      in `paint.py` records or replays anything.
- [ ] `A-11` **Customisable keyboard shortcuts.** Every shortcut in `build_menu` is a
      literal `QKeySequence` — there is no table to edit and nowhere to edit it
      from. Not in the guide's feature list, which is why the guide pass missed
      it. Both of the other two sources found it independently, which is the
      strongest signal in this register: the videos sell it — *"assign your
      favourite tools and functions to any key on your keyboard"*
      (`k9ryjylFA9c`, JAN-784) — and the forum's t707 has a user who lost *"my
      keyboard shortcuts and toolbar modifications"* resetting X8 (JAN-785), so
      X8 had both and both were worth losing sleep over.
- [ ] `A-12` **The chrome does not follow the desktop's font scale.** Several chrome
      fonts are set with `setPixelSize` — 10, 11, 18 and 34 px — which is a
      count of device pixels and ignores the desktop's text size entirely, and
      the only zoom anywhere in the app is the guide viewer's own (Ctrl +/−,
      with a percentage readout). The forum's t758: *"the UI fonts and toolbars
      are microscopic to the point where they are unusable"* on a Win 11
      laptop, with compatibility mode no help. The answer the thread settled on
      was third-party registry tweaks.
- [ ] `A-13` **Reset user settings.** `QSettings` holds the window geometry, the dock
      state, the right-hand pin width and the startup-screen tick, and there is
      no way to clear them from inside the app. The forum's standard first
      answer to *any* broken PhotoPlus is X8's own: hold Ctrl at launch and tick
      *"Also delete local settings files"* (t707, and t744 where it is tried
      three times). A saved layout that will not build is a layout you cannot
      get out of.
- [ ] `A-14` **A grid, and rulers and guides with it.** There is no grid on this
      canvas, no ruler, no guide and no snapping — every `grid` in `paint.py`
      is a NumPy mesh or a Qt layout. The forum's t1183 is a user laying out a
      1920×1080 canvas on a grid with subdivisions and wanting the subdivision
      lines less faint, i.e. two levels past the line this register does not
      have at all.

## B. Opening, Saving and Organizing  (guide ch. 2, p. 9)

- [x] `B-01` Startup Assistant, and it is reachable again afterwards (p. 10) —
      `test_startup_assistant_reachable`
- [x] `B-02` Starting from scratch at a chosen size (p. 12) — `test_starting_from_scratch`
- [x] `B-03` Saving a layered document and getting the stack back — names, opacity and
      blend mode intact (p. 18) — `test_project_roundtrip_preserves_the_stack`
- [x] `B-04` Placing an image into an open document, as its own layer (p. 19) —
      `test_placing_an_image_adds_a_layer`
- [x] `B-05` An asset library to open from — `test_open_from_library`
- [x] `B-06` Merge several photos to a panorama, and several exposures to HDR —
      `test_merge_to_panorama_and_hdr_offered`
- [x] `B-07` `.spp` is matched case-insensitively, so Jan's own `passports.Spp`
      is visible to the file filter — `test_spp_suffixes_are_matched_case_insensitively`
- [x] `B-08` A pre-X3 `.Spp` opens, layer by layer, at canvas size —
      `test_spp_reader_reads_a_pre_x3_serif_document`
- [x] `B-09` **An X8-era `.spp` opens, layer by layer** — the target version's own
      container, which is a ZIP of SerifXML parts with its pixels in JPEG XR and
      shares nothing with the pre-X3 one but the extension. Measured over all
      **45** `.spp`/`.Spp` files on this machine: **3 opened** before JAN-786
      and **43 do now**. The two that do not are a damaged compound file and a
      SerifXML container with no `document.xml`, both declined by name below.
      The reader is `serif/photoplus.py` in `serif-linux` —
      `test_spp_reader_opens_an_x8_serif_asset`
- [x] `B-10` The imported stack *is* the document, held against PhotoPlus itself. An
      X3-or-later `.spp` carries `flattened.png`, Serif's own render of the whole
      document at its own pixel size, so this is measured rather than inspected:
      read in and composited by this app's own compositor, **all 40** of Serif's
      shipped assets score a median **+0.9999** against it, 36 of them at +0.99
      or better and 21 at +0.9999 or better. The four below +0.99 each carry a
      drop shadow this import reports and does not apply, and nothing else —
      `test_spp_stack_matches_serifs_own_flattened_render`
- [x] `B-11` Layer offsets, visibility, opacity, blend modes and masks all arrive from
      the document rather than being defaulted. All fifteen of Serif's blend
      spellings map to this app's own; Dissolve is the one with no equivalent
      and arrives Normal saying so —
      `test_spp_stack_matches_serifs_own_flattened_render`,
      `test_spp_layer_lands_at_its_stored_offset`
- [x] `B-12` A container that still cannot be read is declined by name, saying what is
      wrong and what to do instead, rather than opening an empty window —
      `test_spp_reader_declines_a_container_it_cannot_read_by_name`
- [ ] `B-13` Adjustment layers and layer effects inside an X3-or-later `.spp`. Both are
      read and both keep their slot in the stack, so the numbering is the
      document's, but neither is *applied*: 2 of the 40 Serif-shipped assets
      carry a `CAdjustmentLayer` and 30 layers across them carry a `DropShadow`.
      Each says what it is rather than arriving blank. It is also where what is
      left of the residual against Serif's own render lives: 16 of the 40 assets
      carry a drop shadow, most of them score +0.99 or better anyway, and all
      four that do not are among those 16.
- [ ] `B-14` Blend Ranges read from an X3-or-later `.spp`. The app has blend-if
      (`apply_blend_ranges`) and the container carries a `<BlendRanges>` block on
      every layer; they are not yet joined up.
- [ ] `B-15` `.psp` / `.pspimage` import (184 + 45 files in `~/psp-archive`). A
      different product and a different reader — PaintShop Pro, via
      `paintshop-pro-linux` — and a separate line on purpose, because the card
      calls that archive "Jan's own images as the corpus" and it is not Serif's
      format.
- [ ] `B-16` Getting images from TWAIN/WIA devices (p. 17). Windows-only interfaces;
      the Linux equivalent is SANE. Declined as written, open as *scanner
      acquisition*.
- [ ] `B-17` Using plugins (p. 19) — Photoshop-plugin hosting. No counterpart. X8's own
      new-features page goes further than the chapter does and promises *16
      Bits/Channel* Photoshop-compatible plugin support; X3's promo sells plugin
      compatibility as a headline (`LSFf1uYgNbc`).
- [ ] `B-18` Organizing photos (p. 20). PhotoPlus's own answer here is to point at
      PhotoStack, and since JAN-793 (19 Dec 2026) PhotoStack is a mode of this
      application rather than another product — so this box no longer closes by
      naming a second program. **It closes when section L's chapter 2–5 lines
      do**: *Importing photos* and *Adding and watching folders*; the fourteen
      chapter 3 lines from *Managing folders* through *Viewing and adding
      metadata*; chapter 4's three mapping lines; and chapter 5's five filters.
      Chapters 6 and 7 are mostly this app already and are ticked there.
      **What is left of that list as of JAN-864**: nothing. `L-04`'s import
      dialog was the last of it, so every chapter 2–5 line of section **L** is
      ticked and the condition above is met. This box is still open because
      nothing in this file holds *it* up — what closes it is forty boxes in
      another section, and a tick here citing one case picked out of them would
      be the kind of gesture this register exists to refuse. Read section **L**.
      Four videos are whole tours of the Organizer — `Rp5EKBxPhYo` and
      `7k7gtFFyXNI` are one script uploaded twice, `9e1OF3bZ0mE` and
      `Po8aoLaLEk8` are promos — and three more name it in passing
      (`A0FBv46J1v0`, `aPFQvDvBZfc`, `W7I4C8GqOZs`). They describe the sibling
      application, not this one, so they sharpen this box rather than add
      boxes: smart albums, image stacks, auto-reorientation on import, an
      editable date-taken for scans, and drag-and-drop ratings and tags.
- [ ] `B-19` **Animations.** X8's New Image dialog carries an Animation checkbox, and
      an animation opens in its own window (guide pp. 11–13); both the X6 and
      the X5-era workspace tours open the startup wizard on "new animation"
      (`2jiutzJSKvw`, `5ON9j4MmypQ`). `paint.py` has no frame document and no
      animated export — the one `QVariantAnimation` in it animates the
      *interface*, not a picture.
- [ ] `B-20` **Batch processing a folder of files**: resize, convert and rename a whole
      set in one pass. None: the word `batch` occurs once in `paint.py`, in a
      comment about brush dabs, and every adjustment, filter and resize in
      **D**–**F** applies to the open document and nothing else. Rule 2 carries
      it — three promos across X3–X5 name it (`A0FBv46J1v0`, `aPFQvDvBZfc`,
      `LSFf1uYgNbc`, JAN-784) and the extracted guide text does not — and the
      forum pins that it shipped and was used in anger: t861 is a user
      batch-resizing scans off an Epson V850 and hitting *"The parameter is
      incorrect"*, whose workaround — open, save, close, once per file, before
      the batch will take them — is only a workaround because the batch itself
      exists to be rescued (JAN-785).

## C. Layers, Masks and Blending  (guide ch. 3, p. 21)

- [x] `C-01` Add and delete a layer (p. 22) — `test_add_and_delete_a_layer`
- [x] `C-02` Duplicate a layer — `test_duplicate_a_layer`
- [x] `C-03` Reorder a layer in the stack (p. 24) — `test_reorder_a_layer`
- [x] `C-04` Merge down (p. 25) — `test_merge_down_collapses_two_into_one`
- [x] `C-05` Layer opacity, honoured in the composite and not merely stored (p. 26) —
      `test_opacity_is_honoured_in_the_composite`
- [x] `C-06` Layer visibility — `test_hidden_layer_leaves_the_composite_alone`
- [x] `C-07` Add a mask, and apply it to the pixels (p. 28) — `test_add_a_mask_and_apply_it`
- [x] `C-08` A mask from the current selection (p. 29) — `test_mask_from_selection`
- [x] `C-09` A black mask hides the layer, i.e. masks are composited —
      `test_a_black_mask_hides_the_layer`
- [x] `C-10` The guide's blend-mode set, de-duplicated (p. 30) —
      `test_blend_mode_count_covers_the_guide`
- [x] `C-11` Multiply darkens and Screen lightens, through the real compositor —
      `test_multiply_darkens_and_screen_lightens`
- [x] `C-12` The four non-separable modes (hue, saturation, colour, luminosity)
      transfer luma per the W3C rule, rather than blending channel-wise —
      `test_non_separable_blends_respect_luminosity`
- [x] `C-13` X8's two added modes are present *and* arithmetically right: Linear Burn
      darkens through `blend_arrays` rather than merely appearing in the list —
      `test_x8_linear_burn_and_linear_light`
- [x] `C-14` Layer groups, composited as a unit — `test_layer_groups`
- [x] `C-15` Every case in `test_parity.py` is cited by some box here, and every case
      cited here exists — checked both ways round rather than asserted —
      `test_every_case_is_cited_and_every_citation_exists`
- [x] `C-16` Layer offsets: an imported layer smaller than the canvas is placed where
      the document put it, not at the top-left. Negative offsets included —
      Serif's own assets run to (-976, -1025) —
      `test_spp_layer_lands_at_its_stored_offset`
- [ ] `C-17` Layer offsets out of a **pre-X3** `.Spp`. The X3-or-later container keeps
      the offset in each layer's `Transform` and that is read; no field in
      `CLayer::Serialize` has been identified as one, and Jan's single pre-X3
      document is one full-canvas layer, so nothing in that tier could catch a
      wrong answer. Such a layer is still placed at the top-left and
      `spp_document` still says so as a note.
- [ ] `C-18` **Clip to Layer Below.** Right-click an adjustment layer and the
      adjustment stops affecting the whole composite and affects only the one
      layer beneath it (`mE8b6UqWcIQ`). It is datable: `sZ1H8nLu-sU` is a video
      *about working around its absence in X4*, so it arrived in X5 and X8 has
      had it for three releases. `clip_to` appears nowhere in `paint.py`. This
      is the mechanism the second open box in **D** is missing.
- [ ] `C-19` Reveal All / Hide All as mask commands — Layers ▸ Mask ▸ Add ▸ Hide All,
      then paint white to let the layer through (`S8U00gKD4Yc`, `lT2MEI0iw70`) —
      and the rule three videos state outright, that an adjustment layer arrives
      with a reveal-all mask already on it (`hMbp4JOfTFk`, `l3t2PS2x9D0`,
      `JGQ38Vv1hlM`). Masks here are added blank or from a selection; there is
      no all-black or all-white command and no mask by default.
- [ ] `C-20` **A layer's pixels cannot be moved at all, and this is the biggest thing
      the forum found.** There is no Move tool among the rail's 26, and
      `build_transform` — the whole of Free Transform's matrix — takes a scale,
      an angle and a skew and **no translation**, so its nine handles can make a
      layer any size and any angle at any shear and cannot shift it one pixel
      sideways. The guide pass recorded the symptom one level down — the layer
      *offset* box, which JAN-786 has since ticked for X3-or-later documents —
      and missed the cause: being able to *read* a stored offset is not being
      able to change one. Three forum topics describe a
      workflow that needs it and stops dead here: t453 (*"Use the Move tool to
      reposition the new layer as required"* — two A4 photos side by side on
      A3), t630 (*"Paste this onto the larger image, suitably positioned and
      sized"*), t811 (*"The new Layer can be moved to wherever you want it"*).
- [ ] `C-21` **The clipboard.** The Edit menu holds Undo and Redo and nothing else —
      no Cut, no Copy, no Paste, no Paste as New Layer — and `paint.py` never
      touches `QApplication.clipboard()`. The app's own hover text says
      otherwise: `CONTROL_HINTS['edit']` reads *"Undo, the clipboard, and the
      current selection"*, so this is a promise on screen with nothing behind
      it, which is the JAN-727 fault as much as a missing feature. The same
      three topics as the box above reach for Ctrl+C and Ctrl+L by name, and
      t811's whole thread is two helpers talking a user through a copy/paste
      that cannot be performed here.
- [ ] `C-22` **A selection from a layer's own transparency.** Ctrl-clicking a layer
      thumbnail to get a selection of its opaque pixels — the first thing
      t242's helper reaches for, and the quickest route to the register's
      already-ticked mask-from-selection. The Magic Wand gets there on a flat
      shape, which is the other half of the same answer, so t242's workflow does
      complete; what is missing is the exact one-click route and the only one
      that is reliable on an anti-aliased edge.
- [ ] `C-23` **Disabling a mask without deleting it, and the mask/layer link.** A
      mask can be added, edited, applied and deleted; it cannot be switched off
      and left in place, and nothing links it to the layer's position (there
      being no position — see above). t272's author fixed his export by
      shift-clicking one of *"three icons: a white box with overlapping circle
      and square, a chain link, and a plain white box"* and then asked what he
      had disabled. All three are missing here.

## D. Making Image Adjustments  (guide ch. 4, p. 31)

- [x] `D-01` The Adjust menu carries the guide's own list (p. 32) —
      `test_adjust_menu_carries_the_guide_list`
- [x] `D-02` Greyscale — `test_greyscale_flattens_the_channels`
- [x] `D-03` Invert, and it is its own inverse — `test_invert_is_its_own_inverse`
- [x] `D-04` Sepia — `test_sepia_warms_a_grey`
- [x] `D-05` Brightness — `test_brightness_lightens`
- [x] `D-06` Contrast — `test_contrast_pushes_the_ends_apart`
- [x] `D-07` Levels: black point clips the dark end (p. 33) —
      `test_levels_clips_the_black_point`
- [x] `D-08` Levels: gamma lifts the midtones — `test_levels_gamma_lifts_the_midtones`
- [x] `D-09` Curves: an identity LUT is a true no-op — `test_curves_identity_changes_nothing`
- [x] `D-10` Curves: an inverting LUT inverts — `test_curves_inversion_lut_inverts`
- [x] `D-11` Hue shift — `test_hue_shift_moves_the_hue`
- [x] `D-12` Saturation — `test_saturation_to_zero_is_grey`
- [x] `D-13` Vibrance, and it spares the already-saturated — which is the whole
      difference from Saturation and the reason X8 ships both —
      `test_vibrance_spares_the_already_saturated`
- [x] `D-14` Threshold — `test_threshold_is_two_valued`
- [x] `D-15` Posterize — `test_posterize_reduces_the_level_count`
- [x] `D-16` Colour temperature, both directions — `test_colour_temperature_warms_and_cools`
- [x] `D-17` Colour balance — `test_colour_balance_moves_one_axis`
- [x] `D-18` Channel mixer, full 3×3 (p. 34) — `test_channel_mixer_swaps_channels`
- [x] `D-19` Channel mixer's monochrome mode — `test_channel_mixer_mono_flattens_the_channels`
- [x] `D-20` Shadow / Highlight — `test_shadow_highlight_lifts_the_shadows`
- [x] `D-21` Selective Colour, by CMYK percentages per colour family —
      `test_selective_colour_nudges_one_family`
- [x] `D-22` Gradient Map — `test_gradient_map_recolours_by_luminance`
- [x] `D-23` Auto Contrast and Equalize — `test_auto_contrast_and_equalize_run`
- [x] `D-24` Adjustment layers are non-destructive: the pixels underneath do not
      change, only the composite does (p. 35) —
      `test_adjustment_layers_are_non_destructive`
- [x] `D-25` Every adjustment-layer type in the submenu builds a working adjustment —
      `test_every_adjustment_layer_type_builds_a_callable`
- [x] `D-26` PhotoFix studio (p. 43) — `test_photofix_studio_runs_a_pass`
- [x] `D-27` PhotoFix Auto proposes settings — `test_photofix_auto_proposes_settings`
- [x] `D-28` Lens correction keeps the frame (p. 41) — `test_lens_correction_keeps_the_frame`
- [x] `D-29` Lens correction's vignette darkens the corners —
      `test_lens_correction_vignette_darkens_the_corners`
- [x] `D-30` Lens Correction Studio is reachable — `test_lens_correction_studio_reachable`
- [x] `D-31` Adjustment layers restricted by a mask: the adjustment reaches only where
      the mask reveals, and the layers below are still untouched —
      `test_an_adjustment_layer_mask_restricts_it_to_the_masked_area`
- [x] `D-32` …through the Layers panel's own Add Mask, with the brush redirected to the
      mask — `test_an_adjustment_layer_takes_a_mask_from_the_layers_panel`
- [x] `D-33` …or from the selection —
      `test_an_adjustment_layer_mask_from_a_selection_follows_the_selection`
- [x] `D-34` A partial (feathered) mask gives a partial adjustment, not an on/off one —
      `test_a_partial_adjustment_layer_mask_gives_a_partial_adjustment`
- [ ] `D-35` **Makeover Studio** — a guided retouch studio that sequences whiten
      teeth, remove blemishes, dark circles, smooth skin and suntan, with a
      "show me how" for each and a "do this for me" that carries the step out.
      X8's own promo names it beside Surface Blur and the Clone tool
      (`2WC0JceVHho`) and five videos demonstrate it (`dnfzNSA44PE`,
      `bw5J8xusBTo`, `OTq_7HTTXI4`, `cdCRMYZxIM4`, `W7I4C8GqOZs`). The
      individual retouches are ticked in **G** and **K**; the studio that
      sequences them is absent. Carried by rule 2 — but note that the witness
      is the X8 video, which makes this the one rule-2 line with target-version
      evidence behind it.
- [ ] `D-36` PhotoFix's own masking: a mask brush with Select and Protect modes and a
      green overlay (`V1PHl6wOydc`), and the gradient masks X7 added to fade an
      adjustment into the photo (`oj_VRbfU7Wg`). The studio is ticked above;
      limiting what it touches is not in it.
- [ ] `D-37` Two X8 mechanisms for aiming an adjustment that are *not* the mask above,
      and both stay open in **C**: the reveal-all mask every adjustment layer is
      created with, and Clip to Layer Below. Masking works; arriving already
      masked, and restricting to exactly one layer rather than the composite
      below, do not.

### Adjusting raw images  (guide ch. 4, p. 38)

The largest gap in chapter 4 when the guide pass wrote it, and the clearest
statement of intent in the whole video set with it: four promos sell the Raw
Studio as the professional case (`A0FBv46J1v0`, `aPFQvDvBZfc`, `k9ryjylFA9c`,
`6PKZkKTci4A`) and a working photographer names opening Hasselblad 3F-as-DNG
and Canon raw directly as why he uses it (`xJfYotsghSE`, JAN-784). JAN-789
closed it.

- [x] `D-38` A camera raw file decodes to a picture, and the colour filter array is
      read off the file — `test_a_raw_file_decodes_to_a_picture`
- [x] `D-39` The guide's extensions route to the raw path, and `.png`/`.jpg`/`.spp` do
      not — `test_the_open_path_recognises_the_raw_extensions`
- [x] `D-40` Opening one builds a real document, under `.dng`, `.cr2` and `.nef` alike
      — `test_opening_a_raw_file_builds_a_document`
- [x] `D-41` What Import Raw was set to is what ends up in the document —
      `test_the_import_raw_settings_and_not_qts_defaults_are_what_open`
- [x] `D-42` Import Raw is on the File menu — `test_import_raw_is_on_the_file_menu`
- [x] `D-43` The dialog develops a preview, reads a histogram off it, and reports the
      size, the sensor and the clipping —
      `test_the_import_raw_dialog_builds_over_a_raw_file`
- [x] `D-44` All five of the guide's filters have a box, each enables and collapses on
      its own, and the boxes are what the decoder is told (p. 40) —
      `test_every_import_raw_filter_is_in_the_dialog_and_reaches_the_decoder`
- [x] `D-45` An enabled filter left alone is not the same as a disabled one, which is
      what a per-filter Enable means —
      `test_a_disabled_filter_is_not_an_identity_filter`
- [x] `D-46` White balance moves the colour cast, and the as-shot multipliers come off
      the file — `test_white_balance_moves_the_colour_cast`
- [x] `D-47` As shot, Auto and Daylight are three different white balances —
      `test_the_white_balance_sources_are_not_all_the_same_develop`
- [x] `D-48` Lighting's exposure runs in stops — `test_raw_exposure_runs_in_stops`
- [x] `D-49` The guide's levels preprocessing (p. 39) is on by default and lifts an
      underexposed shot — `test_raw_auto_levelling_is_the_guides_preprocessing`
- [x] `D-50` Highlight recovery recovers a blown highlight —
      `test_highlight_recovery_changes_the_blown_corner`
- [x] `D-51` The histogram reports highlight clipping as a figure, which is what the
      guide asks it for — `test_the_histogram_reports_highlight_clipping`
- [x] `D-52` Noise reduction, before demosaic where the noise is —
      `test_raw_noise_reduction_changes_the_pixels`
- [x] `D-53` Chromatic aberration removal —
      `test_raw_chromatic_aberration_rescales_the_outer_channels`
- [x] `D-54` Output Format ▸ Bit Depth, 16 by default and 8 on request (p. 40) —
      `test_the_output_bit_depth_is_honoured`
- [x] `D-55` Output Format ▸ Colour Space: sRGB, AdobeRGB, ProPhoto and WideGamut are
      four different develops — `test_the_output_colour_space_is_honoured`
- [x] `D-56` With no decoder installed the file still opens, marked undeveloped, and
      the message names what to install —
      `test_without_a_decoder_the_raw_file_still_opens_undeveloped`
- [ ] `D-57` **A 16-bits/channel document *from a raw file*.** The guide (p. 39) says
      opening a 16-bit raw automatically adopts a 16-bits/channel colour mode.
      The develop runs at 16 bits and the histogram and the clipping figure are
      read off that, and the document is still brought down to 8 and says so.
      **Re-stated now that JAN-788 has landed:** this box used to read "every
      `Layer.img` here is 8-bit", and that is no longer true — a 16-bit *file*
      opens as a 16-bit document, and the compositor blends at depth. What is
      left is the one funnel between them: `open_raw_path` hands the develop to
      `canvas.load(pil2q(pil))`, and `pil2q` ends in
      `convertToFormat(Format_ARGB32)`, which is 8-bit by construction. So this
      is no longer a missing mode waiting on another card; it is two finished
      halves not yet joined, and the join is the whole of it.
- [ ] `D-58` **Import Raw's multi-file queue.** The guide (p. 39) loads the next raw
      file automatically until all are loaded. PAINTcanvas holds one document at
      a time, so what a second one means here is a decision, not an omission, and
      it is not taken in this pass.
- [ ] `D-59` **Drag and drop a raw file onto the window** (p. 39). The app accepts no
      drops of any kind, raw or otherwise, so this is not a raw gap. Offscreen
      cannot answer it either.

**What the old box got wrong, recorded because this register's whole claim is
that it does not do this.** The box read *"No raw support of any kind: no raw
decoder, no `.dng`/`.cr2`/`.nef` path, no raw dialog."* The first and third were
true. The second was not: Qt reads camera raw on this machine, via KDE's
kimageformats and its LibRaw-backed `kimg_raw.so`, which registers `dng`, `cr2`,
`nef`, `arw`, `raf`, `orf` and twenty more. `QImage('shot.dng')` came back with
a picture before any of this was written, and PAINTcanvas at `main` opened one —
measured, not reasoned. What it could not do was *adjust* it, which is the whole
of the guide's section. The sibling box, *"the layer takes a mask, but the
adjustment applies to the whole composite below it"*, was simply wrong:
`_apply_adjust_layer` has gated the adjustment on `opacity * mask/255` per pixel
since adjustment layers were built. Both boxes were written by reading the code
rather than running it. That is the failure this file is written to prevent, and
it got into the file itself on day one.

## E. Adding Image Effects  (guide ch. 5, p. 47)

- [x] `E-01` The Filter menu carries the guide's list — `test_filter_menu_carries_the_guide_list`
- [x] `E-02` Gaussian blur actually softens an edge — `test_gaussian_blur_softens_an_edge`
- [x] `E-03` Unsharp mask — `test_unsharp_mask_keeps_the_size`
- [x] `E-04` Median / Despeckle removes a hot pixel — `test_median_removes_a_single_hot_pixel`
- [x] `E-05` Find Edges marks the edge and leaves the flat alone —
      `test_find_edges_marks_the_edge_and_not_the_flat`
- [x] `E-06` Surface Blur is edge-preserving — it moves a pixel at a hard edge *less*
      than a Gaussian of the same radius, which is the only thing that
      distinguishes the two — `test_surface_blur_is_edge_preserving`
- [x] `E-07` Add Noise, monochrome — `test_add_noise_mono_is_monochrome`
- [x] `E-08` Add Noise, colour — `test_add_noise_colour_is_not_monochrome`
- [x] `E-09` Filter Gallery (p. 53) — `test_filter_gallery_reachable`
- [x] `E-10` All eight 2D layer effects render (p. 56) — `test_2d_layer_effects_all_eight_render`
- [x] `E-11` Bevels & edges, Distort and Textures effect groups —
      `test_effects_menu_has_bevels_distort_and_textures`
- [x] `E-12` A Warp Studio counterpart — Liquify Studio (p. 59) —
      `test_warp_studio_counterpart_is_reachable`
- [x] `E-13` Lens flare — `test_lens_flare_adds_light`
- [x] `E-14` Defringe / matting keeps the frame — `test_defringe_matting_keeps_the_frame`
- [x] `E-15` **Filter layers (p. 48)**, under Layer ▸ Add Filter Layer —
      `test_filter_layer_menu_offers_the_guide_filters`
- [x] `E-16` …and they are non-destructive: the filter is in the stack, so the pixels
      underneath are untouched and only the composite is filtered —
      `test_filter_layers_are_non_destructive`
- [x] `E-17` …and they stay re-editable: drop the radius on a filter layer already in
      the stack and the composite follows, with no second application and no
      undo — `test_filter_layer_is_re_editable_after_the_fact`
- [x] `E-18` Every filter-layer type resolves to a working filter, not merely to
      something callable — `test_every_filter_layer_type_builds_a_working_filter`
- [x] `E-19` A filter layer survives a `.pcanvas` round trip, because re-editable only
      until the file closes is not re-editable —
      `test_filter_layer_survives_a_project_round_trip`
- [x] `E-20` **3D layer effects (p. 58)**, under Effects ▸ 3D Layer Effects —
      `test_3d_layer_effects_are_reachable`
- [x] `E-21` Bump Map takes its height from the layer's own luminance, so a tonal ramp
      comes back with relief and a flat layer has no height field at all —
      `test_3d_bump_map_lights_the_layers_own_luminance`
- [x] `E-22` Pattern Map is the other height source, and the difference is exactly
      that it reliefs a layer holding no variation of its own; every pattern in
      the gallery does — `test_3d_pattern_map_reliefs_a_flat_layer`
- [x] `E-23` The 3D lighting model on its own: move the light to the opposite bearing
      and the render changes, and at depth 0 there is no surface so the same two
      bearings render identically — `test_3d_lighting_model_answers_to_the_light`
- [x] `E-24` **Effects as re-editable layer *properties*** rather than one-shot
      applications: the effect sits on the layer, the layer's own pixels are
      never written, and switching it off returns the composite to the plain
      layer — which is the test the Effects menu's destructive dialogs cannot
      pass — `test_layer_effects_are_re_editable_properties`
- [x] `E-25` …with a stack editor that adds, reorders, switches off and retunes each
      of the ten kinds, and whose Cancel takes a just-added effect back off —
      `test_layer_effect_stack_editor_opens_every_kind`
- [x] `E-26` …and selecting the other effect in the stack shows its controls and only
      its controls —
      `test_layer_effect_editor_shows_only_the_selected_effects_rows`
- [x] `E-27` …and the stack round-trips through a project, order, params and off-flag
      alike, while an effect-free layer grows no `effects` key —
      `test_layer_effect_stack_round_trips_through_a_project`
- [x] `E-28` …and bakes down on a merge, because the effects belong to that layer's
      own pixels — `test_layer_effects_bake_down_on_merge`
- [ ] `E-29` A Layer Effects *library*: a tab of saved effect combinations in user
      categories, with "add the current layer's effects" to put a new one into
      it and a click to apply one (`AgC_GA6Kt1A`). The eight 2D effects are
      ticked above; there is nowhere to save a combination of them by name.
- [ ] `E-30` A Spherize / polar-coordinate distort. Effects ▸ Distort holds Motion
      Trail, Twirl, Depth of Field and Liquify Studio; a sphere is the one
      classic warp of the set that is absent. The forum's t655 wants a sphere
      montage, had notes for doing it in PhotoPlus and lost them, and the
      thread's only answer is a Photoshop video. Liquify can be driven there by
      hand, which is why this is small.
- [ ] `E-31` **How a filter layer presents itself**, which is the part of the
      most-demonstrated feature in the video set that the mechanism above does
      not cover. Ten of the 88 say "filter layer" in so many words
      (`ycdIFAO5UHQ`, `t1dDZxXi5qY`, `3S7QzLsfJik`, `pmsJbKEOZRk`,
      `cYlBBivp7d4`, `AFcY1ttgePY`, `Oe89gINXDLY`, `1chQvByhyr4`,
      `7RmDhfZg92s`, `k9ryjylFA9c`), as does `lT2MEI0iw70` among the nine, and
      between them they document more shape than JAN-790 built. Ticked by it:
      the layer in the stack, double-click to re-edit, several filters stacked
      each with its own enable box and properties, and the layer's opacity
      dialling the effect back. **Measured as still absent:** the filter
      *group* the layer lands in and the badge drawn on it — `grep` finds no
      filter group and no row badge in `paint.py` — and the "Replace selected"
      checkbox you clear to stack rather than swap, which does not occur at
      all. PhotoFix is the same route again and also still one-shot
      (`V1PHl6wOydc`). Kept rather than dropped with the box it came from,
      because the mechanism landing is not the presentation landing (JAN-784,
      JAN-790).

## F. Manipulating Images  (guide ch. 6, p. 61)

- [x] `F-01` Select all and deselect (p. 62) — `test_select_all_and_deselect`
- [x] `F-02` Invert a selection, and a full selection inverts to nothing (p. 64) —
      `test_invert_a_selection`
- [x] `F-03` Grow and shrink a selection — `test_grow_and_shrink_a_selection`
- [x] `F-04` Feather a selection — `test_feather_a_selection`
- [x] `F-05` Magic wand selects by colour, and does not leak past the boundary
      (p. 63) — `test_magic_wand_selects_by_colour`
- [x] `F-06` Resize image (p. 65) — `test_resize_image_changes_the_document`
- [x] `F-07` Canvas size is not image size: growing the page does not rescale the
      picture — `test_canvas_size_is_not_image_size`
- [x] `F-08` Smart enlarge — `test_smart_enlarge_upscales`
- [x] `F-09` Rotate 90°, axes swapped (p. 76) — `test_rotate_ninety_swaps_the_axes`
- [x] `F-10` Rotate 180°, axes kept — `test_rotate_one_eighty_keeps_the_axes`
- [x] `F-11` Flip horizontally, pixels actually mirrored —
      `test_flip_horizontal_mirrors_the_pixels`
- [x] `F-12` Crop to selection (p. 69) — `test_crop_to_selection_shrinks_the_document`
- [x] `F-13` Trim a transparent border (p. 75) — `test_trim_removes_a_transparent_border`
- [x] `F-14` Straighten (p. 68) — `test_straighten_runs`
- [x] `F-15` Cutout Studio reachable (p. 77) — `test_cutout_studio_reachable`
- [x] `F-16` Cutout erases the background to transparency and spares the subject —
      `test_cutout_erases_to_transparency`
- [x] `F-17` Smart Mask — `test_smart_mask_reachable`
- [x] `F-18` Undo restores the pixels — `test_undo_restores_the_pixels`
- [x] `F-19` Redo puts them back — `test_redo_puts_it_back`
- [x] `F-20` An adjustment stays inside the selection and does not leak outside it —
      the guide's rule throughout chapter 4 —
      `test_an_adjustment_stays_inside_the_selection`
- [x] `F-21` A named crop *definition* with a stored aspect and output size (guide
      p. 71, and one of X8's new features) —
      `test_a_crop_definition_constrains_the_drag_to_a_stored_aspect`. X8's promo
      is specific about what the re-engineered crop does — live feedback as the
      area moves, and cropping to *specific pixel sizes and aspect ratios*
      (`2WC0JceVHho`) — and the older tutorials show the preset list it comes
      from: 7×5 (`2jiutzJSKvw`), 8×10 chosen to match a picture frame
      (`_bD1BIZMqkQ`), a print-size drop-down in Quick Fix Studio (`F-kXQJumhas`)
      and an aspect-ratio list inside PhotoFix (`Oe89gINXDLY`, `KwoXqa0NAmc`).
      `CROP_DEFINITIONS` is that list and the drop-down on the crop tool's bar is
      where it is chosen; Freeform is first and is the default, so the tool still
      opens on a free drag. The reshape used by both the handles and the typed W/H
      is the largest box of the right shape that *fits inside* the dragged one, so
      one of the two edges always keeps the length the drag gave it — which is
      what lets a 7:5 come out exactly 7:5 instead of within a pixel of it. The
      *named* half is the user's own: Save definition… stores the box on screen
      under a name with its reduced aspect and its pixel size, and it is back in
      the list afterwards. A print definition stores no output size and therefore
      resamples nothing, which matters — a 7×5 is a 7×5 at whatever size the photo
      can afford (JAN-792).
- [ ] `F-22` **Non-destructive crop**: re-cropping reveals the area the first crop
      discarded. X6 shipped it as a headline — "click Reveal All and perform
      your crop again", even after several later edits (`ITtAIRbyyQk`,
      `6PKZkKTci4A`) — `8Opq6ubxZaQ` shows it *on by default* with a
      "destructive" checkbox to turn it off, and X8 re-engineered the tool
      around it (`2WC0JceVHho`). Crop here throws the pixels away.
- [x] `F-23` Straightening against a drawn reference line rather than a typed angle
      (p. 68) — `test_straighten_against_a_drawn_reference_line`. The guide draws
      the line, and so do `ycdIFAO5UHQ`, `V1PHl6wOydc`, `KwoXqa0NAmc`,
      `F-kXQJumhas` and — inside Lens Correction — `gz8jkgv_uVk`. Where a typed
      angle appears at all it is offered *beside* the line, not instead of it, so
      `straighten(angle)` and Image ▸ Straighten… both stay and the line is a
      tool on the rail with Image ▸ Straighten to a Reference Line beside the
      dialog. `Canvas.straighten_angle` is the reading and is where the sign
      errors would live: the same line dragged backwards gives the same answer
      rather than turning the picture upside down, and 'auto' reads the line as a
      horizon or an upright from whichever it is already nearer, which is what
      lets one gesture serve a horizon and a door frame. The case drags along a
      band it has tilted on purpose and measures the band level again afterwards
      — by opacity as well as darkness, because rotating inside the old frame
      leaves transparent corners and a plain `value()` reads those as black
      (JAN-792).

## G. Painting, Drawing and Text  (guide ch. 7, p. 79)

- [x] `G-01` Brush and eraser (pp. 80–81) — `test_brush_and_eraser_are_tools`
- [x] `G-02` A brush stroke puts paint on the layer — `test_a_brush_stroke_puts_paint_on_the_layer`
- [x] `G-03` An eraser stroke takes it off — **on a standard layer, to transparency**
      (p. 83, "On other layers, they expose transparency") —
      `test_an_eraser_stroke_takes_paint_off`. This box used to read just "an
      eraser stroke takes it off", and its case built a one-layer document whose
      layer was *named* `'Background'` while being an ordinary one. Nothing in
      `paint.py` read that name, so the case was always testing standard-layer
      behaviour correctly and the label was the only thing wrong; now that this
      app has X8's real Background layer (**H** below, and
      [`BACKGROUND-LAYER.md`](BACKGROUND-LAYER.md)) the sentence p. 83 actually
      writes is a conditional, and one box cannot hold a conditional. So it is
      two boxes, one per branch, with the assertion unchanged.
- [x] `G-04` Flood fill (p. 84) — `test_flood_fill_fills_a_region`
- [x] `G-05` Flood fill respects a boundary and does not escape it —
      `test_flood_fill_respects_a_boundary`
- [x] `G-06` Gradient fill — `test_gradient_fill_is_a_gradient`
- [x] `G-07` Line, rectangle and ellipse tools (p. 89) — `test_shape_tools_cover_the_guide`
- [x] `G-08` Clone tool, with a Ctrl-click source (p. 88) — `test_clone_tool_present`
- [x] `G-09` Text stays text: a text layer can be re-edited after the fact (p. 95) —
      `test_text_layer_stays_editable`
- [x] `G-10` And it renders ink rather than an empty layer — `test_text_renders_ink`
- [x] `G-11` The retouch set: dodge, burn, heal, sponge, red-eye —
      `test_retouch_tools_cover_the_guide`
- [x] `G-12` Red-eye removal takes the red out — `test_red_eye_takes_the_red_out`
- [x] `G-13` **Editable vector shapes (p. 89).** A QuickShape lands on a shape layer
      that keeps its spec and re-renders, exactly as the text layer does —
      `test_a_quickshape_lands_on_an_editable_shape_layer`
- [x] `G-14` The Node Edit Tool is picked for you once a shape is drawn (p. 91), and
      dragging the top control handle right morphs the pentagon to a hexagon,
      heptagon, octagon (p. 92) — `test_dragging_a_node_handle_morphs_the_shape`
- [x] `G-15` "The rectangle has just one control, the polygon has two" (p. 91); an
      ellipse has no intelligent property and gets none —
      `test_a_rectangle_has_one_control_and_an_ellipse_none`
- [x] `G-16` Several shapes on one shape layer, meeting as New / Add / Subtract /
      Intersect / Exclude (p. 90) — `test_shapes_combine_on_one_shape_layer`
- [x] `G-17` The three destinations on the context bar — Shape Layer, Paths, Fill
      Bitmaps (p. 89) — `test_a_shape_can_be_drawn_as_a_path_or_as_a_bitmap`
- [x] `G-18` A shape layer's nodes survive being saved and reopened —
      `test_a_shape_layer_survives_a_project_roundtrip`
- [x] `G-19` Rasterize a shape or text layer to a standard one (p. 96), keeping the
      pixels and dropping the nodes —
      `test_rasterizing_keeps_the_pixels_and_drops_the_nodes`
- [x] `G-20` **A brush library (p. 80)**, grouped into categories, every preset
      complete, and the number in each name is the diameter —
      `test_the_brush_library_is_grouped_and_fully_specified`
- [x] `G-21` Picking one out of the gallery loads it into the canvas —
      `test_picking_a_brush_from_the_library_paints_with_it`
- [x] `G-22` "You can also create your own brush from within the tab" (p. 80) —
      `test_a_brush_of_your_own_joins_the_library`
- [x] `G-23` Per-brush **spacing**, and it changes the stroke —
      `test_brush_spacing_changes_the_stroke`
- [x] `G-24` Per-brush **hardness**, from a soft fade to a hard disc —
      `test_brush_hardness_changes_the_edge`
- [x] `G-25` Per-brush **texture** — chalk and spatter leave paper showing where a
      smooth tip is solid — `test_a_textured_tip_leaves_the_paper_showing`
- [x] `G-26` Per-brush **dynamics**: the Controller set to Pressure narrows the stroke
      as the pressure drops (pp. 81, 83) —
      `test_pressure_dynamics_narrow_the_stroke`
- [x] `G-27` "Each sample clearly shows the brush tip and stroke" (p. 80) — the
      gallery row is rendered by the engine that paints —
      `test_a_brush_sample_shows_its_own_tip_and_stroke`
- [ ] `G-28` **Scratch Remover.** The guide's own retouch list is Red Eye, Smudge,
      Blur, Sharpen, Dodge/Burn, Sponge and Scratch Remover (p. 32). Six are
      ticked above or in **K**; this is the seventh, and it is not the clone
      tool — `EfokccVJGdk` is explicit that it takes a source the same way but
      *blends and restores* instead of copying. Four more name it as a headline
      repair tool (`A0FBv46J1v0`, `aPFQvDvBZfc`, `posidZRoDQg`, `W7I4C8GqOZs`).
- [ ] `G-29` **The brush and the eraser show no outline, at any size.** The canvas
      sets `Qt.CrossCursor` once in `__init__` and never changes it, so the
      pointer is the same few pixels of crosshair whether the tool in hand
      paints 1 px wide or 200 — which is the spin box's full range. The forum's
      t507 asks X8 to let him *recolour* the eraser's circle because on some
      images he cannot see where it is; here there is no circle to recolour,
      which makes this a gap one step behind the one he reported.
- [ ] `G-30` **A painting tool on a layer that cannot take paint says nothing.**
      Measured: with a Levels adjustment layer active, a brush stroke writes
      red into that layer's `img`, consumes an undo slot, and changes the
      composite by nothing at all — `add_adjust_layer`'s own docstring calls
      that image a *"placeholder (never drawn)"*, and the compositor skips it.
      Group markers are skipped the same way. No cursor change, no status line,
      no refusal. This is the forum's t447 exactly — *"I try to use the eraser
      tool but the cursor remains as a block"* — including the answer its helper
      gave, which is the behaviour this app owes and does not have: *"I would
      expect the cursor to be a 'Not Allowed' symbol if there's any reason why
      the chosen operation can't currently be performed."* X8's cause was a
      locked layer, which PAINTcanvas does not have; the silence is ours.
- [ ] `G-31` **Tool and text defaults that persist.** Every new text layer starts from
      `mousePressEvent`'s own literals, and the brush size, wand tolerance and
      the rest reset with the process. The forum's t407 is a user building
      twenty-odd movie titles and changing four things — colour, font, size,
      weight — on every one, told by the thread that no, there is no way to set
      them up front. This is cross-cutting: it is item **X-3** in WEBcreator's
      register (*defaults that do not persist*), reported in all five Serif
      apps, so the mechanism belongs to the suite and only the control list is
      this app's. Noted here, owned there.
- [ ] `G-32` **Pressure sensitivity from a graphics tablet (p. 81).** `Canvas` now has
      a `tabletEvent` that reads `QTabletEvent.pressure()`, routes it through
      the brush's Controllers, and treats the pen's rubber end as the eraser —
      and the box above proves the *mapping* from a pressure to a stroke width
      through the real stroke engine. **This box stays open deliberately.**
      Offscreen has no tablet, so no case in `test_parity.py` can say a pen
      reaches that handler: a synthesised `QTabletEvent` would assert that the
      method runs, which is the kind of tick this register exists to refuse.
      **What is outstanding is one hand-check on Jan's machine** — paint with
      the tablet, with a Pen-tablet preset loaded, and watch the stroke taper.
      Until that is done it is code, not parity (JAN-791). The videos say what
      the hand-check should look for: Warp Studio puts it on the context toolbar
      as a "use pen pressure" checkbox (`b2CpvACIS-M`) and a working
      photographer names the tablet as part of his workflow (`xJfYotsghSE`,
      JAN-784).
- [ ] `G-33` Pressure Studio: calibrating the tablet and assigning its keys from
      inside the application (p. 81). Not started.
- [ ] `G-34` The Text Selection Tool (p. 97) — type on the image and get a selection
      marquee in the shape of the glyphs, to fill unusually.
- [ ] `G-35` Edit Fill on a text layer: swap the solid colour for a linear, radial,
      conical or square gradient (p. 96).

**Text on a path and text in a reflowing frame moved to section K, and here is
why.** The register used to carry them here, cited to p. 97. They are not in
this guide. `path` occurs eleven times in `guide.txt` and every one of them is
the *shape* sense — the Shape Layer / Paths / Fill Bitmaps destinations at
p. 89, the `Image ▸ Rotate` submenu's Path entry, and `paths, 89` in the index.
Nothing in chapter 7 puts type on a curve or in a box that re-breaks. Page 97
is "To create a text selection", the Text Selection Tool, which is a different
feature and now has its own open box above. Both behaviours are built and both
are ticked — in **section K**, where beyond-X8 work belongs, because ticking
them here would be reading a PagePlus feature into a PhotoPlus page, which is
the mistake the precedence rule at the top of this file exists to prevent
(JAN-791).

## H. Colour and Greyscale  (guide ch. 8, p. 99)

- [x] `H-01` A colour picker tool (p. 100) — `test_colour_picker_tool`
- [x] `H-02` X8's persistent colour samplers: placed on the image, read out in a tab —
      `test_x8_colour_samplers_persist_and_read_out`
- [x] `H-03` A second click takes a sampler off again, which is the only way to remove
      one — `test_a_second_click_removes_a_sampler`
- [x] `H-04` A histogram, which every Levels and Curves page leans on, and one that can be
      seen: the Luminosity curve is read off the palette, so it is a graph and not an empty
      plate in the light scheme as well as the dark (JAN-887) —
      `test_histogram_widget_constructs`,
      `test_the_luminosity_histogram_is_legible_in_both_schemes`
- [x] `H-05` Greyscale conversion offered — `test_greyscale_conversion_is_offered`
- [x] `H-06` **Colourising a black-and-white photograph** — wand-select a tone, mask a
      colour layer to the selection, blend it as Colour, and the photograph's
      own luminance survives while the hue arrives: measured at 198.8 on a
      subject whose tone was 200, where flat blue would have dragged it to 78.
      The unselected grey is untouched to the byte. The forum found this twice
      from opposite ends — t1030 stays on PhotoPlus *"for colourising comics,
      using the Select and Fill functions, and I haven't found those anywhere
      else"*, and t1224 is a whole topic where nobody could name an in-app
      answer and the thread settled on MyHeritage and ChatGPT. Three existing
      parts composed, so this box is the composition and the case is its proof —
      `test_a_grey_photo_is_colourised_by_selecting_and_filling`

**Colour modes (pp. 104–105).** This box used to read *"no CMYK, no indexed
colour, no duotone, no 16-bit-per-channel"*, and three of those four were never
X8 features. The guide's own `Image ▸ Colour Mode` table has **six** entries:
three spaces (RGB, Lab, Greyscale) by two depths (8 and 16 bits per channel).
CMYK in X8 is a *picking* model on the Colour tab (p. 100), not a document mode,
and it is the only occurrence of the word in the guide; *indexed* and *duotone*
do not occur at all. Where the depth lives — in `Layer.img`, as the QImage
format — was decided before any of this was built and is written down in
[`COLOUR-MODES.md`](COLOUR-MODES.md), along with why the deep modes carry a
smaller command set, which is X8's behaviour and not a shortcut.

The video set backs the two real gaps the correction left, which is why they
were built rather than re-argued: two of the nine ambiguous ids are whole
tutorials about Lab — `731CLAW6jZQ` boosts colour with s-curves on the a and b
channels and `qxWZPMefR2s` converts to black and white on the Lightness channel
alone, both opening with Image ▸ Colour Mode ▸ Lab 16 Bits/Channel. X7's promo
sells Lab as its headline (`oj_VRbfU7Wg`); X5's sells 16-bit editing, 16-bit
export and 16-bit HD Photo (`k9ryjylFA9c`, `A0FBv46J1v0`) — all JAN-784.

- [x] `H-07` The six modes of the guide's table, and only those six (p. 105) —
      `test_colour_mode_menu_is_the_guides_six`
- [x] `H-08` 16 Bits/Channel moves the buffers, not a flag: every layer comes out
      `Format_RGBA64` — `test_sixteen_bit_mode_widens_every_layer`
- [x] `H-09` …and a filter or adjustment layer created *while* the document is deep is
      deep too, which is the half the widening above does not cover —
      `test_a_live_layer_added_in_a_deep_mode_is_deep`
- [x] `H-10` …and the bits are really there: a gamma through the depth-aware tier
      keeps all 1024 steps of a ramp where the 8-bit path collapses to 213 —
      `test_sixteen_bit_levels_keeps_more_than_eight_bits_of_tone`
- [x] `H-11` Lab mode really stores L\*/a\*/b\* and displays back as the colour it
      holds — `test_lab_mode_really_encodes_and_decodes`
- [x] `H-12` Greyscale mode really desaturates every layer, which `Adjust ▸ Greyscale`
      on one layer does not — `test_greyscale_mode_desaturates_the_pixels`
- [x] `H-13` A 16-bit document saves and reloads at 16 bits, to the exact numbers —
      `test_sixteen_bit_project_round_trips`
- [x] `H-14` A 16-bit *file* opens as a 16-bit document, with no menu visit (p. 104) —
      `test_a_sixteen_bit_file_opens_as_a_sixteen_bit_document`
- [x] `H-15` The compositor blends at the document's depth — the place a depth is
      easiest to lose — `test_sixteen_bit_compositing_stays_sixteen_bit`
- [x] `H-16` The deep modes carry a smaller command set, as X8's do (p. 105) —
      `test_deep_mode_restricts_the_command_set`
- [x] `H-17` …including the Adjustments panel, which is the second route to the same
      commands — `test_the_adjustments_panel_is_gated_with_the_menu`
- [x] `H-18` …and the funnel every 8-bit op reaches a layer through refuses rather
      than truncating one — `test_the_eight_bit_funnel_refuses_rather_than_truncating`
- [x] `H-19` …which is why the guard sits at the funnel and not at the menu: a live
      preview dialog reaches it directly, and leaves a deep layer alone —
      `test_a_live_preview_dialog_cannot_truncate_a_deep_layer`
- [x] `H-20` The title bar shows the mode after the file name, zoom and image size,
      in that order (p. 105) —
      `test_title_bar_carries_the_mode_after_name_zoom_and_size`
- [x] `H-21` A new image is created in a chosen Colour Mode and Bit Depth, from both
      File ▸ New and the Startup Assistant (p. 105's table, first row) —
      `test_new_image_offers_colour_mode_and_bit_depth`
- [x] `H-22` A saveable palette: the swatch set takes a colour and gives it back —
      `test_the_swatch_set_takes_a_colour_and_gives_it_back`
- [x] `H-23` …and writes out to a file and reads back, a bad file leaving the loaded
      set alone — `test_a_swatch_set_saves_and_loads`

**The Colour tab, which is a panel and not a conversion (p. 100).** Everything
from here to the end of this section is the Colour *tab* — the eight models you
pick **in**, the spectrum you pick **from**, and the pair you pick **into**.
None of it converts anything about the document; the document's own six modes
are the block above and [`COLOUR-MODES.md`](COLOUR-MODES.md). That separation is
the whole of the correction JAN-788 made, and it is why CMYK is down here.

- [x] `H-24` **The guide's eight working colour models (p. 100).** "The Colour tab
      makes it possible to set the working colour model before colour selection:
      RGB; CMYK; HSB sliders; HSL sliders; HSL Colour Wheel; HSL Colour Box;
      Greyscale; or Lab." The drop-down carries those eight, in that order, and
      selecting one rebuilds the panel into *that model's* channels at X8's own
      ranges — CMYK in whole percent, Lab's L 0–100 with a and b signed, hue in
      degrees — `test_the_colour_tab_offers_the_guides_eight_working_models`
- [x] `H-25` …and each is a coordinate system you can put a colour back into, not a
      readout: all eight decompose a colour and recompose it, exactly in their
      own channels for seven and within one step for Lab, where sRGB's gamut
      edge clips. How far each moves a colour *in RGB* is that model's
      quantisation and is pinned to a measured worst case over 4 000 random
      colours rather than a guess —
      `test_every_working_colour_model_round_trips_a_colour`
- [x] `H-26` …and a channel moves the colour the way *that* channel means, which is
      what stops eight models being RGB sliders with other words on them: cyan
      takes red out, HSB's brightness darkens at a fixed hue where HSL's
      lightness runs to white, and Lab's L lightens without moving a or b —
      `test_a_working_model_edits_in_its_own_channels`
- [x] `H-27` …and switching model leaves the colour **alone**. This is the box the old
      register got wrong by pinning CMYK to `Image ▸ Colour Mode`: picking in
      CMYK converts nothing, and a colour carried through all eight models comes
      out the colour it went in as —
      `test_switching_the_working_model_leaves_the_colour_alone`
- [x] `H-28` …and "set the working colour model *before* colour selection" is a
      setting about the next pick, so it outlives the session —
      `test_the_working_model_is_remembered`
- [x] `H-29` …and switching model really *takes the old model's rows away*. Found by
      looking at the panel rather than by the suite: taking an item out of a
      Qt layout does not unparent the widget, and a widget that still has a
      parent is still drawn — so CMYK's four rows survived a switch to
      Greyscale's one and were painted over it. The case is written now, and it
      fails against the code that had the defect —
      `test_switching_model_leaves_no_rows_of_the_old_one_behind`
- [x] `H-30` The **HSL Colour Wheel** and **HSL Colour Box** are surfaces over their
      channels and not decoration over the sliders: hue by angle and saturation
      by radius on the wheel, saturation across and lightness down on the box,
      with the third channel on the slider beside it as X8 has it —
      `test_the_hsl_wheel_and_box_are_surfaces_over_their_channels`
- [x] `H-31` The **Colour Spectrum** (p. 100): a band you drag a dropper around, left
      setting the foreground colour and right the background, driven through the
      real mouse handlers —
      `test_the_colour_spectrum_picks_with_both_buttons`
- [x] `H-32` …and the dropper picks the colour that is actually *under* it. Offscreen
      has no compositor to screenshot, so a painted widget can only be held up
      by reading what it painted: the surface renders from the same `colour_at`
      the dropper reads, and the case compares the two pixel by pixel —
      `test_the_colour_surface_is_drawn_from_the_same_mapping_it_picks_from`
- [x] `H-33` **The foreground and background colour *pair*.** The saveable swatch set
      above was the saved-set half of the old box; this is the other half. The
      Colour tab in the videos is a *pair* — set by left- and right-click, with
      a swap arrow and a reset button (`RE4zKqHtRcQ`, `nVUIpjyL6LU`,
      `3YITip2LL5E`, JAN-784). Measured before this pass: there was no second
      colour in `paint.py` at all. There is now, `Canvas.bg_color`, and the
      arrow exchanges the two while reset returns black over white —
      `test_the_colour_pair_swaps_and_resets`
- [x] `H-34` …and the pair is set on the **image** as well as on the panel: the colour
      picker tool's right-click sets the background colour. The right button on
      this canvas was already the pan candidate (JAN-417), so the pick rides
      `RightDragPan`'s `click` — a right *drag* still pans and a right *click*
      now picks, which is the half a helper-level assertion would have missed —
      `test_the_picker_tool_right_click_sets_the_background_colour`
- [x] `H-35` The scalar Lab pair the panel converts one colour through agrees with the
      NumPy pair the *image* converts through. Two implementations of one
      transform drift, and this register has no way to notice that from the
      outside, so the twins are pinned to each other —
      `test_the_scalar_and_array_lab_paths_agree`

**The Background layer, which the box below turned out to be (pp. 22–25, 68,
83–84).** The clause *"erasing on the background layer exposes the background
colour"* (`RE4zKqHtRcQ`, `nVUIpjyL6LU`, `3YITip2LL5E`, JAN-784) was split off the
pair box above rather than closed with it, because it conflicted with **G**'s
eraser tick: PhotoPlus's Background layer is opaque *by definition*, and this
app's bottom layer held transparency. Reading the guide rather than arguing from
the clause settled it — the guide does not describe an eraser behaviour, it
describes a **kind of layer**, over five pages, with named commands for
converting in both directions. So this app now has one: `Layer.background`, with
the decision, the three answers that were on the table and why this one was
taken, in [`BACKGROUND-LAYER.md`](BACKGROUND-LAYER.md). `File ▸ New ▸
Transparent` still makes a transparent-bottomed document, which is not the
conflict it looked like — X8 has those too (p. 13, *"When creating an animation,
Transparent is often ideal"*).

- [x] `H-36` **Erasing on the Background layer exposes the background colour** (p. 83,
      "On the Background layer, erased pixels expose the current background
      colour") — the other branch of the sentence **G** holds the first half of,
      measured as the same stroke on the same document in the same place, with
      only the kind of layer differing —
      `test_erasing_on_the_background_layer_exposes_the_background_colour`
- [x] `H-37` …and the **Background and Flood Erasers do not do that** — pp. 83–84 give
      both of them the same sentence instead: *"If you use the tool on the
      Background layer, it's promoted to a standard layer."* This is the
      distinction that decided the scope question: an eraser-only answer has no
      layer kind to promote *from*, so all three erasers would have painted the
      background colour and two of the three would have been wrong —
      `test_the_tolerance_erasers_promote_the_background_layer_instead`
- [x] `H-38` `Layer ▸ Promote to Layer` and `Layer ▸ Layer to Background` (p. 25), in
      both directions: promoting renames "Background" to "Layer \<number\>" and
      the layer really holds transparency afterwards; converting back fills what
      it held with the background colour, which is the whole of what the flag
      claims — `test_promote_to_layer_and_layer_to_background_round_trip`
- [x] `H-39` `File ▸ New` makes one and `File ▸ New ▸ Transparent` does not (p. 13's
      Background drop-down, p. 22's definition) —
      `test_file_new_makes_a_background_layer_but_transparent_does_not`
- [x] `H-40` It refuses a mask and an effect stack, as p. 25's buttons are each
      qualified *"(not a Background layer)"* — both are transparency features,
      which is the one thing that layer promises not to hold, so this is the
      layer model agreeing with itself rather than three greyed-out buttons —
      `test_the_background_layer_refuses_a_mask_and_effects`
- [x] `H-41` A grown canvas fills it with the background colour and fills the standard
      layers with transparency (p. 68), both halves in one document —
      `test_growing_the_canvas_fills_the_background_layer_with_the_colour`
- [x] `H-42` …and the flag survives a project round-trip, a file written before it
      existed loading as the standard layer it honestly was —
      `test_the_background_flag_survives_a_project_round_trip`
- [x] `H-43` …and survives an **undo**. Found while wiring the flag through the
      history: `_copy_layers` copied a layer's fields by *position* and the list
      was one short of the signature, so a re-editable effect stack was copied
      into `shape` and the layer came back off the undo stack with no effects at
      all — an effect silently lost by pressing Ctrl+Z, and a shape layer's nodes
      lost the same way. Measured, fixed by passing every field by keyword, and
      pinned so the next field cannot repeat it —
      `test_an_undo_keeps_the_background_flag_and_the_effect_stack`
- [ ] `H-44` **ICC colour management (p. 40) — re-cited, and then declined, because
      there is nothing left to tick.** The old box said "ICC colour management
      and soft-proofing (p. 105)" and p. 105 says neither word. Measured over
      the whole 123-page guide there is **one** colour-management sentence, on
      p. 40, and it is about Import Raw's Colour Space drop-down: "you'll need to
      enable colour management and pick the same colour space as your chosen
      workspace." That drop-down is **built and ticked** — `sRGB / AdobeRGB /
      ProPhoto / WideGamut` as `test_the_output_colour_space_is_honoured`, and
      the Bit Depth list beside it as `test_the_output_bit_depth_is_honoured`,
      both in **D** where the Import Raw dialog lives. JAN-789 landed that dialog
      and wrote [`RAW-DECODER.md`](RAW-DECODER.md) for the scope decision behind
      it, so the "is a raw importer in scope?" question this box carried has been
      answered elsewhere, in the affirmative. What is left is only the two words
      the old citation invented: there is no soft-proofing chapter, no
      proof-colours command and no profile dialog in the 123 printed pages, so
      there is nothing for a box to be held up by. Left unticked because nothing
      here earned a tick, and kept rather than deleted because the wrong citation
      is the kind of thing this register exists to carry the correction for.

## I. Printing and Exporting  (guide ch. 9, p. 107)

- [x] `I-01` Export to another file format, read back off disk (p. 112) —
      `test_export_writes_a_readable_png`
- [x] `I-02` An export dialog — `test_export_dialog_reachable`
- [x] `I-03` An export optimiser (Reduce File Size) — `test_optimiser_reachable`
- [x] `I-04` And it optimises: quality 20 comes out smaller than quality 95 —
      `test_optimiser_actually_shrinks`
- [x] `I-05` **What is on screen is what is written.** The display and the save path
      call the same `composited()`, so there is no second flattener to disagree
      with the first — but the register does not tick arguments, so the case
      builds the forum's own shape (a layer masked over half its width), takes
      the screen's composite, writes the file through the app's save path, reads
      it back and compares all 256 pixels. The forum's t272 is a masked layer
      that looked right on screen, published right to PDF, and came out of the
      JPEG with half the image unmasked —
      `test_the_screen_and_the_exported_file_are_the_same_composite`
- [x] `I-06` **Printing the image (p. 108).** File ▸ Print Studio… (Ctrl+P) and
      File ▸ Print Image… (Shift+Ctrl+P). Until JAN-787 there was no print path
      for the document at all — `QPrinter` appeared exactly once in `paint.py`,
      inside the help viewer, printing the *manual*. The case drives a real
      `QPrinter` writing a PDF and reads the file back off disk —
      `test_print_puts_a_page_through_a_real_printer`
- [x] `I-07` Print Studio's three print modes: single image, print layout, contact
      sheet (pp. 108–109) — `test_print_studio_offers_the_three_modes`
- [x] `I-08` Multiple-up: several pictures to one sheet, in cells that do not overlap
      (p. 110) — `test_multiple_up_fills_one_sheet_with_cells`
- [x] `I-09` The contact sheet is the same engine at a finer grid (p. 109) —
      `test_contact_sheet_is_a_grid_of_thumbnails`
- [x] `I-10` Standard print sizes — ask for 6×4 in, measure 6×4 in (p. 109) —
      `test_a_standard_print_size_is_honoured`
- [x] `I-11` Tiling: one picture across several sheets, every sheet at one scale and
      the picture wholly covered (p. 109) —
      `test_tiling_spreads_one_picture_over_several_sheets`
- [x] `I-12` …with an overlap between neighbouring tiles, to trim to when they are
      pasted up — `test_tiling_leaves_an_overlap_to_trim_to`
- [x] `I-13` …and a tiled print drops the border and the caption, which would land in
      the middle of the pasted-up picture —
      `test_a_tiled_print_drops_the_border_and_the_caption`
- [x] `I-14` Fit image to cell / fill cell with image (p. 110) —
      `test_fit_to_cell_and_fill_cell_differ_as_the_guide_says`
- [x] `I-15` Rotate for best fit, and only when it buys area (p. 111) —
      `test_rotate_for_best_fit_turns_a_portrait_into_a_landscape_cell`
- [x] `I-16` …and the picture really lands on its side on the paper, read off the
      pixels — `test_rotated_picture_really_lands_on_its_side`
- [x] `I-17` A border of a configurable width and colour (p. 111) —
      `test_a_border_is_drawn_in_the_chosen_colour`
- [x] `I-18` A label under each picture: date, filename, sequence number, or a custom
      combination of tokens (p. 111) —
      `test_labels_say_date_filename_sequence_or_custom`
- [x] `I-19` …and the caption reaches the paper —
      `test_a_label_is_actually_printed_under_the_picture`
- [x] `I-20` Close saves the settings without printing (p. 111, step 9) —
      `test_print_studio_keeps_its_settings_when_closed`
- [x] `I-21` The preview is the print: one plan feeds both, so it cannot show one
      thing and print another — `test_the_preview_is_the_print`

**One thing section I deliberately does not claim, and one it used not to.**

*Several documents on one sheet — **answered**, by the organiser, on JAN-855.*
The guide's Print Studio prints the **currently open documents** and can **Add
Images** from disk (p. 109), so a Print Layout sheet in X8 can hold several
*different* pictures. PAINTcanvas has one document open at a time, so every cell
of a multiple-up sheet drawn from the *document* is the same picture, and this
note used to end there — "it is section B's open box, not a second one here".

What closed it is what the note itself predicted: a Library selection is
already several photographs, so the print engine needed feeding rather than
rebuilding. `print_selection_plan` is `print_sheet_plan`'s sibling — one cell per
*photo*, over as many sheets as `cols × rows` needs — and `draw_print_sheet`
gained an image and a path per cell, so each one carries its own picture and its
own filename under it. Share ▸ Print in the organiser is the caller;
`L-39` in section **L** names it, and
`test_a_contact_sheet_of_a_library_selection_is_several_different_pictures`
holds it up, reading four different colours off four cells of one sheet.

**What is still open is the narrower half**: several *open documents*, which is
the tabbed-document gap wearing a print hat and is section B's box. The forum's
t453 is that user — two A4 photos onto one A3 sheet — and it is now reachable
through the Library (include the folder, select the two, Share ▸ Print) rather
than only through two open tabs; what it still wants for the *document* route is
the clipboard box and the move box in **C**, which is why it remains the single
topic landing on the most open boxes at once (JAN-785).

*Crop marks.* The original wording of this section's second open box read
"tiling, multiple-up, **crop marks**". Tiling and multiple-up are the guide's
(p. 109, p. 110); crop marks are not — `grep -i 'crop mark'` over the whole
extracted guide returns nothing. They are built and they are tested, but as
section K, because ticking them here would be ticking X8 parity against a
feature X8 has no record of (JAN-787).

## J. X8's own *New features* list  (guide ch. 1, pp. 3–5)

The nine bullets Serif used to say what makes X8 *X8*. These matter more than
their number suggests: see the precedence rule at the top — only one of the 88
PhotoPlus videos on this machine is about X8, so this section is the only place
the register can be sure it is measuring the target and not its ancestor.

- [x] `J-01` Colour samplers placed and positioned on the image — `test_colour_samplers`
- [x] `J-02` Crop to remove transparent edges — `test_crop_to_remove_transparent_edges`
- [x] `J-03` Supplementary photos added into an open document —
      `test_supplementary_photos_into_an_open_document`
- [x] `J-04` HSL gains Add Colour / Subtract Colour — `test_hsl_add_and_subtract_colour`
- [x] `J-05` …and it moves only the hue band that was picked —
      `test_hsl_shift_leaves_other_colours_alone`
- [x] `J-06` Blend modes gain Linear Burn and Linear Light — `test_linear_burn_and_linear_light`
- [x] `J-07` A matting option to kill fringe pixels at a layer edge —
      `test_matting_to_kill_fringe_pixels`
- [x] `J-08` Add Noise gains monochrome noise — `test_monochrome_noise`
- [x] `J-09` New Fill Layer: solid, gradient, pattern — `test_fill_layers`
- [x] `J-10` Blend Ranges — `test_blend_ranges`
- [x] `J-11` Transfer Colour — `test_transfer_colour`
- [ ] `J-12` **A new filter engine — declined, with a measured reason (JAN-790).** This
      is a *comparative* performance claim: X8's filters are faster than X7's.
      Settling it needs a PhotoPlus binary to run against, and the clean-room
      rule this app is built under forbids one, so it cannot be made here
      and will not be made later. Declined rather than left mute, and declined
      against a number rather than a shrug: `bench_filters.py` now times every
      `flt_*` the Filter menu, the Filter Gallery and the filter layers all run.
      Measured on this machine, 2828×2121 (6.0 Mpx), no OpenCV: Sharpen 43,
      Contour and Emboss 38, Find Edges 37, Gaussian Blur 30, Unsharp Mask 26,
      Add Noise 20, Soften 18, Surface Blur 9, Median 6 — megapixels per second.
      The floor that keeps those honest is
      `test_filter_engine_benchmark_meets_the_interactive_floor`; the numbers
      themselves are not asserted, because a wall-clock assertion tight enough
      to pin them is an assertion that fails on a busy machine.
- [x] `J-13` Web-oriented crop with a stored crop *definition* —
      `test_a_web_crop_definition_crops_to_its_stored_output_size`. The same
      machinery as the crop presets in **F**, pointed at a page instead of a
      picture frame: the web definitions are the ones that store an *output size*
      as well as an aspect, and applying one crops to the box and then resamples
      the document to exactly that many pixels, because a share card is
      1200 × 630 or it is not a share card. One pass over each layer and therefore
      one undo step, not two — crop-then-resample as two operations is a Ctrl-Z
      that leaves the user looking at a resize of a crop they never saw (JAN-792).
- [x] `J-14` The HSL dropper is a true no-op outside its band —
      `test_hsl_shift_leaves_other_colours_alone`. It was not. Measured: it works
      in Pillow's 8-bit HSV, so every pixel made an RGB→HSV→RGB round trip
      whether the hue band selected it or not, and an unselected blue pixel came
      back `(21, 21, 220)` from `(20, 20, 220)`. One level is invisible to the
      eye, but it meant the adjustment drifted if stacked — and stacking is what
      an adjustment on a layer invites. `adj_hsl_shift` now carries the pixels at
      `band == 0` through from the original RGB instead of from the round trip, so
      the case asserts an exact equality where it used to assert a bound of one,
      and asserts it again after twenty passes of the same adjustment. The pixels
      the dropper *did* pick still convert, which is the quantisation the
      adjustment is actually made of (JAN-792).

## K. Beyond X8 — what PAINTcanvas has that PhotoPlus never had

Jan's standard is "the latest serif equivalent **plus** any/all additional
features and resources", so these are parity lines too — and pinning them is
what stops a later refactor dropping them silently, which is exactly what
happened to WEBcreator's watermarker before JAN-677 found it.

- [x] `K-01` Smart Mask: scribble keep/remove, then cut out — `test_smart_mask_scribble_cutout`
- [x] `K-02` Free Transform: scale, rotate, skew, with handles — `test_free_transform_tool`
- [x] `K-03` Lasso and polygon selection — `test_polygon_and_lasso_selection`
- [x] `K-04` Local blur and sharpen brushes — `test_local_blur_and_sharpen_brushes`
- [x] `K-05` Natural-media wet brushes: oil and smudge — `test_natural_media_brushes`
- [x] `K-06` Film Look and Art Style — `test_film_look_and_art_style`
- [x] `K-07` Smooth Skin portrait retouch — `test_smooth_skin_retouch`
- [x] `K-08` Smart enlarge, which X8's Image Size dialog has no answer to —
      `test_smart_enlarge`
- [x] `K-09` A seasonal sticker library — resources X8 never shipped —
      `test_sticker_library_renders`
- [x] `K-10` Text in a frame that reflows when the frame is narrowed — **not an X8
      feature**, see the note at the end of section G —
      `test_a_text_frame_reflows_when_it_is_narrowed`
- [x] `K-11` Text on a path, glyph by glyph along the tangent — also not in the X8
      guide — `test_text_runs_along_a_path`
- [x] `K-12` Auto-hiding dock edges — `test_autohiding_panels`
- [x] `K-13` Crop marks on a printed sheet — X8's Print Studio has none, and the
      sheet it tiles or cuts up is the sheet that wants them —
      `test_crop_marks_land_outside_the_picture`
- [x] `K-14` Every menu entry explains itself in a sentence (JAN-727) —
      `test_menu_entries_explain_themselves`

## L. PhotoStack X8 — the organiser, which is a mode of this app

**The shape is decided.** Jan took it on JAN-793 on 19 December 2026: *option 1
— an organiser mode inside PAINTcanvas*. Not a second app. One app, one
installer, and JAN-220's build order is unchanged. So this section stops being
a decision and becomes a register like the rest of the file, and section **B**'s
*Organizing photos* box (guide p. 20) closes on these lines rather than by
pointing at another product. The reasoning, including what the second-app shape
would have cost, is the **photostack-shape-decision** document on JAN-793; how
it is built is `docs/ORGANISER-DESIGN.md` beside this file.

**The source.** `PhotoStack-X8-Guide.pdf`, 129 PDF pages, **9 chapters, 46
named sections**, dated **8 Aug 2013**. There is no later one to chase: the
PhotoPlus X8 guide is dated 15 Jul 2015 and Serif never revised the organiser
for X8, so this single document *is* "the latest Serif equivalent" for
everything below. It is a photo *organizer* — a DAM — so most of it has no
counterpart in **A**–**K**, and the part that does is chapter 6, where
PhotoStack hands the photo to PhotoPlus for the editing this app already does.

**46 sections are not 46 jobs**, and the register has to say which is which
rather than leaving a reader to count the contents page. Chapters 1 and 8 are
front matter. Chapter 6 is mostly PAINTcanvas's own Adjust, Filter, retouch and
Merge to Panorama wearing PhotoStack's names, and one of its sections — *"Edit
in Serif PhotoPlus"* — stops being an inter-application hand-off and becomes an
internal mode switch under the shape Jan chose. Chapter 7 overlaps **I** on
export and print, and three of its nine sections are 2013 cloud APIs that no
longer exist in the form the guide documents. The real build is chapters 2–5,
plus slideshows and watermarking out of chapter 7.

**How an open box cites its case here, and why it looks different.** Every
backticked `test_…` name in this file is checked both ways round by
`test_every_case_is_cited_and_every_citation_exists`: a citation to a case that
does not exist yet fails the suite — it did, on the first draft of this very
paragraph. So a gap below names the case that *will* hold it up in *italics,
unbackticked*: backticks mean the case is written and passing, italics mean the
phase card owes it, and a phase card's last edit is to put the backticks on.
Ticks here follow the file's ordinary rule: every one names a case in
`test_parity.py` that drives real code.

### Chapter 1 — Welcome (front matter)

- [ ] `L-01` **Welcome to PhotoStack** (p. 3). **Declined**: a product blurb. It names
      no behaviour, and the three programs it calls PhotoStack "the ideal
      companion to" are PhotoPlus (this app), PanoramaPlus (Merge to Panorama,
      ticked in **B**) and CraftArtist (not in the collection — see chapter 6).
- [ ] `L-02` **Key Features** (p. 4). **Declined as a box**: it is a contents page for
      chapters 2–7, the way guide pp. 3–5 are for PhotoPlus, and every bullet in
      it resolves to a numbered section below — except three, which no numbered
      section documents and which are therefore boxes of their own at the end of
      this register rather than bullets nobody reads.
- [ ] `L-03` **Installation** (p. 9). **Declined**: not a feature of the organiser.
      This app already has an installer, `apps/paint/install.sh`, and JAN-793
      forbids a second one. The organiser adds files to that installer, not an
      installer.

### Chapter 2 — Importing

- [x] `L-04` **Importing photos** (p. 13). Bring photos into the Library from a card,
      a camera, a USB drive, a disc or another local drive: a device picker, a
      grid of what is on it with a per-photo include tick and Check All /
      Uncheck All, transfer options (copy to a chosen folder, rename, delete
      from the device afterwards) and tag-on-import. *Include* rather than
      *Import* leaves the files where they are and greys the transfer options,
      which is the distinction on p. 16 — `test_import_copies_and_include_leaves_in_place`,
      `test_import_honours_the_per_photo_include_tick`,
      `test_the_import_dialog_picks_a_device_and_greys_the_transfer_options`,
      `test_the_library_menu_opens_the_import_dialog`.
      **The model first** (JAN-848): all of the behaviour above is in
      `organiser.py` and under the first two cases — the grid is
      `ImportSelection`, the tick and Check All / Uncheck All are its methods,
      the transfer options are `import_photos`, and Include *refuses* them
      rather than greying them, because a destination silently ignored is how a
      user comes to believe their photos were copied. **The window second**
      (JAN-864): `ImportDialog` and `ImportGrid`, over that model and over
      JAN-849's thumbnail cache rather than a second one — a card imported today
      is a card the Library draws instantly tomorrow. The picker is
      `import_sources`, read off the running desktop: the directories the
      current user has mounted under `/run/media` and `/media`, any disc the
      kernel reports as `iso9660` or `udf` (once, named as a disc, even though
      udisks has it under `/run/media` as well), and a *Browse…* for p. 13's
      "another local drive". The greying and the refusal are **one table**,
      `TRANSFER_OPTIONS`, which the dialog greys by and the model refuses by —
      the dialog case asserts both directions off it, so neither side can grow
      an option the other has not heard of.
- [x] `L-05` **Adding and watching folders** (p. 16). *Include folder* does two things:
      every photo in it joins the Library, and the folder is watched, so
      anything added later appears "as soon as they appear". How that is noticed
      on Linux — and why a `QFileSystemWatcher` on its own is not enough — is
      the third part of `docs/ORGANISER-DESIGN.md` —
      `test_including_a_folder_adds_its_photos`,
      `test_a_watched_folder_notices_a_file_added_while_the_app_is_open`,
      `test_a_rescan_notices_a_file_added_while_the_app_was_closed`.
      The last two are separate cases on purpose, and the separation is
      measured rather than asserted: disconnecting `directoryChanged` fails the
      first and leaves the second passing, and emptying `Catalogue.rescan`
      does the reverse (JAN-848).

### Chapter 3 — Organizing: the core of the thing

- [x] `L-06` **Managing folders** (p. 21). Create, rename, open, and remove a folder
      from the Organize tab, with photos dragged between them — and the guide is
      explicit that this is the *real* folder hierarchy, not a view of it:
      "Rename Folder: Changes the folder's name in PhotoStack and Windows", and
      Remove optionally deletes the contents off the disk. A rename that moves a
      file must move the catalogue row with it rather than orphaning it —
      `test_renaming_a_folder_renames_it_on_disk_and_keeps_the_rows`,
      `test_removing_a_folder_from_the_library_leaves_the_files_alone_by_default`.
      Both halves of every operation: the disk *and* the catalogue, with the
      order chosen so a failure leaves the Library still describing the disk —
      rename moves the files first, remove forgets the rows first (JAN-850).
      `Catalogue.move_rows` carries every row under the folder across keeping
      the photo ids, so the rating, the tags, the captions and the album
      memberships survive a rename; the first case asserts all four back, and
      asserts a rescan of the renamed tree then has nothing to do. The
      destructive half of Remove is asked for by name and goes to the XDG
      Trash **whole**, with the `.trashinfo` that makes *Restore* work, rather
      than walking the tree and unlinking. *What this tick does not cover*: the
      drag between folders is `organiser.move_photos`, and a tree that accepts
      a **drop** is still to come — the Organize tab reaches all four operations
      from its context menu and from the Library menu, and the photos it moves
      take their rows with them, but the gesture that starts the move is a menu
      entry rather than a drag.
- [x] `L-07` **Viewing photos in the Library** (p. 22). The thumbnail grid itself: a
      hover flyout carrying the file's metadata, double-click to maximise within
      the Library and again to come back, Page Up / Page Down through the grid
      and through the maximised view, and a magnification slider with Zoom In /
      Zoom Out either side of it that keeps each thumbnail's aspect ratio —
      `test_the_library_grid_shows_a_thumbnail_per_photo`,
      `test_the_magnification_slider_keeps_each_thumbnails_aspect`,
      `test_page_down_walks_the_library_and_the_maximised_view`.
      The thumbnails come out of the freedesktop shared cache the rest of the
      desktop writes, so one the file manager has already rendered is one this
      app does not — `docs/ORGANISER-DESIGN.md` part 2, and the first case
      reads the `Thumb::URI` and `Thumb::MTime` chunks back off the disk and
      checks the staleness rule in both directions (JAN-849).
- [x] `L-08` **Selecting photos** (p. 24). Click, rubber-band drag across several,
      Ctrl+A for everything displayed, and double-click a group's title bar for
      everything in that group. "Selection is the precursor to performing an
      operation", so every other box in chapters 3–7 is written against this one
      — `test_a_rubber_band_drag_selects_the_thumbnails_it_covers`,
      `test_double_clicking_a_group_title_selects_that_group`.
      *What this tick does not cover*: the shape of the selection's **bands** is
      here only as far as the title-bar gesture needs it — grouping by folder,
      date, file type and rating. The *Grouping photos* box below owns the other
      keys, the collapse, the arrows and the Auto, and is not ticked by this one.
- [x] `L-09` **Creating albums** (p. 25). Named albums that are independent of folder,
      date, tag and rating, with a photo free to be in several of them without
      being copied; create empty, from the selection, or from the Quick album;
      rename and delete; populate by dragging either way round; *Delete from
      Album* without deleting the photo. Plus the **Quick album** (p. 28), which
      is a fixed album that cannot be renamed or deleted, filled by clicking the
      corner of a thumbnail — `test_a_photo_can_sit_in_two_albums_without_being_copied`,
      `test_removing_from_an_album_keeps_the_photo`,
      `test_the_quick_album_cannot_be_renamed_or_deleted`.
      "Without being copied" is a claim about files, so the first case counts
      the files on the disk either side of a photo joining three albums
      (JAN-850). The Quick album's two refusals are refusals and not silence:
      `rename_album` and `delete_album` raise for it, `create_album` refuses to
      make a second one, and the same two gestures on an ordinary album do not
      refuse — which is what makes the refusal about the Quick album rather than
      about albums. The corner (p. 28) is driven through the grid's own mouse
      handler, in the cell's **top-left** so it cannot land on the badge that
      reports it, and it deliberately does not select: p. 28 is collecting
      photos as you pass them. *What this tick does not cover*: the populate
      gesture is *Add the Selection* on the Organize tab's context menu rather
      than a drop on the tree, as in **L-06**.
- [x] `L-10` **Creating smart albums** (p. 29). A saved search, not a list: conditions
      over Date Taken (on / before / after / between / since), File Format, Name,
      Tag, Rating and map boundary (p. 57), combined with AND or OR, re-evaluated
      so that a photo imported later and matching joins the album by itself.
      Editable afterwards, condition by condition. This is the box the catalogue's
      schema exists for — `test_a_smart_album_is_a_query_not_a_list`,
      `test_a_photo_imported_later_joins_a_smart_album_it_matches`,
      `test_smart_album_conditions_combine_with_and_and_or`.
      `album_photo` holds **nothing** for a smart album and the cases assert
      that table is empty throughout, because a saved search that quietly
      materialises itself is the one thing that would make "joins by itself"
      false (JAN-850). The second case drives all three routes a photo takes
      into the catalogue — import, *Include folder*, and the rescan that notices
      a file written while the app was closed — because each is a different code
      path and a hook-based implementation would pass for whichever one somebody
      remembered; it also asserts the other direction, a photo that stops
      matching leaving by itself. An album with no conditions matches *nothing*
      rather than everything. Two decisions worth reading in `organiser.py`:
      `since` is relative and measured at every read, which is why the guide
      lists it beside the absolute `after`; and the **map boundary was a slot,
      not a stub** — `boundary` was in `CONDITION_FIELDS` and absent from
      `CONDITION_SQL`, normalised and saved so an album written by a build with
      the Map view survived one without it, and *raised* rather than matching
      nothing when asked to run. `L-22` has since filled it with one key and one
      function on the connection, exactly as this paragraph promised; the guard
      that tells "a field with no builder" apart from "no such field" is still
      live, and the case drives it by taking the builder back out.
- [x] `L-11` **Changing thumbnail display** (p. 32). View ▸ Photo Details, per detail
      and an All: Rating, Date Taken, Time Taken and the rest written on the
      thumbnail, plus the overlay badges that say a photo is tagged, in an
      album, geo-tagged, edited in Develop view, or in the Quick album. Clicking
      the geo-tag badge jumps to Map view, which is how chapter 4 is reached from
      chapter 3 — `test_photo_details_write_the_chosen_fields_on_the_thumbnail`,
      `test_the_badges_say_tagged_album_geotagged_edited_and_quick`.
      All five badges read five independent facts off the catalogue, which is
      what makes this the mechanism the later cards light up rather than five
      hard-coded corners (JAN-849). *What this tick does not cover*: the geo-tag
      badge **asks** for Map view and gets told it is not built — the jump lands
      when the *Mapping* box below does, and is that box's to tick, not a second
      gap here.
- [x] `L-12` **Sorting photos** (p. 34). View ▸ Sort By over Date Taken (from Exif),
      File Creation Date, File Modified Date, Rating, File name and Duration,
      ascending or descending. Three distinct dates, which is why the catalogue
      keeps three and not one —
      `test_sort_by_offers_the_guides_six_criteria`,
      `test_the_three_dates_are_three_different_sorts`.
      The second case is built so the three dates **disagree** — each photo is
      oldest by one of them and newest by another — because three sorts over
      three columns that happened to agree would pass whichever one they all
      read (JAN-851). Two decisions the guide does not make are at `sort_rows`:
      a photo with no answer for the criterion sorts **last in both
      directions** (a JPEG has no duration, and that is not a duration of
      nought), and ties break on the file name, so a Library of unrated photos
      does not reshuffle itself between two refreshes.
      *What this tick does not cover*: nothing populates `photo.duration`, so
      the Duration sort is ordering a column only the Metadata tab will fill —
      the sort is built and tested, the reader for it is not here.
- [x] `L-13` **Grouping photos** (p. 35). The grid breaks into bands under grey title
      bars: by Album, Folder, Date Taken, File Type, Rating, Tag, QuickTag, Music
      Genre, or None, ascending or descending, with an Auto that follows what is
      selected on the Organize tab. Each band collapses and expands and carries
      previous/next arrows — `test_grouping_bands_the_grid_by_the_chosen_key`,
      `test_auto_grouping_follows_the_organize_tab`,
      `test_a_group_collapses_and_expands`.
      JAN-849 had four of the nine keys, because *Selecting photos* above could
      not have its title-bar gesture without bands to double-click; JAN-851 put
      the other five on, with the ordering, the collapse, the arrows and the
      Auto. Three choices in it are the register's rather than the guide's, and
      each is measured: a photo in two albums appears under **both** bands
      rather than the first; the two Quick tags share **one** band naming both,
      so the bands still partition the grid; and a key's empty bucket — *Not
      rated*, *Not tagged*, *No date* — sorts **last whichever way the rest is
      pointing**, because the absence of a rating is not a rating below one
      star. Dates band chronologically and not by the `dd/mm/yyyy` on the bar,
      which is the trap that puts 01/01/2014 before 02/02/2013. The collapse
      chevron and the two arrows are **separate targets from the bar itself**,
      so p. 24's double-click on the bar still selects the band.
      *What this tick does not cover*: nothing sets `photo.genre`, so the Music
      Genre band has a setter and no reader — `PHOTO_SUFFIXES` admits no audio
      file to the Library and Pillow would have nothing to say about one. The
      band is real and tested; the gap is named in part 1 of
      `docs/ORGANISER-DESIGN.md` rather than hidden behind an empty group.
- [x] `L-14` **Stacking photos** (p. 38). Several thumbnails collapsed to one, which
      the guide wants for bracketed exposures and for a generated panorama kept
      with its sources — create, unstack, Set Stack Top, add by dragging onto
      the stack, Remove from Stack, expand and collapse. The panorama case is
      the one that touches the editor: **B**'s Merge to Panorama leaves its
      result stacked on the frames it came from —
      `test_a_stack_shows_one_thumbnail_and_expands_to_all_of_them`,
      `test_set_stack_top_chooses_the_face_of_the_stack`,
      `test_a_merged_panorama_is_stacked_with_its_sources`.
      "Collapsed to one" is counted as **cells laid out on screen**, not as
      rows: every member is still in `photo` and still in the Library, which is
      exactly why the collapse has to be visible somewhere other than the row
      count. Two invariants hold the grid up and are measured through every
      operation the section names — **exactly one** member carries `stack_top`
      (two faces draws the photo twice; none is a cell that cannot be drawn at
      all), and a stack left with one member **dissolves**, because a stack of
      one is a photo. A panorama is an unsaved document until it is saved, so
      `Main.merged_sources` records the frames at the stitch and `Main._write`
      spends them — the first moment there is a path to catalogue — and frames
      the Library has never heard of are not stacked, because a panorama
      stitched from outside the Library has nothing to be kept *with*.
      *How the panorama case is driven*: OpenCV is this app's other optional
      dependency and is absent on this machine, so `Stitcher.stitch` is stood
      in for and **everything else in `merge_panorama` is real** — it reads the
      chosen files, checks the status, offers Auto Min Crop, loads the result
      and records its provenance. Whether OpenCV can stitch is **B**'s claim and
      is ticked there; skipping here would leave this box held up by nothing on
      the machine it is ticked on.
- [x] `L-15` **Tagging photos** (p. 40). Descriptive tags assigned and detached by
      dragging either way round, created and renamed from the Organize tab, and
      nested to any depth by dragging one tag onto another — with promotion back
      up by dragging to a grandparent or to the top-level label. Plus the preset
      action tags (Reviewed, To Fix, To Print, To Share) and the **Quick tags**
      (p. 43): Flagged / Not flagged, Rejected / Not rejected, where Rejected
      deletes nothing. Tags already on a file when it is imported arrive as tags
      — `test_a_tag_hierarchy_nests_to_any_depth`,
      `test_dragging_a_tag_to_the_top_level_promotes_it`,
      `test_tags_on_an_imported_file_arrive_as_tags`,
      `test_rejecting_a_photo_deletes_nothing`.
      "Any depth" is measured at **twelve**, because *any* is the word the
      guide uses and a cap at three is the kind of limit discovered by the
      person who hits it. The hierarchy is a parent pointer, so renaming a
      level moves nothing and the one shape it can take that is not a tree — a
      tag dropped on its own descendant — is refused rather than written. "Tags
      already on a file" reads **all three** places keywords live and merges
      them: XMP `dc:subject`, IPTC-IIM 2:25 and EXIF `XPKeywords`. Merged and
      not first-hit, because a file that went through Lightroom and then
      Photoshop carries two that have drifted apart; and the nesting survives,
      so `Places|Harbour` and `Places/Harbour` are one branch — which is the
      forum's t699 answered from the file end. Keywords are adopted **on insert
      and never on refresh**: reading them on every rescan would put back a tag
      the user had deliberately detached, and the case touches a file and
      requires that it does not. *Rejected deletes nothing* is asserted against
      the disk and the Trash, not against the API.
- [x] `L-16` **Rating photos** (p. 43). Nought to five stars, set by dragging either
      way round or by the 0–5 keys, with 0 as unrated and a Not rated bucket —
      `test_the_number_keys_rate_the_selection`,
      `test_zero_unrates_and_lands_in_not_rated`.
      The keys are pressed on the real grid rather than handed to a setter, so
      the case drives the whole chain — `keyPressEvent`, the `rate_requested`
      signal, the view's catalogue write, the refresh, and the stars appearing
      in p. 32's Rating detail — and a missing link in it shows up as no stars.
      A rating out of range **raises rather than clamping**: a 7 quietly
      becoming a 5 is a rating the user did not set, and the keys above 5 are
      how that would happen daily. 0 *moves* a photo into the Not rated band
      rather than leaving it out of the grouping, because a bucket the guide
      names is one a user expects to find their unrated photos in. Ratings and
      Quick tags are both absent from `_SCANNED_COLUMNS`, and both cases rescan
      to prove a walk does not eat them.
- [x] `L-17` **Changing date and time** (p. 45). Date Taken edited in the Metadata tab
      one photo at a time, and Edit ▸ Time Zone in bulk — *relative* (add or
      remove days, hours, minutes, preserving the differences between shots,
      which is the whole point) or *specific* (every selected photo to one
      instant), over Date Taken, File Creation Date or File Modified Date. The
      guide warns the change is permanent, so this box writes to the file and
      not only to the catalogue —
      `test_a_relative_time_shift_preserves_the_gaps_between_shots`,
      `test_a_specific_date_sets_them_all_to_one_instant`,
      `test_changing_date_taken_writes_the_exif_not_just_the_catalogue`.
      "Permanent" is measured the only way it can be honestly measured
      (JAN-852): change the date, **throw the catalogue away**, walk the folder
      into a brand new one, and read the new date back — because a rescan is
      the source of truth, anything a rescan cannot see is not permanent
      however permanent the first catalogue looked. Each of the three dates
      lands in its own place: Date Taken is EXIF's `DateTimeOriginal`, File
      Modified Date is the file's own `mtime` *and* EXIF's `DateTime`, and
      **File Creation Date is EXIF's `DateTimeDigitized`**, because Linux has
      no settable creation stamp at all — `st_ctime` is the inode's change time
      and the kernel moves it on every write, so a change to it could not stick
      anywhere but the file's own tag. `read_metadata` reads it back from
      there. A photo with no date in the chosen field is left alone rather than
      dragged to 1970.
- [x] `L-18` **Deleting photos** (p. 49). The Delete key with a confirmation, and the
      guide is specific that Yes sends the file to the recycle bin and not to
      nowhere — on Linux that is the XDG trash spec, `~/.local/share/Trash`,
      with the `.trashinfo` that makes "restore from there" work —
      `test_deleting_a_photo_trashes_it_rather_than_unlinking_it`,
      `test_deleting_a_photo_removes_its_catalogue_row`.
      The first case drives the real Delete key through the real grid and then
      reads the Trash as directory entries, including the `.trashinfo` — a file
      in `Trash/files` with nothing in `Trash/info` cannot be restored or even
      named by the file manager, so "it went to the Trash" would be true and
      useless (JAN-852). The grid's key only *asks*: the confirmation and the
      Trash are the view's, `delete_photos` refuses outright without it, and
      the dialog's default button is **No**. The Trash goes first and the row
      second, which is the opposite order to *Remove from the Library* and for
      the stated reason — a row pointing at a file that has gone is removed by
      the next rescan, while a photo trashed after its row was deleted has lost
      its rating and its tags for nothing.
- [x] `L-19` **Viewing and adding metadata** (p. 49). The Metadata tab: file properties,
      Date Taken, Caption, Tags, Rating, Author, Copyright, camera make and
      model, and the shoot details (ISO, focal length, exposure, aperture,
      shutter speed, flash, white balance), with uneditable fields greyed out and
      More Exif / More Iptc expanding to the raw structure. Six of those fields
      are editable, and editing one writes EXIF/IPTC — which is also the answer
      to the forum's t699, below —
      `test_the_metadata_panel_reads_exif_and_iptc_off_a_real_file`,
      `test_the_six_editable_fields_write_back_to_the_file`,
      `test_more_exif_and_more_iptc_expand_to_the_raw_structure`.
      The panel reads the **file** and not the catalogue row (JAN-852): the
      rows are a cache a rescan may rebuild, and a panel showing one would be
      the single place in the app where "the file is the record" stopped being
      true. Three measurements carry the write. A JPEG is rewritten **segment
      by segment** — the APP1 and APP13 blocks replaced, the compressed scan
      copied across byte for byte — and the case asserts those bytes are
      identical, because a caption must not cost picture quality. The
      modification time is **put back**, since the pixels did not change and
      the desktop's shared thumbnail of them is still true. And the tag
      hierarchy goes into IPTC 2:25 as a slash path, which is what makes
      t699's answer yes: the hierarchy is in the JPEGs, so the catalogue is
      losable rather than precious. *What these ticks do not cover*: `set_tags`
      and `set_rating` are the panel's two boxes, not p. 40's drag-a-tag-on and
      p. 43's number keys — *Tagging photos* and *Rating photos* below own the
      gestures and are not ticked by this one. `Exposure` on the panel is the
      exposure *bias* and `Shutter Speed` the exposure *time*; the bias is the
      one row read off the file rather than the catalogue, because nothing
      sorts, groups or filters on it.

### Chapter 4 — Mapping

- [x] `L-20` **Mapping** (p. 53). A Map view beside the Library, with pan, zoom, a type
      toolbar, pins for geo-tagged photos and a Photos pane beneath. The guide's
      map is a Google™ map and its Street View tool; **declined as written** —
      the 2013 embedded-Google-Maps path needs a key and terms this app cannot
      take on, and Street View needs an account — and **built over a tile source
      that does not**. The pins, the panning, the zoom and the Photos pane are
      the same work whatever renders the tiles —
      `test_map_view_places_a_pin_per_geotagged_photo`,
      `test_map_view_and_library_view_are_two_modes_of_one_window`,
      `test_the_map_projects_and_unprojects_a_position`,
      `test_the_map_draws_tiles_from_the_configured_source_and_its_attribution`.
      **The tile source was the choice this box was left open for, and JAN-854
      took it**: PAINTcanvas ships with *no tile source at all*. The Map opens
      on a latitude/longitude graticule this app draws, over which the pins, the
      panning, the zoom and the Photos pane work exactly as they would over
      photographs of the ground — no key, no account, no terms taken on, and
      useful with the network down, which for a library that lives on one laptop
      is not a consolation prize. A source is then a `{z}/{x}/{y}` template the
      user turns on in the type toolbar, with OpenStreetMap's standard layer
      offered as the one preset (it needs no key; choosing it is the user's
      acceptance of its tile policy, and the view then draws the attribution the
      policy asks for and sends an identifying User-Agent) and *Custom* taking
      any template — including a `file://` one, which is a local tile set on a
      drive and a wholly offline map. The reasoning is part 6 of
      `docs/ORGANISER-DESIGN.md`. Street View stays declined: it needs an
      account, and there is no keyless equivalent to put in its place.
- [x] `L-21` **Geo-Tagging** (p. 54). Latitude and longitude read out of the photo's own
      Exif, photos placed on the map by dragging from the Photos pane, a single
      pin repositioned by dragging (a grouped pin not), and Delete Geo-Tag from
      either the pin's bubble or the thumbnail's context menu. The Exif half
      needs no network and no tiles at all, which is why it led —
      `test_a_geotag_is_read_out_of_the_files_own_exif`,
      `test_placing_a_photo_on_the_map_writes_the_geotag_back_to_the_file`,
      `test_deleting_a_geotag_clears_it_in_the_file`,
      `test_a_grouped_pin_is_not_dragged_but_a_single_one_is`.
      Placing and deleting **write the file**, as the metadata panel's six do
      (p. 49): a position is a fact only the user holds, so a geo-tag that lived
      in `library.sqlite3` alone would be gone with it. A JPEG is rewritten
      segment by segment, the modification time is put back, and *Delete
      Geo-Tag* empties the GPS directory and drops the pointer to it rather than
      writing 0°0′0″ — which is the Gulf of Guinea and not "nowhere", and is how
      a holiday snap ends up on Null Island in every program that reads the file
      afterwards. The pin's bubble carries the guide's own two entries —
      *view slideshow* and *Delete Geo-Tag* — and the slideshow is `L-44`'s own
      `OrganiserView.slideshow` called with the pin's list rather than a second
      implementation of it, which is what that method's docstring says it is
      there for.
- [x] `L-22` **Map boundaries** (p. 57). A named polygon drawn segment by segment and
      closed on its first point, then used as a smart-album condition so an album
      can be "photos taken on Paradise Island". The geometry — point in polygon,
      over the catalogue's latitude and longitude — needs no map to test and is
      where this box's weight is —
      `test_a_map_boundary_is_a_named_polygon`,
      `test_a_smart_album_restricted_to_a_boundary_holds_only_photos_inside_it`.
      This is the `boundary` slot `L-10` left open, filled the way that box
      promised: one key in `organiser.CONDITION_SQL` and one function on the
      connection, and nothing else about smart albums changed. The polygon is
      read at **query** time rather than bound into the album when it was saved,
      so redrawing the outline changes which photos the album holds; the
      condition stores the boundary's id, so renaming it does not empty the
      album; a point on the line the user drew counts as inside; a boundary
      across the 180th meridian is not read as one wrapped the long way round
      the world; and a photo with **no** geo-tag is neither inside nor outside,
      which is the same rule about NULL the date condition states.

### Chapter 5 — Filtering

Five sections, one mechanism: clicking a thing on the Organize tab narrows the
Library to it, with Shift-click and Ctrl-click for several, and the filters
compose. They are five boxes because the guide gives them five sections and
because each has a wrinkle of its own.

**The mechanism, once, so the six boxes below do not each restate it** (JAN-853).
The view keeps **one** `filters` mapping of `category → keys` and no booleans,
and `organiser.filter_rows` spends it under two rules that are deliberately
different: **across** categories the set is an *intersection* — `L-28`'s whole
claim — and **within** one category it is a *union*, because Ctrl-clicking two
albums means "show me both" and nobody reads it as "show me what is in both".
The Shift-click and the Ctrl-click are **Qt's own extended selection on the
Organize tree**, not a modifier check written here: the cases below click the
real nodes through `QTest` with the real modifiers, so the gesture under test is
the gesture the user makes, and the keyboard's own way of extending a selection
comes with it for nothing. `prune_filters` drops a key whose thing has gone —
an album deleted in another window — **key by key** and never by clearing the
set, because a deleted album must not widen the Library back out past a rating
the user also chose.

Two things the filters are *not*. They are not a `WHERE` clause: the Library is
already in memory as the one query `library_rows` refreshes from, carrying the
tags, the tag paths and the albums, and a second round trip per click would ask
SQL something the rows can answer. What *does* go to the catalogue is the two
questions a row cannot answer about itself — album membership, because a smart
album is a saved search that must be re-evaluated, and the tag *branch*, because
a photo tagged `Places/Harbour` is a photo in `Places`. And they are not the
search box: `L-49` is the other half and is typing rather than clicking.

- [x] `L-23` **Filter by album** (p. 61), and smart albums filter identically —
      `test_filtering_by_album_shows_only_that_albums_photos`.
      "Identically" is true by construction rather than by a second code path:
      the filter asks `album_photo_ids`, which re-evaluates a smart album's
      query, and the case asserts `album_photo` stays **empty** throughout — a
      saved search that quietly materialised itself would pass the filter and
      make `L-10`'s claim false. It also drives the other direction, a photo
      written after the filter was applied joining the smart album at the next
      refresh.
- [x] `L-24` **Filter by folder** (p. 62), over the folders included on p. 16 —
      `test_filtering_by_folder_shows_only_that_folders_photos`.
      A folder filter is the folder **and everything under it**, because p. 21
      is explicit that the tab's tree is the real hierarchy — clicking *pics*
      with *pics/harbour* inside it shows the harbour shots too, or the parent
      node means something no user would guess. The nodes are the ones
      `include_folder` creates rather than rows the case wrote, and the one
      wrong implementation of "under it" is pinned: a bare `startswith` picks up
      `pics-old` from `pics`, so the case has both folders and requires it
      does not.
- [x] `L-25` **Filter by date** (p. 63), off the Date taken category, which is collapsed
      by default and expands to the dates actually present —
      `test_the_date_category_lists_the_dates_actually_present`.
      `Catalogue.dates_present` is one `GROUP BY` over the days the Library has
      photos on, newest first, with *No date* last — last whichever way the rest
      points, which is the rule `band_order` already states for every empty
      bucket. Days off the catalogue and not out of a calendar widget is the
      whole of "actually present": a date picker cannot tell you that you shot
      nothing in February. Collapsed by default is not a style choice — the
      category is as tall as the collection is long and would push the tags and
      the ratings off the tab on first open. And the day is cut by
      **`organiser.local_day`, registered on the connection as `localday`**, so
      the SQL that lists the days and the Python that bands the grid (p. 35)
      cut them in the same place by construction; SQLite's own
      `date(…, 'localtime')` reads the zone database separately and need not
      agree with `time.localtime` about a historical DST change, and a tab and a
      band bar that disagree by one day about a shot taken at half past eleven
      at night is exactly the bug that would never be found.
- [x] `L-26` **Filter by tag** (p. 64), including the **Not tagged** bucket — the guide
      sells it as how you tell processed photos from unprocessed ones — and the
      Quick tags in any combination —
      `test_filtering_by_tag_includes_the_not_tagged_bucket`.
      *Not tagged* is a node of its own under Tags and is the absence of a tag
      rather than a tag called nothing, so its key is `FILTER_NONE` and cannot
      collide with a tag id. "In any combination" forces a decision the guide
      does not make, and it is the one place the union rule above does not hold:
      the four Quick-tag nodes are two *states* of two *bits*, so they union
      within a bit and **intersect across the two** — *Flagged* with *Not
      flagged* means "either", *Flagged* with *Not rejected* means both, and
      that is the only reading under which any combination is useful rather than
      a filter that widens as you add to it.
- [x] `L-27` **Filter by rating** (p. 66), matching the level *exactly* rather than
      "or better", and with an unrated bucket —
      `test_filtering_by_rating_matches_the_level_exactly`.
      The distinction is the whole box, and it is not pedantry: every other
      photo manager of the era filtered on "at least", this guide's own smart
      albums offer *at least* and *at most* as separate operators (p. 29), and
      an "or better" filter is indistinguishable from a working one on a Library
      where nobody used four stars. So the case rates six photos 0 to 5 and
      requires each level to hold exactly its own. Two ratings chosen at once
      union, which is how "three or four stars" is asked for without a threshold
      that would also take five, and the unrated bucket is a level rather than a
      missing value. The Shift-click is demonstrated here because the Ratings
      category is the one group on the tab whose order the guide fixes, so a
      *run* on it is a run a case can state.
- [x] `L-28` …and **two filters compose**, which the chapter states rather than
      sections — "combine search criteria as filters for fine control" (p. 5) —
      so an album and a rating together is an intersection and not the last one
      clicked — `test_an_album_filter_and_a_rating_filter_intersect`.
      The case names all three wrong answers rather than only asserting the
      right one, because each is a plausible build: the second filter ignored,
      the last one clicked replacing the first, and the two unioned. A third
      category then composes with the other two rather than replacing one, and
      *Show the Whole Library* — which is `clear_filters` and empties the search
      box as well, since otherwise the one menu entry that promises everything
      hands back whatever was still typed — is the way back out of all of them.

### Chapter 6 — Developing, Adjusting & Creating: mostly already shipped

- [x] `L-29` **Manipulating photos** (p. 69) — the chapter's own summary of what
      PhotoStack can do to a picture, and every item on it is a PAINTcanvas
      feature: Develop view's retouch tools and essential adjustments, its
      sharpen, blur, black-and-white, lens and colour effects, flip, rotate in
      90° steps, and "open your photo in PhotoPlus" (which is now the mode
      switch two boxes down) — `test_adjust_menu_carries_the_guide_list`,
      `test_filter_menu_carries_the_guide_list`,
      `test_retouch_tools_cover_the_guide`,
      `test_rotate_ninety_swaps_the_axes`,
      `test_flip_horizontal_mirrors_the_pixels`
- [x] `L-30` **Applying adjustments** (p. 70) — Develop view is a Presets tab, an
      Adjustments tab, a Histogram tab and a History tab over one picture. All
      four exist here: the Adjust menu carries the guide's list, PhotoFix Studio
      is the one-dialog equivalent with an Auto that proposes settings, Film Look
      and Art Style are the categorised one-click presets, and the histogram and
      History dock are in **A**'s chrome —
      `test_adjust_menu_carries_the_guide_list`,
      `test_photofix_studio_runs_a_pass`,
      `test_photofix_auto_proposes_settings`,
      `test_film_look_and_art_style`,
      `test_histogram_widget_constructs`,
      `test_docks_exist`.
      *What this tick does not cover*: PhotoStack's **custom presets** — save
      your own cumulative adjustment and reapply it — which is the same gap as
      section **A**'s Macros tab box and is not counted a second time here.
- [x] `L-31` **Retouching adjustments** (p. 76) — red-eye, spot repair, clone, and
      crop/straighten, all of them present and all of them measured on pixels
      rather than on a menu — `test_retouch_tools_cover_the_guide`,
      `test_red_eye_takes_the_red_out`, `test_clone_tool_present`,
      `test_crop_to_selection_shrinks_the_document`, `test_straighten_runs`
- [x] `L-32` **Adjustment masks** (p. 83) — "masking is used to paint regions of your
      photo to which adjustments are either applied to or protected from", in
      two kinds: standard, which applies the adjustment uniformly inside the
      painted region, and gradient, which ramps it. Both hold here, and the
      gradient one is the harder claim: a mid-grey mask gives a half-strength
      adjustment rather than an on/off one, which is what a ramp is made of.
      A mask can also come from a selection, and the brush's Feather control is
      selection feathering — `test_an_adjustment_layer_mask_restricts_it_to_the_masked_area`,
      `test_an_adjustment_layer_takes_a_mask_from_the_layers_panel`,
      `test_an_adjustment_layer_mask_from_a_selection_follows_the_selection`,
      `test_a_partial_adjustment_layer_mask_gives_a_partial_adjustment`,
      `test_feather_a_selection`
- [x] `L-33` **Rotating and flipping photos** (p. 88) — Rotate Left 90°, Rotate Right
      90°, Horizontal Flip and Vertical Flip, each measured on the pixels —
      `test_rotate_ninety_swaps_the_axes`,
      `test_rotate_one_eighty_keeps_the_axes`,
      `test_flip_horizontal_mirrors_the_pixels`.
      *What this tick does not cover*: in PhotoStack these run on a thumbnail
      selection without opening anything, which is the Library's own work and
      belongs to the *Selecting photos* and *Viewing photos in the Library*
      boxes above rather than to a second box here.
- [x] `L-34` **Editing photos in Serif PhotoPlus** (p. 89). **This is the section that
      changed shape.** In PhotoStack it launches another program, waits for it
      to save and refreshes the thumbnail. Under JAN-793's answer there is no
      other program: the organiser asks the one window to show the editor with
      that photo open, and asks it again to come back. No process, no file-type
      registration, no second installer — a method call. The register kept it
      as a gap rather than declining it, because the mode switch is real work
      and nothing in **A**–**K** does it —
      `test_the_organiser_opens_a_photo_in_the_editor_and_comes_back`,
      `test_saving_in_the_editor_refreshes_the_organisers_thumbnail`.
      `Main`'s central widget is a two-page stack, one `Main._set_mode` flips it
      and swaps the docks and the document menus, the mode is a `QSettings` key
      the next launch reads, and `Main._write` drops the saved photo's thumbnail
      so the Library shows what was saved and not what was opened. Invalidation
      and not the staleness check is the mechanism on purpose, and the second
      case says why: a save inside the same second as the original write leaves
      `Thumb::MTime` matching (JAN-849).
- [x] `L-35` **Creating panoramas** (p. 90) — PhotoStack stitches by handing the
      selection to PanoramaPlus; PAINTcanvas stitches in its own process, which
      is strictly the stronger position —
      `test_merge_to_panorama_and_hdr_offered`.
      The part PhotoStack does that this does not is stacking the result with
      its sources, which is the *Stacking photos* box above.
- [ ] `L-36` **Adding photos to CraftArtist** (p. 91). **Declined**: CraftArtist is not
      in this collection. JAN-220 names six applications and CraftArtist is none
      of them, there is no CraftArtist guide in `~/Documents/`, and nothing in
      the house has one installed to hand a photo to. The nearest living
      counterparts are PAGEdesigner and DIGITALartist, and a *send to* between
      two applications in the collection is a cross-app hand-off — a different
      card, on a different app, from a register about this one. Written down
      rather than left blank so nobody re-derives it.

### Chapter 7 — Sharing

- [x] `L-37` **Sharing photos** (p. 95). The hub: one Share dialog over export, print,
      email and upload, which reshapes itself per method, and which always asks
      *what* — Selection, Quick album, or a named album — before it asks *how*.
      The export and print it sits on top of are ticked in **I**; the dialog, and
      the "items to share" question that none of **I**'s paths ask, are what this
      box adds —
      `test_the_share_dialog_shares_a_selection_an_album_or_the_quick_album`.
      *Upload is absent from the dialog and that is a decision, not an
      omission*: `L-41`–`L-43` below decline Facebook, Flickr and Dropbox on
      their 2013 APIs, and a fourth button that could only ever put up an
      apology is worse than three that work.
- [x] `L-38` **Exporting to another file format** (p. 100) — `test_export_writes_a_readable_png`,
      `test_export_dialog_reachable`, `test_optimiser_reachable`,
      `test_optimiser_actually_shrinks`.
      *What this tick does not cover*: PhotoStack exports a whole *set* at a
      chosen size-and-quality preset. PAINTcanvas exports the open document, and
      exporting many files in one pass is section **B**'s batch-processing box —
      the same gap, not a second one.
- [x] `L-39` **Printing** (p. 102) — and this one is stronger here than in the source:
      PhotoStack prints a selection to a local printer, and PAINTcanvas's Print
      Studio does single image, print layout and contact sheet, with tiling,
      multiple-up, standard sizes, borders and labels —
      `test_print_puts_a_page_through_a_real_printer`,
      `test_print_studio_offers_the_three_modes`,
      `test_contact_sheet_is_a_grid_of_thumbnails`,
      `test_a_contact_sheet_of_a_library_selection_is_several_different_pictures`.
      **And the fourth case closes what the first three did not.** **I**'s own
      *several documents on one sheet* note said the organiser would be what
      answered it — a contact sheet of a Library selection is several
      *different* pictures on one sheet, which is the thing **I** said this app
      could not do — and JAN-855 fed the print engine a selection:
      `print_selection_plan` lays out one cell per *photo* over as many sheets as
      they need, and `draw_print_sheet` takes an image and a filename per cell.
      Share ▸ Print is the caller. Named here, counted there.
- [x] `L-40` **Using email** (p. 103). Attach the selection to a new message in the
      user's own mail program, or Save to folder instead — on Linux that is
      `xdg-email --attach`, which is in the same `xdg-utils` the collection
      already leans on for `xdg-mime` and `xdg-open`. Small, and it is the only
      one of chapter 7's four hand-offs that still has a working mechanism —
      `test_email_attaches_the_selection_through_xdg_email`,
      `test_save_to_folder_is_the_offline_half_of_the_email_path`.
      What is attached is the **shared copy** and not the original: p. 99 gives
      email presets "photo size options, photo quality options, compression and
      watermark options", so an 800 px copy is the whole reason that preset
      exists, and the case asserts the originals are not in the argv. A machine
      with no `xdg-email` greys *Attach to new email message* out and leaves
      *Save to folder* live, which is the honest shape of it rather than a
      button that cannot work.
- [ ] `L-41` **Uploading to Facebook** (p. 105). **Declined**: the path the guide
      documents — a desktop login dialog taking an email and password, then a
      Destination Album chooser — does not exist any more and cannot be rebuilt.
      Facebook has not accepted a password from a desktop client in a decade, and
      uploading a user's photos now needs a reviewed app with
      `user_photos`-class permissions. Declined on the API, not on the feature.
- [ ] `L-42` **Uploading to Flickr** (p. 107). **Declined as written**: the guide's
      Yahoo!-ID login dialog is gone. Flickr's API does still exist, so unlike
      Facebook this is declined rather than impossible — it needs a registered
      API key and per-user OAuth 1.0a, which is a decision about shipping a
      credential in an installer and therefore Jan's to take, on its own card,
      not a box this register can tick.
- [ ] `L-43` **Uploading to Dropbox** (p. 109). **Declined as written**: the guide's
      path requires the Dropbox desktop program installed and its 2013 sign-in
      page. The modern equivalent is an OAuth 2 app key, i.e. the same decision
      as Flickr; and Jan already syncs through `rclone` (JAN-50), which is a
      better answer than an upload button in a photo organiser.
- [x] `L-44` **Creating slideshows** (p. 112). All or selected photos full-screen
      with a panning transition between them, a playback control with
      Previous / Pause-Play / Next, and Esc to leave. Nothing in `paint.py` put a
      *picture* full screen before this box — `showFullScreen` appeared once, in
      the help viewer, over the manual — and the Map view's pin bubble offers
      "view slideshow" too (p. 57), so `organiser.Slideshow` takes a list of
      paths and knows nothing about the grid, the catalogue or the map: chapter 4
      is a second caller of the same widget, not a second slideshow —
      `test_a_slideshow_runs_full_screen_over_the_selection`,
      `test_the_slideshow_control_steps_pauses_and_escapes`.
      *Where the pan goes is `pan_source_rect`, which is five numbers and no Qt*,
      so the transition is measured without a screen and the widget does nothing
      but blit — the same division of labour the Library grid is built on. The
      window **state** is asserted and its position is not, which is the rule at
      the top of this file.
- [x] `L-45` **Watermarking photos** (p. 112). The one with prior art in the house:
      WEBcreator has a watermarker, which JAN-677 found had been silently
      dropped by a refactor and put back. The guide's shape is a Presets tab of
      watermarks chosen at share time, a Custom tab that adds several at once
      from a Watermarks available list, and placeholders so a preset can carry
      your own text — and it is applied to the *shared copy*, never to the
      original —
      `test_a_watermark_preset_marks_the_exported_copy_and_not_the_original`,
      `test_a_watermark_placeholder_takes_the_users_own_text`.
      **It is a port of WEBcreator's shape and not a second design**, and that
      is written down here because JAN-677's lesson was that nobody could tell:
      the same promise (a *new* image, the input never mutated), the same
      corner/centre/tile positions, the same opacity-and-scale pair, the same
      "skip anything too small to be a photograph" guard. What could not be
      reused is the mechanism — WEBcreator's is `QImage`/`QPainter` and resolves
      its logo out of `site['assets']`, and part 5 of `docs/ORGANISER-DESIGN.md`
      keeps Qt out of this module's no-window half — so it is carried over to
      Pillow, which is what every other pixel in `organiser.py` goes through.
      The print path is the one place a `QImage` meets it, and it makes the
      round trip through Pillow rather than growing a second implementation.

### Chapter 8 — Additional Information (front matter)

- [ ] `L-46` **Contacting Serif** (p. 119). **Declined**: support addresses and phone
      numbers for a company that stopped selling this in 2015. The collection's
      own answer to "where does help come from" is Help ▸ User Guide and Help ▸
      Quick Start, ticked in **A**.
- [ ] `L-47` **Credits** (p. 120). **Declined**: third-party notices for Serif's build.

### The three Key Features bullets that are nobody's section

Chapter 1's feature list resolves to the numbered sections above, bullet by
bullet, with three exceptions. They are boxes rather than prose because a
capability named only on a marketing page is exactly the kind of thing a
register loses.

- [x] `L-48` **Archive the collection** (p. 6). "Back up your collection to an external
      drive or other media with a simple process for your whole collection, or
      just new photos added since your last back up." The incremental half is the
      interesting one and the catalogue is what makes it cheap — it already knows
      what arrived when. Nothing in `paint.py` writes anything anywhere but the
      file you saved — `test_an_archive_run_copies_only_what_is_new_since_the_last_one`.
      `organiser.archive` is both halves: `photo.added_at` narrows an incremental
      run to what has arrived since the last **complete** run *to that
      destination*, and each candidate is then decided against the copy already
      on the drive, so a watermark that is too old costs a `stat` and never a
      wrong answer. It is interruptible for the same reason the scanner is, and
      it reports what it did *not* do — a row whose file has gone, and a copy it
      could not write — because a run with a hole in it must not become the next
      watermark. The column and the `archive_run` table were the first things to
      use the migration path rule 2 of the design note bought on day one, which
      is its own case: `test_the_catalogue_migrates_a_schema_1_library_rather_than_losing_it`
      (JAN-856).
- [x] `L-49` **Smart search** (p. 5). A keyword box that searches the collection,
      distinct from chapter 5's click-a-thing-to-narrow filters: "key words
      helping you drill down". Chapter 5 filters by things you clicked;
      this is typing. Over the catalogue it is one query —
      `test_typing_a_word_searches_names_captions_and_tags`.
      `Catalogue.search` is that query: three `OR`ed conditions on the `photo`
      row — file name, caption, and a tag by `EXISTS` — rather than three passes
      intersected in Python, because the whole claim the catalogue exists to
      make is that a question about twenty thousand photos is a `WHERE` clause.
      The case gives **one photo the word in its name, one in its caption and
      one in a tag**, and none of the three shares its match with another: a
      build that searched names only passes a case written over a file name.
      The box is on the Library's own bar and not on the Organize tab, because
      it is the one narrowing gesture that is not a node, and it **composes**
      with the chapter 5 filters rather than replacing them — it is a sixth
      criterion, not a mode. Two decisions the guide does not make: several
      words are **ANDed**, each matching any of the three fields, because a box
      where a second word widens the answer is a box nobody uses twice; and the
      match is **Unicode**-case-insensitive, through a `casefold` registered on
      the connection beside `basename`, since SQL `LIKE` folds ASCII only and
      `café` would otherwise not find `Café` — which is a word Jan's captions
      have in them.
- [x] `L-50` **Lifelong edit history** (p. 6). "Make as many changes as you like without
      original photos being overwritten. All edits are permanently available in a
      History, beyond your current editing session." This app's History dock is
      per-session undo and its adjustment layers are non-destructive *within a
      document*; neither survives closing the file, and an organiser that edits
      the photos in place needs something that does. The `edit` table in
      `docs/ORGANISER-DESIGN.md` is where it goes —
      `test_an_edit_made_yesterday_is_still_in_the_history_today`,
      `test_developing_a_photo_never_overwrites_the_original_file`.
      `Catalogue.record_edit` and `Catalogue.edits_of` are the History, and the
      first case ends the session the way the app ends it — it closes the
      catalogue and opens a new one over the same file. `organiser.develop` is
      the second half, and it is the harder one: it reads the original, writes
      the development to a free name beside it through a `.part` and an
      `os.replace`, and files the edit against **the original's** row, because
      the promise is about the photo you edited and not about the copy that came
      out. The case hashes the original either side of six developments, and
      then does one more with the original read-only, which is the strongest
      statement available that nothing in there opens it for writing (JAN-856).

### The forum's PhotoStack topics, now in scope

Two of the forum's 23 PhotoPlus topics are PhotoStack topics, and under the old
wording of this section they were declined on scope rather than on their merits.
They are live again, and each lands on a box above:

- **t269** — it will not shut down, holds 25% of a CPU, and the taskbar icon then
  does nothing. A background scanner that does not stop when the window closes,
  which is exactly the failure the *watched folders* design is written to avoid:
  the worker pool is owned by the window and joined on close, and the rescan is
  batched and interruptible rather than one long walk.
- **t699** — is the tag hierarchy a file you can carry to a new PC? Under the
  schema in the design note the answer is yes twice over: the catalogue is one
  SQLite file, and tags are written back to each photo's own IPTC keywords, so
  the tags survive even losing the catalogue. This is why *Viewing and adding
  metadata* writes back rather than only reading. **Answered as of JAN-852**:
  `L-19`'s second case reads IPTC 2:25 back off the JPEG and finds
  `Holiday/Harbour` there — the slash path every other photo manager reads a
  hierarchy out of, written by `Catalogue.tag_path`.
- **t94** is the lineage note that goes with them — *"PhotoPlus X5 still serves
  me well along with PhotoPlus Organizer"* — which is PhotoStack under the name
  it had before X8 renamed it, and is the only evidence in the corpus of how the
  pair were actually used together. It is the forum's one argument for Jan's
  answer: the pair were used as one thing.

## M. Serif's PhotoPlus videos — read, with a verdict each

WEBcreator's register needed two passes because its first was written off
video *titles*. JAN-226 was written to avoid repeating that: the counting half
landed with the register, and JAN-784 did the reading half before any build
phase, so the register is written once rather than twice.

Measured on this machine, off caption content rather than titles: **372** unique
video ids have captions on disk (702 files — every video lands twice, as
`<id>.en.json3` and `<id>.en-orig.json3`, same content, so the set is
de-duplicated by id); **97** mention PhotoPlus; **88** have PhotoPlus as their
subject; **61** of those carry ≥2,500 caption characters, i.e. are real
tutorials rather than promos. **300,741 characters** of caption text in the
subject set. The card budgeted for 8 videos; it was 88.

**This section has no box.** The reading is done, and what it found lives in
**A**–**K**, where a box can be ticked by code. What is left here is the
ledger: every one of the 88 gets exactly one verdict, under *Matched* or under
*Declined*, and is named there. Because the ledger is the deliverable it is
checkable rather than asserted — every id is in backticks, so pulling
`` `[A-Za-z0-9_-]{11}` `` out of this section and comparing it against the 88
both ways round is the check: nothing missing, and nothing cited that is not
one of the 88 or one of the nine. A few ids are then referred to again outside
their verdict group, where one video explains another.

**Nine more ids were adjudicated**, listed at the end. They are *not* part of
the 88: the subject rule needs PhotoPlus named in the first 250 characters or
named three times, and these name it once or twice, in the middle. Eight turned
out to be PhotoPlus tutorials the counter missed; one is a different product.

### What the reading changed

Four things, none of which a title pass would have found:

1. **K claimed "X8 has none at all" about layer groups. It is wrong**, and
   X8's own promo is the witness: *"easily create new layers or layer groups"*
   (`2WC0JceVHho`). The tick was real — PAINTcanvas does composite a group as a
   unit — but it was filed under *beyond X8* when it is plain parity, so it has
   moved to **C** and kept its case.
2. **H named the wrong gaps.** It listed CMYK, indexed colour and duotone, and
   X8 has none of those either. Rewritten against the guide and the two Lab
   tutorials among the nine; see the box.
3. **New open boxes** that nothing in the first pass had: a Macros tab and
   user-definable shortcuts in **A**; animations and batch processing in **B**;
   Clip to Layer Below and the Reveal All / Hide All mask commands in **C**;
   Makeover Studio and PhotoFix's own masking in **D**; a Layer Effects library
   in **E**; non-destructive crop in **F**; and Scratch Remover in **G**. How
   many that is, and what it does to the totals, is `parity-counts.py`'s to say
   and not this page's. Two are carried by the X8 video itself — the crop and
   Makeover Studio — one by the guide's own retouch list (Scratch Remover), and
   the rest by rule 2, which is why every one of them names its witness.
4. **Filter layers turned out to be the most-demonstrated feature in the set**,
   by a distance. The box in **E** was already open; it is now the best-evidenced
   box in the register, and worth building before anything else in **E**.

The precedence rule at the head of this file was re-checked and stands: the
spoken version spread reproduces exactly — X3×10, X4×2, X5×11, X6×9, X7×7 and
**X8×1** — off the same raw, un-de-duplicated caption flattening its 300,741
characters came off. (De-duplicating first undercounts X5 by two and X6 by one,
because the repeated ASR line is where the version gets named. Worth knowing
before anyone re-measures and thinks the preamble drifted.)

### Matched — the video demonstrates something a box above covers

- **A, the window and its chrome.** Five workspace tours, which between them
  are the best description of X8's furniture outside the guide: `RE4zKqHtRcQ`,
  `lbEx81rbWdo` (the seven studio tabs by name), `4sW5xL0OxEE` (X8-era: tabs
  float and re-dock with snapping, hidden tabs switched on), `I7xuRDPqBmA`,
  `5ON9j4MmypQ`. All four of the workspace-preset details in A's second open
  box come from these.
- **B, opening and saving.** `_bD1BIZMqkQ` matters more than its subject
  suggests: the Edge Library resources it opens are *layered `.spp` files, one
  element per layer* — which is to say they are the 40 Serif-shipped assets in
  `~/.local/share/justapps/` that B's biggest open box says cannot be opened.
  The video is a demonstration of the gap. `gvALqq8xjt0` is the export
  optimiser, matched to **I**.
- **C, layers, masks and blending.** `3S7QzLsfJik` and `pmsJbKEOZRk` (one
  script, two uploads) are the canonical layers tour and the source of the
  layer-groups correction above; `XdWU76k3Oic` among the nine is a third cut of
  it. `e527S-is-jg` is blend modes, including arrow-key browsing with live
  preview. `mE8b6UqWcIQ` is where Clip to Layer Below comes from, and
  `sZ1H8nLu-sU` is what dates it — a video *about working around its absence in
  X4*, which puts its arrival in X5. `wdxXgUlsv-U` and `S8U00gKD4Yc` are
  mask-painting recipes. `G1vNIcNOTcE` (X8-era) puts a blend mode on an
  adjustment layer.
- **D, image adjustments.** PhotoFix, four cuts of one script and the fullest
  single source on it: `V1PHl6wOydc`, `Oe89gINXDLY`, `KwoXqa0NAmc`,
  `SCidmEc51TU` — saveable filter profiles, split-screen, per-filter
  enable/disable, and PhotoFix's own retouch set. Curves: `tdbMv7SlFyQ`
  (per-channel, histogram behind the curve), `Ubk5mVP3ddo` and `hMbp4JOfTFk`
  (the adjustments tab's preset lists and Add Preset). Black and white, six
  cuts: `bvEK1S6VP98`, `Vy6lnKw2z_E`, `ogVLUJSaczk`, `7RmDhfZg92s`,
  `7oNg_QFvFaA`, `l3t2PS2x9D0`; plus `aHtgN7YTDsI` for Black and White Film's
  seven per-colour sliders and the gradient map. `gz8jkgv_uVk` is Lens
  Correction Studio, and it matches more of the shipped dialog than D's two
  ticks say: distortion, chromatic aberration, vignette *with a midpoint*, and
  vertical and horizontal perspective are all in `lens_correction` already.
  `oR_LBgu_iDY` is per-channel curves plus a burn-tool vignette by hand.
- **E, image effects.** Filter gallery: `cYlBBivp7d4`, `AFcY1ttgePY`,
  `1chQvByhyr4`. `QMWAayopxRc` (X8-era) is Depth of Field with a draggable
  focal path — matched to the Distort group tick, and `paint.py` does have the
  effect with a tilt-shift band. `b2CpvACIS-M` is Warp Studio, matched to
  Liquify Studio. `AgC_GA6Kt1A` is the Layer Effects tab. `eFGtDZdfbmU`
  (X8-era) is text with a drop shadow off Layers ▸ Effects. `Qkv3Udnj2DA` is a
  textures-and-overlays content pack, and names Image ▸ Adjust ▸ Negative Image
  and Refine Border → Extract on the way past.
- **F, manipulating images.** Selections: `t1dDZxXi5qY` (the fullest — Modify
  Selection with feather/smooth/contract/expand and a preview mode, QuickShape
  selections, Colour Range, the selection brush), `3YITip2LL5E`, `rBidld7PxC4`.
  Cutout Studio, four cuts: `WyGcoHF5FX4`, `tGVnENQRhVs`, `UGoDoXiV2mQ`,
  `0UG_vghBJAU` (X8-era: resizable, three preview modes, marching-ants toggle).
  Quickstarts that cover the whole arc: `ycdIFAO5UHQ`, `8Opq6ubxZaQ` (X8-era),
  `2jiutzJSKvw`. `ITtAIRbyyQk` and `6PKZkKTci4A` are where non-destructive crop
  comes from.
- **G, painting, drawing and text.** Clone and repair: `EfokccVJGdk` (and the
  Scratch Remover box), `F-wrpG4HsB4` (clone opacity, use-all-layers, pick-up
  preview), `OzKAaXF3W50`, `r3iVpG9-SLc` and `RlCD9FiIOvs` (one script, two
  cuts; the Aligned checkbox). Text: `nVUIpjyL6LU`. Retouch by hand:
  `OTq_7HTTXI4`. Makeover Studio: `dnfzNSA44PE`, `bw5J8xusBTo`.
- **B's merge tick.** HDR merge, one script and a re-recording: `fo_DHiBpdz4`,
  `2ktWhvkfMl8` — EV editing for scans, align-images, infer-film-response, and
  a 16-bit output checkbox, which is more detail than the tick carries.
- **J, X8's own new features.** `2WC0JceVHho`, the one video about the target
  version. It corroborates nine of J's bullets nearly word for word and adds
  two the guide's pp. 3–5 list does not name as such: **high-DPI support** and
  the **Information tab** (which **A** already ticks as the Info dock). Its
  closing promise — print different image sizes, multiple images over multiple
  pages, and whole albums — is the strongest single statement of **I**'s print
  gap, and it is X8 saying it.

### Declined, with the reason

- **Wrong product.** `JRQ_dQBFHyw` is a WebPlus X7 workspace tour;
  `0x-bNk76CjQ` and `Qf8HjNE2LlQ` are the PagePlus X7 tour, one script uploaded
  twice. PhotoPlus appears in each only as the host application's *"Edit in
  PhotoPlus"* picture hand-off. They are in the subject set because ASR spells
  the sibling products apart and inconsistently ("web plus", "one-plus",
  "WordPress"), so the per-product counter under-counts the real subject and
  PhotoPlus wins on a tie. A counting artefact, not a source.
- **Superseded before X8 — the control was moved or replaced.** `CuWhLu44-Vg`
  is X3's Extract dialog with its edge marker, edge eraser and edge cleaner;
  X8's answer is Cutout Studio, which **F** ticks. `F-kXQJumhas` is X3's Quick
  Fix Studio; X8's answer is PhotoFix, which **D** ticks. `5asov7YYpSU` is X3's
  Instant Artist, which does not survive into X8 at all — neither the guide nor
  the X8 video knows the name. Declining these is the precedence rule doing its
  job: they are real PhotoPlus behaviour and they are not X8 behaviour, so
  building them would be building the ancestor.
- **Out of scope here — Organizer and Photo Projects, see L.** `Rp5EKBxPhYo`
  and `7k7gtFFyXNI` (one script, two uploads) are a full Organizer tour;
  `9e1OF3bZ0mE` and `Po8aoLaLEk8` are Organizer promos. All four are the
  application **L** declines as a whole second app, and they sharpen B's
  "Organizing photos" open box rather than add to it. Photo Projects — photo
  books, cards, collages, scrapbooks, calendars — go the same way, and go
  further: X8 does not ship them either.
- **Promo, read for intent; contributed a named box or nothing.**
  `A0FBv46J1v0` (X5), `aPFQvDvBZfc` (X4), `LSFf1uYgNbc` (X3), `k9ryjylFA9c`
  (X5), `0tQivE3Drko` (X5), `cdCRMYZxIM4` (X5), `1McyzVEUzB0` (X5),
  `rnnHDCRP5gw` (X6), `prAbg9uehm0` (X6), `CrxoIOqHOsI` (X6), `posidZRoDQg`
  (X6), `3w9Lk3SYfR8` (X7), `oj_VRbfU7Wg` (X7), `W7I4C8GqOZs` (the cut-down
  *Essentials* edition).
  These are where the macros, batch-processing and Lab-mode boxes come from and
  most of the raw intent; the X5 promo alone is the only witness for assignable
  keyboard shortcuts. `0tQivE3Drko` describes Vibrance in exactly the terms
  `test_vibrance_spares_the_already_saturated` asserts, which is a useful
  confirmation that the tick is measuring the right thing. Where they only
  recite features already ticked — and most of them mostly do — they are
  declined as marketing rather than counted as evidence.
- **Testimonial, no behaviour.** `xJfYotsghSE`, a working photographer. It
  demonstrates nothing, and it is the clearest statement of intent in the set:
  Hasselblad 3F converted to DNG and Canon raw opened *directly*, a graphics
  tablet, and adjustment layers recorded as a macro to reproduce a film look on
  demand. All three are open boxes above (**D** raw, **G** pressure, **A**
  macros); none is a new one.

### The nine ambiguous ids, adjudicated

- `731CLAW6jZQ` — **PhotoPlus.** Boosting colour in **Lab mode**: Image ▸
  Colour Mode ▸ Lab 16 Bits/Channel, then curves with a Lightness / a / b
  channel drop-down. The load-bearing one of the nine; it rewrote **H**.
- `qxWZPMefR2s` — **PhotoPlus.** Black and white in Lab mode, desaturating with
  HSL to keep the tone a greyscale conversion would lose, then curves on the
  Lightness channel alone. Second independent witness for Lab and 16-bit.
- `JGQ38Vv1hlM` — **PhotoPlus.** The fullest layer-mask tutorial on the
  machine: mask from a feathered freehand selection, the same mask applied
  automatically to an adjustment layer added while the selection is live, then
  painting black and white on it. Matched to **C**.
- `XdWU76k3Oic` — **PhotoPlus.** Layers basics; a third cut of the
  `3S7QzLsfJik` script. Matched to **C**, nothing beyond it.
- `lT2MEI0iw70` — **PhotoPlus.** Tilt-shift by hand: merge, duplicate, convert
  to filter layer, Gaussian blur, Layers ▸ Mask ▸ Add ▸ Hide All, paint to
  reveal. Confirms the filter-layer and hide-all boxes from a second angle.
- `iBr-du1n2qQ` — **PhotoPlus.** Text layers, Alt+0169 for the copyright
  symbol, and the warning that layer opacity hits the photo if the wrong layer
  is selected. Matched to **G**.
- `v6gLz7mWunQ` — **PhotoPlus.** Red eye, and it adds something **G**'s tick
  does not carry: the tool has two modes, click once for automatic detection or
  drag an ellipse round the red area.
- `duVvoBA8Hyg` — **PhotoPlus.** Colour popping. Technique over an adjustment
  layer and its mask; no feature not already above.
- `Q4RiUElH8nw` — **declined: wrong product.** A WebPlus workspace tour.
  PhotoPlus appears once, as WebPlus's *"edit in PhotoPlus"* picture hand-off
  beside PhotoLab and Cutout Studio. Same cause as `JRQ_dQBFHyw`.

So the subject rule is slightly tight and slightly leaky in opposite
directions: it let three sibling-product tours in because ASR mangles the
sibling's name, and it kept eight real PhotoPlus tutorials out because they
name the product once, in the middle. The 88 is the right order of magnitude
and the wrong 88 by about four either way. Worth knowing before the forum pass
in **N** reuses the same rule.

## N. The forum's PhotoPlus topics, all 23, triaged

`~/.local/share/paperclip-tools/serif-forum/forum-corpus.json` holds 390
topics. **23** are PhotoPlus: **130 posts, 45,386 characters**. Small beside
WebPlus's 123 topics, so this was hours rather than days — but it is the only
source that says what users actually *asked for*, and JAN-677 found it produced
real register lines for WEB rather than confirmations. JAN-785 read all 130
posts and this is the result.

**One verdict per topic, and the verdict names its evidence.** Every row was
read against the post it came from; every "already satisfied" was checked
against `paint.py` and not against memory, because a register that confirms
what somebody remembered is the fault this file exists to prevent. Where the
check found the claim true of this app too, the row says so in those words.

| topic | the forum's claim | verdict | evidence |
| --- | --- | --- | --- |
| **t94** | *"PhotoPlus X5 still serves me well along with PhotoPlus Organizer"*, and three more users naming the Serif app they still open | **declined — lineage, not a request** | No claim to test. Kept for one fact: Organizer is PhotoStack under the name it had before X8, which is **L**'s subject |
| **t242** | a transparent PNG used as a shape mask — how do you get a *second* photo into the shape's hole? | **satisfied, by one of the thread's two routes** | Magic-Wand the shape, then Add Layer Mask from the selection: both ticked (`test_magic_wand_selects_by_colour`, `test_mask_from_selection`), so the workflow completes. The other route — Ctrl-click the thumbnail for a selection of the layer's opaque pixels — is missing, and is a new open box in **C** |
| **t269** | PhotoStack will not shut down, holds 25% of a CPU, and its icon then does nothing | **declined — PhotoStack** | **L**. A photo organizer, not an editor |
| **t272** | **a layer mask right on screen and half-ignored in the exported JPEG** | **already satisfied, by construction — and now pinned** | The display and every write call the same `composited()`, so there is no second flattener to disagree with the first. New tick in **I**, driving the forum's own shape rather than arguing it: `test_the_screen_and_the_exported_file_are_the_same_composite`. The thread's other half — what the three mask icons do, and shift-click to disable one — is a new open box in **C** |
| **t407** | font, size, weight and colour reset on every new text layer; twenty-odd titles, four changes each, and the thread confirms there is no way to set them up front | **real gap — cross-cutting, so noted not owned** | True here: every text layer starts from literals in `mousePressEvent`. This is WEBcreator's item **X-3**, reported in all five Serif apps, so the mechanism is the suite's. New open box in **G**, which says exactly that |
| **t447** | *"I try to use the eraser tool but the cursor remains as a block"* — a tool that does nothing and says nothing | **real gap, and worse here than in X8** | X8's cause was a locked layer, which this app does not have. Measured here instead: a brush stroke on an adjustment layer writes red into an image the compositor never draws, spends an undo slot, and changes the picture by nothing — no cursor change, no status line, no refusal. The thread's helper names the behaviour we owe: *"I would expect the cursor to be a 'Not Allowed' symbol."* New open box in **G** |
| **t453** | two A4 photos side by side on one A3 sheet | **real gap ×2 — the topic that lands on the most open boxes at once** | Triaged when printing was open; JAN-787 ticked it in **I** in the meantime, so what is left is the clipboard (**C**, new) and a way to move a layer (**C**, new), plus the one-document-at-a-time gap in **B** that **I**'s own note names. Canvas Size, the thread's own first step, is ticked |
| **t507** | the Standard Eraser's circle is hard to see on some images — can its colour or its thickness be changed? | **real gap, one step behind the one reported** | `Qt.CrossCursor`, set once in `__init__`, for every tool at every size the spin box offers from 1 to 200 px. There is no circle here to recolour. New open box in **G** |
| **t596** | a silent command-line install carrying a serial, across 150 machines | **declined — not the app** | Deployment of a licensed Windows product; the thread's own answer was the licence terms. PAINTcanvas has no product key to pass |
| **t630** | extend a group photo sideways to put back someone cropped off at the edge | **satisfied as the thread resolved it; the literal wish declined** | Its answer is Cutout Studio twice and then the Clone tool, all three ticked — though the paste and the reposition in the middle of it are the two new **C** boxes. The literal question, *"will this extend beyond the limits of the larger picture"*, was answered **no** in X8 as well, so content-aware extend is a **K** candidate and not an X8 parity line |
| **t655** | a sphere montage; the notes are long lost and the thread's only answer is a Photoshop video | **real gap — small** | Effects ▸ Distort holds Motion Trail, Twirl, Depth of Field and Liquify; a sphere is the one classic warp absent, and Liquify can be driven there by hand. New open box in **E** |
| **t699** | is the PhotoStack tag hierarchy a file you can carry to a new PC? | **declined — PhotoStack** | **L** |
| **t707** | brush tips fail to save, one error dialog per tool, and the Brush tools crash; the fix costs *"my keyboard shortcuts and toolbar modifications"* | **two findings, neither of them the one reported** | The `.tbr` fault is X8's own per-tool AppData state, which this app does not keep and cannot reproduce. What the topic *proves* is that X8 had customisable shortcuts and toolbars worth a user's distress at losing: shortcuts and *reset user settings* are both new open boxes in **A**; customisable toolbars was already one and is now ticked (JAN-792) |
| **t744** | PhotoPlus X5 stops launching on Win 11; Visual C++, a factory reset and the System File Checker all fail; a clean Windows install fixes it. 32 posts, the longest topic in the set | **declined as platform — one line salvaged, one more confirmed** | Windows rot, with a sub-thread about an external DVD drive. Post 17's *"Graphic filter not found"* on Save cannot arise here: the save is Qt's own image writer, not a separately-installed filter. The factory reset three people reach for is the **A** box above |
| **t758** | a reinstall with the wrong product key; and *"the UI fonts and toolbars are microscopic to the point where they are unusable"* on a Win 11 laptop, compatibility mode no help | **one declined, one real gap** | Keys and compatibility mode are not ours. The HiDPI half is: chrome fonts set with `setPixelSize`, and the only zoom in the app is the guide viewer's. The thread's answer was third-party registry tweaks. New open box in **A** |
| **t811** | alt-click then click used to stamp a clone and now will not | **satisfied — and the thread's fallback is a gap** | Clone with a Ctrl-click source is ticked (`test_clone_tool_present`); the user wanted a stamp and the right answer is brush strokes, which is what this app does. Resolved in-thread by a reinstall. Nine posts of it, though, are two helpers talking him through copy, paste-as-new-layer and move — the two new **C** boxes — so the thread cannot be followed here at all |
| **t861** | batch-resizing scanned negatives fails with *"The parameter is incorrect"*, whatever adjustment is chosen | **real gap — and not the bug reported** | There is no batch processing at all: `batch` occurs once in `paint.py`, in a comment about brush dabs. New open box in **B** |
| **t868** | is v18.0.0.15 the last X8 patch? | **declined — no claim** | It is |
| **t1030** | PhotoPlus unobtainable, Starter Editions dead; and *"I mostly use it for colourising comics, using the Select and Fill functions, and I haven't found those anywhere else"* | **already satisfied — and now ticked** | Availability is not ours. Select-and-fill colourising is, and it works: new tick in **H**, measured |
| **t1183** | a 1920×1080 grid re-divided from one subdivision to two, whose subdivision lines are then too faint to see | **real gap, two levels behind the one reported** | There is no grid on this canvas, no ruler, no guide and no snapping; every `grid` in `paint.py` is a NumPy mesh or a Qt layout. New open box in **A** |
| **t1186** | *"particularly I like photo adjust and photo fix for ease of use"* — a long-term X5 user shopping for a modern one-touch equivalent and being sent to Affinity and Photoshop Elements | **already satisfied, and the most useful confirmation in the set** | PhotoFix Studio and PhotoFix Auto are both ticked (`test_photofix_studio_runs_a_pass`, `test_photofix_auto_proposes_settings`). The one topic that says plainly which X8 feature a user of thirteen years would not give up, and the register already had it |
| **t1206** | where is the X5 product key? | **declined — not the app** | Help ▸ Registration Wizard, on the old machine |
| **t1224** | how do you colourise a black-and-white photograph? Nobody in nine posts can name an in-app answer; the thread settles on MyHeritage, Canva and ChatGPT | **real question, answered — by the same new tick as t1030** | **H**, and it is worth noting that the thread's own fallbacks all failed on their test image while the in-app route keeps the photograph's tones to within 1.2 of 200 |

**Count.** Twenty-three topics, twenty-three verdicts: **9 real gaps**, **7
already satisfied** (two of them now carrying a tick that did not exist before,
and two more satisfied only along the route the thread did *not* take), and **7
declined** — four because they are about installing, licensing or patching a
Windows product rather than about an editor, two because they are PhotoStack,
and one because it contains no claim.

**What it was worth.** JAN-677 predicted the forum would produce new register
lines for WEB rather than confirmations, and it does the same here: the boxes
this triage added sit in **A**, **B**, **C**, **E** and **G**, and the ticks in
**H** and **I**. `python3 tools/parity-counts.py --app paint` has the
arithmetic, as always.

Two of them are the kind of finding no amount of re-reading the guide would
have produced, because the guide has no chapter for a thing being *absent*:

1. **A layer's pixels cannot be moved** — no Move tool, and no translation term
   in Free Transform's matrix. Three separate topics (t453, t630, t811)
   describe a workflow that stops dead on it, and the guide pass had recorded
   only the symptom one level down, as a `.spp` reader note about layer offsets.
2. **There is no clipboard** — and `CONTROL_HINTS['edit']` says *"Undo, the
   clipboard, and the current selection"* on hover, so the app promises it. The
   same three topics reach for Ctrl+C and Ctrl+L by name.

Together they are why three of the twenty-three topics describe something
PAINTcanvas cannot do at all, in threads whose helpers considered the matter
too obvious to dwell on.

And one is a correctness finding rather than a missing feature: **t447's silent
tool**, measured above, where a brush on an adjustment layer spends an undo slot
to change nothing and tells the user nothing. A locked layer — X8's cause — does
not exist here, so no reading of the guide could have found it; it took a user
describing the symptom.
