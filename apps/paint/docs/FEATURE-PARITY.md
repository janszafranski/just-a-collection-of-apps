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
PhotoStack X8, the bundled sibling, which is a whole second application and is
*not* folded in. Section **M** is the one source still unread, with the card
that will; section **N** is the forum, read and triaged by JAN-785, and the
boxes it produced are folded into **A**–**K** above it.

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
`QT_QPA_PLATFORM=offscreen`. Two cases need Jan's `.spp` corpus and step aside
with a reason when it is absent; on this machine both ran.

**What offscreen cannot say.** With no compositor, anything about where a
*window* lands is untestable, so no box below claims a window position.

---

## A. The window and its chrome  (guide ch. 1, p. 1)

- [x] The application window builds, with every menu, dock and panel wired —
      `test_window_builds`
- [x] A menu for each of the guide's working chapters: File, Edit, Image,
      Adjust, Filter, Select, Layer, Effects, View, Help —
      `test_menu_bar_chapters`
- [x] A tool palette with the guide's tools on it — `test_tool_palette_populated`
- [x] Every tool carries a label and a glyph, so it can be found —
      `test_every_tool_has_a_label_and_a_glyph`
- [x] Dockable tabs (Layers, Colour, Info, History) — `test_docks_exist`
- [x] Quick Start and User Guide both reachable from Help, as guide ch. 1
      "Installation" promises — `test_help_offers_both_guides`
- [x] The JAN-204 theme rule: flat, follows light/dark on its own, with a
      three-way View ▸ Appearance override — `test_appearance_override_present`
- [ ] Customisable toolbars and palettes (guide p. 7). The docks can be moved
      and pinned; which *controls* sit on them is fixed.
- [ ] A Studio-style workspace preset the user can save and restore by name.
- [ ] **Customisable keyboard shortcuts.** Every shortcut in `build_menu` is a
      literal `QKeySequence` — there is no table to edit and nowhere to edit it
      from. Not in the guide's feature list, which is why the guide pass missed
      it; the forum's t707 has a user who lost *"my keyboard shortcuts and
      toolbar modifications"* resetting X8, so X8 had both and both were worth
      losing sleep over.
- [ ] **The chrome does not follow the desktop's font scale.** Several chrome
      fonts are set with `setPixelSize` — 10, 11, 18 and 34 px — which is a
      count of device pixels and ignores the desktop's text size entirely, and
      the only zoom anywhere in the app is the guide viewer's own (Ctrl +/−,
      with a percentage readout). The forum's t758: *"the UI fonts and toolbars
      are microscopic to the point where they are unusable"* on a Win 11
      laptop, with compatibility mode no help. The answer the thread settled on
      was third-party registry tweaks.
- [ ] **Reset user settings.** `QSettings` holds the window geometry, the dock
      state, the right-hand pin width and the startup-screen tick, and there is
      no way to clear them from inside the app. The forum's standard first
      answer to *any* broken PhotoPlus is X8's own: hold Ctrl at launch and tick
      *"Also delete local settings files"* (t707, and t744 where it is tried
      three times). A saved layout that will not build is a layout you cannot
      get out of.
- [ ] **A grid, and rulers and guides with it.** There is no grid on this
      canvas, no ruler, no guide and no snapping — every `grid` in `paint.py`
      is a NumPy mesh or a Qt layout. The forum's t1183 is a user laying out a
      1920×1080 canvas on a grid with subdivisions and wanting the subdivision
      lines less faint, i.e. two levels past the line this register does not
      have at all.

## B. Opening, Saving and Organizing  (guide ch. 2, p. 9)

- [x] Startup Assistant, and it is reachable again afterwards (p. 10) —
      `test_startup_assistant_reachable`
- [x] Starting from scratch at a chosen size (p. 12) — `test_starting_from_scratch`
- [x] Saving a layered document and getting the stack back — names, opacity and
      blend mode intact (p. 18) — `test_project_roundtrip_preserves_the_stack`
- [x] Placing an image into an open document, as its own layer (p. 19) —
      `test_placing_an_image_adds_a_layer`
