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
*not* folded in. Sections **M** and **N** are the two sources this first pass
did not read, each with the card that will.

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
- [x] **Editable vector shapes (p. 89).** A QuickShape lands on a shape layer
      that keeps its spec and re-renders, exactly as the text layer does —
      `test_a_quickshape_lands_on_an_editable_shape_layer`
- [x] The Node Edit Tool is picked for you once a shape is drawn (p. 91), and
      dragging the top control handle right morphs the pentagon to a hexagon,
      heptagon, octagon (p. 92) — `test_dragging_a_node_handle_morphs_the_shape`
- [x] "The rectangle has just one control, the polygon has two" (p. 91); an
      ellipse has no intelligent property and gets none —
      `test_a_rectangle_has_one_control_and_an_ellipse_none`
- [x] Several shapes on one shape layer, meeting as New / Add / Subtract /
      Intersect / Exclude (p. 90) — `test_shapes_combine_on_one_shape_layer`
- [x] The three destinations on the context bar — Shape Layer, Paths, Fill
      Bitmaps (p. 89) — `test_a_shape_can_be_drawn_as_a_path_or_as_a_bitmap`
- [x] A shape layer's nodes survive being saved and reopened —
      `test_a_shape_layer_survives_a_project_roundtrip`
- [x] Rasterize a shape or text layer to a standard one (p. 96), keeping the
      pixels and dropping the nodes —
      `test_rasterizing_keeps_the_pixels_and_drops_the_nodes`
- [x] **A brush library (p. 80)**, grouped into categories, every preset
      complete, and the number in each name is the diameter —
      `test_the_brush_library_is_grouped_and_fully_specified`
- [x] Picking one out of the gallery loads it into the canvas —
      `test_picking_a_brush_from_the_library_paints_with_it`
- [x] "You can also create your own brush from within the tab" (p. 80) —
      `test_a_brush_of_your_own_joins_the_library`
- [x] Per-brush **spacing**, and it changes the stroke —
      `test_brush_spacing_changes_the_stroke`
- [x] Per-brush **hardness**, from a soft fade to a hard disc —
      `test_brush_hardness_changes_the_edge`
- [x] Per-brush **texture** — chalk and spatter leave paper showing where a
      smooth tip is solid — `test_a_textured_tip_leaves_the_paper_showing`
- [x] Per-brush **dynamics**: the Controller set to Pressure narrows the stroke
      as the pressure drops (pp. 81, 83) —
      `test_pressure_dynamics_narrow_the_stroke`
- [x] "Each sample clearly shows the brush tip and stroke" (p. 80) — the
      gallery row is rendered by the engine that paints —
      `test_a_brush_sample_shows_its_own_tip_and_stroke`
- [ ] **Pressure sensitivity from a graphics tablet (p. 81).** `Canvas` now has
      a `tabletEvent` that reads `QTabletEvent.pressure()`, routes it through
      the brush's Controllers, and treats the pen's rubber end as the eraser —
      and the box above proves the *mapping* from a pressure to a stroke width
      through the real stroke engine. **This box stays open deliberately.**
      Offscreen has no tablet, so no case in `test_parity.py` can say a pen
      reaches that handler: a synthesised `QTabletEvent` would assert that the
      method runs, which is the kind of tick this register exists to refuse.
      **What is outstanding is one hand-check on Jan's machine** — paint with
      the tablet, with a Pen-tablet preset loaded, and watch the stroke taper.
      Until that is done it is code, not parity (JAN-791).
- [ ] Pressure Studio: calibrating the tablet and assigning its keys from
      inside the application (p. 81). Not started.
- [ ] The Text Selection Tool (p. 97) — type on the image and get a selection
      marquee in the shape of the glyphs, to fill unusually.
- [ ] Edit Fill on a text layer: swap the solid colour for a linear, radial,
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

- [x] A colour picker tool (p. 100) — `test_colour_picker_tool`
- [x] X8's persistent colour samplers: placed on the image, read out in a tab —
      `test_x8_colour_samplers_persist_and_read_out`
- [x] A second click takes a sampler off again, which is the only way to remove
      one — `test_a_second_click_removes_a_sampler`
- [x] A histogram, which every Levels and Curves page leans on —
      `test_histogram_widget_constructs`
- [x] Greyscale conversion offered — `test_greyscale_conversion_is_offered`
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
- [ ] **Printing the image (p. 108).** There is no print path for the document
      at all. `QPrinter` appears exactly once in `paint.py`, inside the help
      viewer, which prints the *manual*. The one chapter-level feature in the
      guide with no counterpart whatsoever.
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
- [x] Text in a frame that reflows when the frame is narrowed — **not an X8
      feature**, see the note at the end of section G —
      `test_a_text_frame_reflows_when_it_is_narrowed`
- [x] Text on a path, glyph by glyph along the tangent — also not in the X8
      guide — `test_text_runs_along_a_path`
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

## N. The forum's PhotoPlus topics — the other source this pass did not read

`~/.local/share/paperclip-tools/serif-forum/forum-corpus.json` holds 390
topics. **23** are PhotoPlus: **130 posts, 45,386 characters**. Small beside
WebPlus's 123 topics, so this is hours rather than days — but it is the only
source that says what users actually asked for, and JAN-677 found it produced
real register lines for WEB rather than confirmations.

- [ ] One verdict per topic, folded into **A**–**K** or declined with a reason.