- [x] An asset library to open from — `test_open_from_library`
- [x] Merge several photos to a panorama, and several exposures to HDR —
      `test_merge_to_panorama_and_hdr_offered`
- [x] `.spp` is matched case-insensitively, so Jan's own `passports.Spp`
      is visible to the file filter — `test_spp_suffixes_are_matched_case_insensitively`
- [x] A pre-X3 `.Spp` opens, layer by layer, at canvas size —
      `test_spp_reader_reads_a_pre_x3_serif_document`
- [x] An X3-or-later `.spp` is declined by name, saying which container it is
      and what to do instead, rather than opening an empty window —
      `test_spp_reader_declines_the_x8_container_by_name`
- [ ] **Open an X8-era `.spp` at all.** This is the biggest single gap in the
      register and it was mis-stated before this pass. Measured over all **45**
      `.spp`/`.Spp` files on this machine: **3 open** — two synthetic fixtures
      and Jan's pre-X3 `passports.Spp` — and **42 do not**. Of those, 41 are
      "PhotoPlus X3-or-later, saved in Serif's newer SerifXML container", which
      the reader in `serif-linux` does not implement, and one is damaged. X8
      *is* X3-or-later, so every Serif-shipped layered asset in
      `~/.local/share/justapps/` fails to open. Needs the SerifXML container
      reader, which is work in `serif-linux` and not in this app.
- [ ] `.psp` / `.pspimage` import (184 + 45 files in `~/psp-archive`). A
      different product and a different reader — PaintShop Pro, via
      `paintshop-pro-linux` — and a separate line on purpose, because the card
      calls that archive "Jan's own images as the corpus" and it is not Serif's
      format.
- [ ] Getting images from TWAIN/WIA devices (p. 17). Windows-only interfaces;
      the Linux equivalent is SANE. Declined as written, open as *scanner
      acquisition*.
- [ ] Using plugins (p. 19) — Photoshop-plugin hosting. No counterpart.
- [ ] Organizing photos (p. 20). The guide's answer is PhotoStack; see **L**.
- [ ] **Batch processing a folder of files.** None: the word `batch` occurs once
      in `paint.py`, in a comment about brush dabs. Every adjustment, filter and
      resize in **D**–**F** applies to the open document and nothing else. The
      forum's t861 is a user batch-resizing scans off an Epson V850 and hitting
      *"The parameter is incorrect"*, whose workaround — open, save, close, once
      per file, before the batch will take them — is only a workaround because
      the batch itself exists to be rescued.

## C. Layers, Masks and Blending  (guide ch. 3, p. 21)

- [x] Add and delete a layer (p. 22) — `test_add_and_delete_a_layer`
- [x] Duplicate a layer — `test_duplicate_a_layer`
- [x] Reorder a layer in the stack (p. 24) — `test_reorder_a_layer`
- [x] Merge down (p. 25) — `test_merge_down_collapses_two_into_one`
- [x] Layer opacity, honoured in the composite and not merely stored (p. 26) —
      `test_opacity_is_honoured_in_the_composite`
- [x] Layer visibility — `test_hidden_layer_leaves_the_composite_alone`
- [x] Add a mask, and apply it to the pixels (p. 28) — `test_add_a_mask_and_apply_it`
- [x] A mask from the current selection (p. 29) — `test_mask_from_selection`
- [x] A black mask hides the layer, i.e. masks are composited —
      `test_a_black_mask_hides_the_layer`
- [x] The guide's blend-mode set, de-duplicated (p. 30) —
      `test_blend_mode_count_covers_the_guide`
- [x] Multiply darkens and Screen lightens, through the real compositor —
      `test_multiply_darkens_and_screen_lightens`
- [x] The four non-separable modes (hue, saturation, colour, luminosity)
      transfer luma per the W3C rule, rather than blending channel-wise —
      `test_non_separable_blends_respect_luminosity`
- [x] X8's two added modes are present *and* arithmetically right: Linear Burn
      darkens through `blend_arrays` rather than merely appearing in the list —
      `test_x8_linear_burn_and_linear_light`
- [x] Every case in `test_parity.py` is cited by some box here, and every case
      cited here exists — checked both ways round rather than asserted —
      `test_every_case_is_cited_and_every_citation_exists`
- [ ] Layer offsets: a layer smaller than the canvas is placed at the top-left
      rather than at its stored position. `spp_document` already reports this
      as a note — "PhotoPlus's own layer offset has not been found" — so the
      app knows it is wrong and says so.
- [ ] **A layer's pixels cannot be moved at all, and this is the biggest thing
      the forum found.** There is no Move tool among the rail's 26, and
      `build_transform` — the whole of Free Transform's matrix — takes a scale,
      an angle and a skew and **no translation**, so its nine handles can make a
      layer any size and any angle at any shear and cannot shift it one pixel
      sideways. The guide pass recorded the symptom one level down (the layer
      *offset* box above) and missed the cause. Three forum topics describe a
      workflow that needs it and stops dead here: t453 (*"Use the Move tool to
      reposition the new layer as required"* — two A4 photos side by side on
      A3), t630 (*"Paste this onto the larger image, suitably positioned and
      sized"*), t811 (*"The new Layer can be moved to wherever you want it"*).
- [ ] **The clipboard.** The Edit menu holds Undo and Redo and nothing else —
      no Cut, no Copy, no Paste, no Paste as New Layer — and `paint.py` never
      touches `QApplication.clipboard()`. The app's own hover text says
      otherwise: `CONTROL_HINTS['edit']` reads *"Undo, the clipboard, and the
      current selection"*, so this is a promise on screen with nothing behind
      it, which is the JAN-727 fault as much as a missing feature. The same
      three topics as the box above reach for Ctrl+C and Ctrl+L by name, and
      t811's whole thread is two helpers talking a user through a copy/paste
      that cannot be performed here.
- [ ] **A selection from a layer's own transparency.** Ctrl-clicking a layer
      thumbnail to get a selection of its opaque pixels — the first thing
      t242's helper reaches for, and the quickest route to the register's
      already-ticked mask-from-selection. The Magic Wand gets there on a flat
      shape, which is the other half of the same answer, so t242's workflow does
      complete; what is missing is the exact one-click route and the only one
      that is reliable on an anti-aliased edge.
- [ ] **Disabling a mask without deleting it, and the mask/layer link.** A
      mask can be added, edited, applied and deleted; it cannot be switched off
      and left in place, and nothing links it to the layer's position (there
      being no position — see above). t272's author fixed his export by
      shift-clicking one of *"three icons: a white box with overlapping circle
      and square, a chain link, and a plain white box"* and then asked what he
      had disabled. All three are missing here.

## D. Making Image Adjustments  (guide ch. 4, p. 31)

- [x] The Adjust menu carries the guide's own list (p. 32) —
      `test_adjust_menu_carries_the_guide_list`
- [x] Greyscale — `test_greyscale_flattens_the_channels`
- [x] Invert, and it is its own inverse — `test_invert_is_its_own_inverse`
- [x] Sepia — `test_sepia_warms_a_grey`
- [x] Brightness — `test_brightness_lightens`
- [x] Contrast — `test_contrast_pushes_the_ends_apart`
- [x] Levels: black point clips the dark end (p. 33) —
      `test_levels_clips_the_black_point`
- [x] Levels: gamma lifts the midtones — `test_levels_gamma_lifts_the_midtones`
- [x] Curves: an identity LUT is a true no-op — `test_curves_identity_changes_nothing`
- [x] Curves: an inverting LUT inverts — `test_curves_inversion_lut_inverts`
- [x] Hue shift — `test_hue_shift_moves_the_hue`
- [x] Saturation — `test_saturation_to_zero_is_grey`
- [x] Vibrance, and it spares the already-saturated — which is the whole
      difference from Saturation and the reason X8 ships both —
      `test_vibrance_spares_the_already_saturated`
- [x] Threshold — `test_threshold_is_two_valued`
- [x] Posterize — `test_posterize_reduces_the_level_count`
- [x] Colour temperature, both directions — `test_colour_temperature_warms_and_cools`
- [x] Colour balance — `test_colour_balance_moves_one_axis`
- [x] Channel mixer, full 3×3 (p. 34) — `test_channel_mixer_swaps_channels`
- [x] Channel mixer's monochrome mode — `test_channel_mixer_mono_flattens_the_channels`
- [x] Shadow / Highlight — `test_shadow_highlight_lifts_the_shadows`
- [x] Selective Colour, by CMYK percentages per colour family —
      `test_selective_colour_nudges_one_family`
- [x] Gradient Map — `test_gradient_map_recolours_by_luminance`
- [x] Auto Contrast and Equalize — `test_auto_contrast_and_equalize_run`
- [x] Adjustment layers are non-destructive: the pixels underneath do not
      change, only the composite does (p. 35) —
      `test_adjustment_layers_are_non_destructive`
- [x] Every adjustment-layer type in the submenu builds a working adjustment —
      `test_every_adjustment_layer_type_builds_a_callable`
- [x] PhotoFix studio (p. 43) — `test_photofix_studio_runs_a_pass`
- [x] PhotoFix Auto proposes settings — `test_photofix_auto_proposes_settings`
- [x] Lens correction keeps the frame (p. 41) — `test_lens_correction_keeps_the_frame`
- [x] Lens correction's vignette darkens the corners —
      `test_lens_correction_vignette_darkens_the_corners`
- [x] Lens Correction Studio is reachable — `test_lens_correction_studio_reachable`
- [ ] **Adjusting raw images (p. 38).** No raw support of any kind: no raw
      decoder, no `.dng`/`.cr2`/`.nef` path, no raw dialog. A whole guide
      section with nothing behind it, and the largest gap in chapter 4.
- [ ] Adjustment layers restricted by a mask — the layer takes a mask, but the
      adjustment applies to the whole composite below it.

## E. Adding Image Effects  (guide ch. 5, p. 47)

- [x] The Filter menu carries the guide's list — `test_filter_menu_carries_the_guide_list`
- [x] Gaussian blur actually softens an edge — `test_gaussian_blur_softens_an_edge`
- [x] Unsharp mask — `test_unsharp_mask_keeps_the_size`
- [x] Median / Despeckle removes a hot pixel — `test_median_removes_a_single_hot_pixel`
- [x] Find Edges marks the edge and leaves the flat alone —
      `test_find_edges_marks_the_edge_and_not_the_flat`
- [x] Surface Blur is edge-preserving — it moves a pixel at a hard edge *less*
      than a Gaussian of the same radius, which is the only thing that
      distinguishes the two — `test_surface_blur_is_edge_preserving`
- [x] Add Noise, monochrome — `test_add_noise_mono_is_monochrome`
- [x] Add Noise, colour — `test_add_noise_colour_is_not_monochrome`
- [x] Filter Gallery (p. 53) — `test_filter_gallery_reachable`
- [x] All eight 2D layer effects render (p. 56) — `test_2d_layer_effects_all_eight_render`
- [x] Bevels & edges, Distort and Textures effect groups —
      `test_effects_menu_has_bevels_distort_and_textures`
- [x] A Warp Studio counterpart — Liquify Studio (p. 59) —
      `test_warp_studio_counterpart_is_reachable`
- [x] Lens flare — `test_lens_flare_adds_light`
- [x] Defringe / matting keeps the frame — `test_defringe_matting_keeps_the_frame`
- [ ] **Filter layers (p. 48).** Filters apply destructively to the active
      layer. The guide's filter *layer* — a filter that sits in the stack and
      stays re-editable, the way the adjustment layers in **D** already do — has
      no counterpart. The adjustment-layer machinery is the obvious place to
      build it.
- [ ] **3D layer effects (p. 58).** None. No bump map, no pattern map, no 3D
      lighting model. The 2D eight are all there is.
- [ ] Effects as re-editable layer *properties* rather than one-shot
      applications — the same gap as filter layers, one level up.
- [ ] A Spherize / polar-coordinate distort. Effects ▸ Distort holds Motion
      Trail, Twirl, Depth of Field and Liquify Studio; a sphere is the one
      classic warp of the set that is absent. The forum's t655 wants a sphere
      montage, had notes for doing it in PhotoPlus and lost them, and the
      thread's only answer is a Photoshop video. Liquify can be driven there by
      hand, which is why this is small.

## F. Manipulating Images  (guide ch. 6, p. 61)

- [x] Select all and deselect (p. 62) — `test_select_all_and_deselect`
- [x] Invert a selection, and a full selection inverts to nothing (p. 64) —
      `test_invert_a_selection`
- [x] Grow and shrink a selection — `test_grow_and_shrink_a_selection`
- [x] Feather a selection — `test_feather_a_selection`
- [x] Magic wand selects by colour, and does not leak past the boundary
      (p. 63) — `test_magic_wand_selects_by_colour`
- [x] Resize image (p. 65) — `test_resize_image_changes_the_document`
- [x] Canvas size is not image size: growing the page does not rescale the
      picture — `test_canvas_size_is_not_image_size`
- [x] Smart enlarge — `test_smart_enlarge_upscales`
- [x] Rotate 90°, axes swapped (p. 76) — `test_rotate_ninety_swaps_the_axes`
- [x] Rotate 180°, axes kept — `test_rotate_one_eighty_keeps_the_axes`
- [x] Flip horizontally, pixels actually mirrored —
      `test_flip_horizontal_mirrors_the_pixels`
- [x] Crop to selection (p. 69) — `test_crop_to_selection_shrinks_the_document`
- [x] Trim a transparent border (p. 75) — `test_trim_removes_a_transparent_border`
- [x] Straighten (p. 68) — `test_straighten_runs`
- [x] Cutout Studio reachable (p. 77) — `test_cutout_studio_reachable`
- [x] Cutout erases the background to transparency and spares the subject —
      `test_cutout_erases_to_transparency`
- [x] Smart Mask — `test_smart_mask_reachable`
- [x] Undo restores the pixels — `test_undo_restores_the_pixels`
- [x] Redo puts them back — `test_redo_puts_it_back`
- [x] An adjustment stays inside the selection and does not leak outside it —
      the guide's rule throughout chapter 4 —
      `test_an_adjustment_stays_inside_the_selection`
- [ ] A named crop *definition* with a stored aspect and output size (guide
      p. 71, and one of X8's new features). The crop tool is free-form with
      handles; there is no preset list.
- [ ] Straightening against a drawn reference line rather than a typed angle
      (p. 68). `straighten(angle)` takes the number; the guide draws the line.

## G. Painting, Drawing and Text  (guide ch. 7, p. 79)

- [x] Brush and eraser (pp. 80–81) — `test_brush_and_eraser_are_tools`
- [x] A brush stroke puts paint on the layer — `test_a_brush_stroke_puts_paint_on_the_layer`
- [x] An eraser stroke takes it off — `test_an_eraser_stroke_takes_paint_off`
- [x] Flood fill (p. 84) — `test_flood_fill_fills_a_region`
- [x] Flood fill respects a boundary and does not escape it —
      `test_flood_fill_respects_a_boundary`
- [x] Gradient fill — `test_gradient_fill_is_a_gradient`
- [x] Line, rectangle and ellipse tools (p. 89) — `test_shape_tools_cover_the_guide`
- [x] Clone tool, with a Ctrl-click source (p. 88) — `test_clone_tool_present`
- [x] Text stays text: a text layer can be re-edited after the fact (p. 95) —
      `test_text_layer_stays_editable`
- [x] And it renders ink rather than an empty layer — `test_text_renders_ink`
- [x] The retouch set: dodge, burn, heal, sponge, red-eye —
      `test_retouch_tools_cover_the_guide`
- [x] Red-eye removal takes the red out — `test_red_eye_takes_the_red_out`
- [ ] **Editable vector shapes (p. 89).** The shape tools rasterise on release.
      The guide's QuickShapes keep node handles and stay editable.
- [ ] Text on a path, and text in a frame that reflows (p. 97).
- [ ] A brush *library* with per-brush texture, spacing and dynamics (p. 80).
      There is a size and a tool; there is no brush gallery.
- [ ] Pressure sensitivity from a graphics tablet (p. 81).
- [ ] **The brush and the eraser show no outline, at any size.** The canvas
      sets `Qt.CrossCursor` once in `__init__` and never changes it, so the
      pointer is the same few pixels of crosshair whether the tool in hand
      paints 1 px wide or 200 — which is the spin box's full range. The forum's
      t507 asks X8 to let him *recolour* the eraser's circle because on some
      images he cannot see where it is; here there is no circle to recolour,
      which makes this a gap one step behind the one he reported.
- [ ] **A painting tool on a layer that cannot take paint says nothing.**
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
- [ ] **Tool and text defaults that persist.** Every new text layer starts from
      `mousePressEvent`'s own literals, and the brush size, wand tolerance and
      the rest reset with the process. The forum's t407 is a user building
      twenty-odd movie titles and changing four things — colour, font, size,
      weight — on every one, told by the thread that no, there is no way to set
      them up front. This is cross-cutting: it is item **X-3** in WEBcreator's
      register (*defaults that do not persist*), reported in all five Serif
      apps, so the mechanism belongs to the suite and only the control list is
      this app's. Noted here, owned there.

## H. Colour and Greyscale  (guide ch. 8, p. 99)

- [x] A colour picker tool (p. 100) — `test_colour_picker_tool`
- [x] X8's persistent colour samplers: placed on the image, read out in a tab —
      `test_x8_colour_samplers_persist_and_read_out`
- [x] A second click takes a sampler off again, which is the only way to remove
      one — `test_a_second_click_removes_a_sampler`
- [x] A histogram, which every Levels and Curves page leans on —
      `test_histogram_widget_constructs`
- [x] Greyscale conversion offered — `test_greyscale_conversion_is_offered`
- [x] **Colourising a black-and-white photograph** — wand-select a tone, mask a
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
- [ ] **Colour modes (p. 104).** No mode switching at all: no CMYK, no indexed
      colour, no duotone, no 16-bit-per-channel. Everything is 8-bit RGBA. Half
      of chapter 8 with nothing behind it.
- [ ] ICC colour management and soft-proofing (p. 105).
- [ ] A saveable palette / swatch set.

## I. Printing and Exporting  (guide ch. 9, p. 107)

- [x] Export to another file format, read back off disk (p. 112) —
      `test_export_writes_a_readable_png`
- [x] An export dialog — `test_export_dialog_reachable`
- [x] An export optimiser (Reduce File Size) — `test_optimiser_reachable`
- [x] And it optimises: quality 20 comes out smaller than quality 95 —
      `test_optimiser_actually_shrinks`
- [x] **What is on screen is what is written.** The display and the save path
      call the same `composited()`, so there is no second flattener to disagree
      with the first — but the register does not tick arguments, so the case
      builds the forum's own shape (a layer masked over half its width), takes
      the screen's composite, writes the file through the app's save path, reads
      it back and compares all 256 pixels. The forum's t272 is a masked layer
      that looked right on screen, published right to PDF, and came out of the
      JPEG with half the image unmasked —
      `test_the_screen_and_the_exported_file_are_the_same_composite`
- [ ] **Printing the image (p. 108).** There is no print path for the document
      at all. `QPrinter` appears exactly once in `paint.py`, inside the help
      viewer, which prints the *manual*. The one chapter-level feature in the
      guide with no counterpart whatsoever. The forum's t453 is here too — a
      user getting two A4 photos onto one A3 sheet, which needs this box, the
      clipboard box in **C** and the move box in **C**, and so is the single
      topic that lands on the most open boxes at once.
- [ ] Print layout: tiling, multiple-up, crop marks (p. 110).

## J. X8's own *New features* list  (guide ch. 1, pp. 3–5)

The nine bullets Serif used to say what makes X8 *X8*. These matter more than
their number suggests: see the precedence rule at the top — only one of the 88
PhotoPlus videos on this machine is about X8, so this section is the only place
the register can be sure it is measuring the target and not its ancestor.

- [x] Colour samplers placed and positioned on the image — `test_colour_samplers`
- [x] Crop to remove transparent edges — `test_crop_to_remove_transparent_edges`
- [x] Supplementary photos added into an open document —
      `test_supplementary_photos_into_an_open_document`
- [x] HSL gains Add Colour / Subtract Colour — `test_hsl_add_and_subtract_colour`
- [x] …and it moves only the hue band that was picked —
      `test_hsl_shift_leaves_other_colours_alone`
- [x] Blend modes gain Linear Burn and Linear Light — `test_linear_burn_and_linear_light`
- [x] A matting option to kill fringe pixels at a layer edge —
      `test_matting_to_kill_fringe_pixels`
- [x] Add Noise gains monochrome noise — `test_monochrome_noise`
- [x] New Fill Layer: solid, gradient, pattern — `test_fill_layers`
- [x] Blend Ranges — `test_blend_ranges`
- [x] Transfer Colour — `test_transfer_colour`
- [ ] A new filter engine (a performance claim, not a feature). No benchmark
      exists to tick or decline it against; needs one before it can be either.
- [ ] Web-oriented crop with a stored crop *definition* — the same gap as the
      crop presets in **F**.
- [ ] The HSL dropper is not a true no-op outside its band. Measured: it works
      in Pillow's 8-bit HSV, so every pixel makes an RGB→HSV→RGB round trip
      whether the hue band selected it or not, and an unselected blue pixel
      comes back `(21, 21, 220)` from `(20, 20, 220)`. One level is invisible
      to the eye, but it means the adjustment drifts if stacked. Pinned by
      `test_hsl_shift_leaves_other_colours_alone`, which asserts the bound
      rather than hiding it.

## K. Beyond X8 — what PAINTcanvas has that PhotoPlus never had

Jan's standard is "the latest serif equivalent **plus** any/all additional
features and resources", so these are parity lines too — and pinning them is
what stops a later refactor dropping them silently, which is exactly what
happened to WEBcreator's watermarker before JAN-677 found it.

- [x] Smart Mask: scribble keep/remove, then cut out — `test_smart_mask_scribble_cutout`
- [x] Free Transform: scale, rotate, skew, with handles — `test_free_transform_tool`
- [x] Lasso and polygon selection — `test_polygon_and_lasso_selection`
- [x] Local blur and sharpen brushes — `test_local_blur_and_sharpen_brushes`
- [x] Natural-media wet brushes: oil and smudge — `test_natural_media_brushes`
- [x] Film Look and Art Style — `test_film_look_and_art_style`
- [x] Smooth Skin portrait retouch — `test_smooth_skin_retouch`
- [x] Smart enlarge, which X8's Image Size dialog has no answer to —
      `test_smart_enlarge`
- [x] Layer groups, composited as a unit — X8 has none at all —
      `test_layer_groups`
- [x] A seasonal sticker library — resources X8 never shipped —
      `test_sticker_library_renders`
- [x] Auto-hiding dock edges — `test_autohiding_panels`
- [x] Every menu entry explains itself in a sentence (JAN-727) —
      `test_menu_entries_explain_themselves`

## L. PhotoStack X8 — the bundled sibling, and why it is not folded in

The card asks for "whatever PhotoStack X8 contributes". Measured, it
contributes a whole second application: `PhotoStack-X8-Guide.pdf` is 129 PDF
pages, **9 chapters, 46 named sections**, and it is a photo *organizer* — a
DAM, not an editor. Chapter 3 alone is fourteen sections of folders, library
view, albums, smart albums, thumbnails, sorting, grouping, stacking, tagging,
rating, dates and metadata; chapter 4 is mapping and geo-tagging; chapter 5 is
filtering; chapter 7 is nine sections of sharing.

`paint.py` has no counterpart to any of it, and guide ch. 2 p. 20 "Organizing
photos" — the open box in **B** — is PhotoPlus pointing *at* PhotoStack rather
than doing it itself. PhotoStack chapter 6 documents the hand-off back the
other way: *"Edit in Serif PhotoPlus"*.

- [ ] **The decision, not the work.** Two shapes are available and they are
      very different jobs: an organizer *mode* inside PAINTcanvas, or a second
      app in the collection with a documented hand-off. This register does not
      pick one, because picking it is a scope call about the collection rather
      than about this app, and it should not be buried in a checklist. Until
      it is taken, all 46 PhotoStack sections are out of scope here and none of
      them is counted as a gap in **A**–**J**.

Two of the forum's 23 PhotoPlus topics are PhotoStack topics and are declined
here on this section's reasoning rather than on their merits: t269 (it will not
shut down, holds 25% of a CPU, and the taskbar icon then does nothing) and t699
(is the tag hierarchy a file you can carry to a new PC?). Both are squarely
chapter 3 of a guide this app has no counterpart to. t94 is the lineage note
that goes with them — *"PhotoPlus X5 still serves me well along with PhotoPlus
Organizer"* — which is PhotoStack under the name it had before X8 renamed it,
and is the only evidence in the corpus of how the pair were actually used
together.

## M. Serif's PhotoPlus videos — the source this pass did not read

WEBcreator's register needed two passes because its first was written off
video *titles*. JAN-226 was written to avoid repeating that, and the counting
half is done — but the reading half is not, and it is the single largest
remaining source.

Measured on this machine, off caption content rather than titles: **372** unique
video ids have captions on disk (702 files — every video lands twice, as
`<id>.en.json3` and `<id>.en-orig.json3`); **97** mention PhotoPlus; **88** have
PhotoPlus as their subject; **61** of those carry ≥2,500 caption characters,
i.e. are real tutorials rather than promos. **300,741 characters** of caption
text in the subject set. The card budgeted for 8 videos; it is 88.

- [ ] Each of the 88 watched — read, not skimmed off its title — and either
      matched to a line above or declined with a reason. 61 substantive
      tutorials is a reading pass in its own right, which is why it is its own
      card and not a box someone ticks in passing.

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
| **t453** | two A4 photos side by side on one A3 sheet | **real gap ×3 — the topic that lands on the most open boxes at once** | Needs printing (**I**, already open), the clipboard (**C**, new) and a way to move a layer (**C**, new). Canvas Size, the thread's own first step, is ticked |
| **t507** | the Standard Eraser's circle is hard to see on some images — can its colour or its thickness be changed? | **real gap, one step behind the one reported** | `Qt.CrossCursor`, set once in `__init__`, for every tool at every size the spin box offers from 1 to 200 px. There is no circle here to recolour. New open box in **G** |
| **t596** | a silent command-line install carrying a serial, across 150 machines | **declined — not the app** | Deployment of a licensed Windows product; the thread's own answer was the licence terms. PAINTcanvas has no product key to pass |
| **t630** | extend a group photo sideways to put back someone cropped off at the edge | **satisfied as the thread resolved it; the literal wish declined** | Its answer is Cutout Studio twice and then the Clone tool, all three ticked — though the paste and the reposition in the middle of it are the two new **C** boxes. The literal question, *"will this extend beyond the limits of the larger picture"*, was answered **no** in X8 as well, so content-aware extend is a **K** candidate and not an X8 parity line |
| **t655** | a sphere montage; the notes are long lost and the thread's only answer is a Photoshop video | **real gap — small** | Effects ▸ Distort holds Motion Trail, Twirl, Depth of Field and Liquify; a sphere is the one classic warp absent, and Liquify can be driven there by hand. New open box in **E** |
| **t699** | is the PhotoStack tag hierarchy a file you can carry to a new PC? | **declined — PhotoStack** | **L** |
| **t707** | brush tips fail to save, one error dialog per tool, and the Brush tools crash; the fix costs *"my keyboard shortcuts and toolbar modifications"* | **two findings, neither of them the one reported** | The `.tbr` fault is X8's own per-tool AppData state, which this app does not keep and cannot reproduce. What the topic *proves* is that X8 had customisable shortcuts and toolbars worth a user's distress at losing: shortcuts and *reset user settings* are both new open boxes in **A**, and customisable toolbars was already one |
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
