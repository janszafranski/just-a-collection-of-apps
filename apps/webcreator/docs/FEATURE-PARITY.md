# Feature parity checklist — WEBcreator

The target is **Serif WebPlus X8**, the last version. Sections **A**–**L**
below follow the chapters of the published X8 user guide
(`docs/reference/webplus-x8-user-guide.pdf`, 167pp; the extracted text is
beside it as `.txt`, and `webplus-x7-user-guide.pdf` is here too because four
of Serif's tutorial videos are labelled X7/X8 and the X7 guide is the one
whose page numbers they match). Page numbers refer to the X8 guide.

Section **M** is the inert census — what is on the window and does nothing,
counted rather than remembered. Section **N** is Serif's own 31 WebPlus videos,
each one either matched to a line above or declined with a reason.

## What holds a tick up

**Every ticked box names a case in `test_parity.py`, and every case drives
something**: it builds the real `MainWindow`, or it runs a page through the
real `publish_site` and reads the HTML that comes out. Nothing in that file
asserts that a function exists. A register built on `grep` is a register that
says what somebody remembered, which is the mistake the suite is written to
make impossible.

```
cd ~/.local/share/webcreator && python3 -m unittest -v test_parity
```

67 cases, one skip (the spell-checker's, on a machine with no system
dictionary). The suite needs nothing installed beyond PySide6 and runs
headless under `QT_QPA_PLATFORM=offscreen`.

**72 ticked, 7 open or declined.** All 67 cases are cited by name below, so
every case belongs to a box. **Three ticked boxes name no case of their own**
and each says where its evidence is instead: section **A**'s installer line
(shell, not Python, and the only tick in this document resting on something
outside the suite), section **B**'s start-from-scratch line (`tpl_blank`, which
every other case in the file is built on) and section **L**'s Task Monitor line
(counted in **A**'s fourteen panels). Those three are listed here rather than
left to be noticed.

**And `offscreen` cannot refuse anything.** With no compositor, `move()` and
`setGeometry()` on a top-level always appear to work, so no line below claims
anything about where a *window* lands — that is GRAPHICartist's JAN-269 and the
lesson is taken rather than relearned. What `offscreen` answers perfectly well
is what the suite actually asks: which actions a menu holds, which docks the
window built, and — for the bulk of the register — what string the publisher
emitted, which is arithmetic over the document with no display in it at all.

**WEBcreator is not the Qt/C++ rebuild its two siblings are.** It is one
PySide6 file, `webcreator.py`, and it had no register, no gap audit and no
inert census until this document (JAN-619). Where a line differs from X8 on
purpose, the difference is written into the line; where it falls short, the
box is open and says why. There are no phase tags: unlike PAGEdesigner and
GRAPHICartist this app was not built in phases against a spec, so a tag would
be invented after the fact and would mean nothing.

**On "the same as X8":** X8 published a second, separate mobile site, submitted
forms to Serif's form handler, ran blogs, forums and member databases on
Serif's servers, and wrote Flash for video. Four of those are servers that no
longer exist and one is a plugin no browser will load. A line that reaches the
same end by 2026 means is ticked and says how; a line whose whole content was
Serif's own paid service is declined in section **N** rather than left blank.

---

## A. The window  (guide ch. 1–2, p. 11)

- [x] Menu bar: File, Edit, View, Insert, Format, Arrange, Preview, Publish, SEO, Help
      <br>Ten rows, asserted item for item. **SEO is ours and not X8's** — X8 had
      no notion of a sitemap, `robots.txt`, Open Graph or structured data, and
      those are the four things a site published in 2026 is judged on before
      anybody looks at it. Evidence: `TheWindow.test_the_menu_bar_is_the_eight_rows_the_register_lists`.
- [x] Five toolbars — Standard, Insert, Context, Photo tools, Tools rail — each with its own View-menu toggle
      <br>The toggle is the bar's own `toggleViewAction()`, not a second action
      that sets the same state, so a bar the user puts away comes back from the
      menu it went to and the two cannot disagree. Evidence:
      `TheWindow.test_every_toolbar_in_the_register_is_built_and_can_be_hidden`.
- [x] Context toolbar that swaps contents per tool and per selection (p. 12)
      <br>Driven through `M`'s rail census rather than by enumerating states:
      every tool on the rail inserts a type the publisher has a branch for, so
      a tool that swapped in a row for an object the renderer cannot draw fails
      there. Evidence: `TheInertCensus.test_every_tool_on_the_rail_is_a_type_the_publisher_knows`.
- [x] The Studio: 14 dockable panels (p. 12) — Site, Swatches, Colour, Line, Transparency, Transform, Layers, Fonts, Assets, Character, Paragraph, Align, Styles, **Task Monitor**
      <br>The Task Monitor is X8's headline new feature (p. 3) and is a panel
      here rather than a dialog, because a list of what is still wrong with the
      site is only useful while you are working on the site. A Studio tab is
      counted as a dock the user can move, float and close again, which is what
      distinguishes the fourteen from the hint row at the base of the window —
      that is also a `QDockWidget`, but pinned with `NoDockWidgetFeatures` and no
      grab handle, so it is chrome and not a panel (JAN-620). Evidence:
      `TheWindow.test_the_studio_is_fourteen_panels_including_the_task_monitor`.
- [x] Hint row under the canvas, status row under that: the current tool, the selection, and a live cursor readout
      <br>Two rows as of JAN-620; it was one until then, with the hint sharing
      the status bar with the page and zoom readouts. Evidence:
      `TheWindow.test_the_base_of_the_window_is_a_hint_row_over_a_status_row`.
- [x] Rulers, grid, snap-to-grid and crosshair, each a View-menu tick
      <br>Each is triggered **twice**: once to prove the tick changes the thing
      it names, once to put the window back. `trigger()` on a checkable action
      flips the check itself, so setting the state first and then triggering
      would fire the slot with the state it started from — which is exactly how
      a case like this passes against a dead control. Evidence:
      `TheWindow.test_rulers_grid_snap_and_crosshair_each_change_the_thing_they_name`.
- [x] Zoom in, zoom out, 100% and fit-to-window
      <br>Read off `view.zoom` after each, not off the control. Evidence:
      `TheWindow.test_the_four_zoom_commands_move_the_view`.
- [x] View HTML: the canvas swaps for the source the page would publish
      <br>Not a preview of a preview — the text in the pane is `page_html`
      itself, the same call the publisher makes, so the two cannot drift.
      Evidence: `TheWindow.test_view_html_swaps_the_canvas_for_the_page_that_would_publish`.
- [x] Startup Assistant (p. 12): new, open, and the route in from a `.wpp`
      <br>Reachable before a site exists, which is the whole point of the
      screen, and the WebPlus route is on it because a WebPlus user's first act
      is to open what they already have. The importer itself has its own suite,
      `test_webplus_import.py`, which needs Jan's archive and so is not part of
      this register's 66. Evidence:
      `TheWindow.test_the_startup_assistant_offers_new_open_and_the_webplus_route`.
- [x] Light / dark / follow-the-desktop appearance
      <br>Ours, not X8's. Evidence: `TheWindow.test_the_appearance_submenu_offers_the_three_modes`.
- [x] Help: User Guide, Quick Start Guide, Check for Updates, and Buy Me a Coffee last behind its own separator
      <br>Not X8's Help menu: two guides of our own (`manual.html`,
      `quickstart.html`, both in this folder), the updater, and the coffee link
      where it sits in every other app in the collection. Evidence:
      `TheWindow.test_the_help_row_is_ours_and_ends_with_the_coffee`.
- [x] Installation (p. 8) — `install.sh`, `install.ps1`, `uninstall.sh`, desktop entry and MIME type
      <br>Not driven by this suite and not claimed as if it were: the installer
      is shell and PowerShell, its evidence is `tools/repo-audit.sh` and the
      install changelog in `janszafranski/webcreator-deploy`, and this line is
      ticked on those rather than on a case in `test_parity.py`. **It is the one
      ticked line in this document with no case behind it**, which is said here
      rather than left for somebody to discover.

## B. Sites and pages  (guide ch. 2, p. 11)

- [x] 89 X8 design templates, each with its colour schemes (p. 14)
      <br>`serif-templates.json` carries Serif's *structure* — page names, file
      names, the page tree and the scheme names — and nothing of Serif's
      artwork: every page that comes out is drawn here, in the scheme you pick.
      That is the same clean-room rule GRAPHICartist's asset packs keep.
      Evidence: `SitesAndPages.test_the_eighty_nine_x8_design_templates_are_catalogued_and_build`.
- [x] Start a site from scratch (p. 18)
      <br>`tpl_blank` is the one every other case in the suite is built on.
- [x] Open an existing site (p. 19), and the document survives the round trip
      <br>Not a format test for its own sake: every other case in this file
      would pass on a document that could not be saved. Evidence:
      `SitesAndPages.test_a_site_survives_being_written_and_read_back`.
- [x] Site structure (p. 20): add, remove, reorder and indent pages
      <br>Indenting is what makes a page a child, and chapter **D**'s drop-down
      menu is downstream of it. The delete confirmation is stubbed in the case
      because the case is about the page list, not the dialog. Evidence:
      `SitesAndPages.test_pages_are_added_removed_reordered_and_indented`.
- [x] Master pages (p. 23): a master's objects appear on every page that uses it
      <br>Checked across two published files rather than in the model, which is
      the only place the claim can actually be wrong. Evidence:
      `SitesAndPages.test_a_master_pages_objects_appear_on_every_page_that_uses_it`.
- [x] Site properties (p. 22) and page properties (p. 30): background colour, with the page beating the site
      <br>Evidence: `SitesAndPages.test_page_and_site_background_colour_reach_the_published_page`.
- [x] A page can be kept out of the navigation bar (p. 30)
      <br>A thank-you page is in the site and not in the menu, which needs the
      nav to read the flag rather than the page list. Evidence:
      `SitesAndPages.test_a_page_can_be_kept_out_of_the_navigation_bar`.
- [ ] **Backing up your site to web (p. 30) / Maintain Web Site** — *declined, not deferred.* The whole feature is "download your `.wpp` back off the Serif FTP account you published it to". The account is WebPlus.net's, the service was retired with the product, and the general case — get a file back off an FTP server — is a file manager's job and not a web designer's. The thing the feature was really for, not losing the project, is `.wcr` files on disk and whatever Jan's machine already backs up. This is the same shape of refusal as GRAPHICartist's Flash SWF line.

## C. Layout items  (guide ch. 3, p. 33)

- [x] Text frames (p. 34), published as their text
      <br>Evidence: `LayoutItems.test_a_text_frame_publishes_its_text`.
- [x] Pictures (p. 36) in each of the three fits — cover, contain, stretch
      <br>Video `2CG_d6bOx30` (*Pictures 2: Positioning*) is entirely about the
      fit, and the fit has to survive publishing, so the case reads
      `object-fit` out of the written file for each of the three. Evidence:
      `LayoutItems.test_a_picture_frame_publishes_an_img_in_each_of_the_three_fits`.
- [x] **Cutout Studio** — the background comes off and the subject stays
      <br>Video `_Fjpc1A7SCQ` (*Pictures 3: Cutout Studio*). Driven rather than
      opened: a red square on white, the Discard wand on a white corner, OK, and
      then the two pixels that matter are read out of `result_rgba`. A case that
      only built the dialog would pass against a studio whose wand did nothing,
      which is the whole of what this feature is. Evidence:
      `LayoutItems.test_the_cutout_studio_takes_the_background_off_and_keeps_the_subject`.
- [x] Panels (p. 42), and a new panel goes behind what is already on the page
      <br>A panel is the X8 layout primitive the other two apps have no
      equivalent of: a styled box that groups what is dropped on it. The
      z-order is the part that is silently wrong if nobody checks — a panel
      inserted on top of the text it is meant to sit behind looks like the text
      was deleted. Evidence: `LayoutItems.test_a_panel_publishes_as_a_box_and_sits_behind_what_is_on_it`.
- [x] Tables (p. 45): every cell published, with a head row
      <br>Evidence: `LayoutItems.test_a_table_publishes_every_cell_with_a_head_row`.
- [ ] **WritePlus, and the story overflow model with it (p. 35)** — in X8 a text frame holds a *story*, text that does not fit goes into a hidden overflow area, and WritePlus is the separate editor you write it in. None of that is here: a text frame is edited on the page (p. 139, section **J**) and on a web page it grows rather than overflowing, so there is nothing for an overflow area to hold and no AutoFlow for it to flow to. **The box is open rather than declined** because the editor itself is a real loss for a long page — writing 2,000 words into a box on a canvas is worse than writing them in a window — and "open a bigger editor on the selected frame's text" is a day's work, not a server. What it must not become is X8's model: linked frames and a hidden overflow on a medium that has neither.
- [ ] **Pictures linked rather than embedded, and the Resource Manager with them (p. 38)** — X8 linked a placed photo to the file on disk by default, embedded it on request, and shipped a Resource Manager to relink the ones that moved. WEBcreator embeds everything, content-addressed (section **K**), so there is nothing to relink and the two commands that managed it have no job. **The shortfall is real and it is the one X8 users will notice**: a `.wcr` with forty photos in it is forty photos big, and re-exporting a photo does not update the site. Kept open rather than declined because the fix — a link mode beside the embed — is a feature and not a refusal, and because `add_asset` being content-addressed is what the size of the file would be traded against.

## D. Navigation items  (guide ch. 4, p. 47)

- [x] Navigation bars built from the site tree (p. 48)
      <br>Automatic is the point: nobody maintains the menu. Evidence:
      `NavigationItems.test_the_navigation_bar_builds_itself_from_the_site_tree`.
- [x] Pop-up menus (p. 51): an indented page becomes a drop-down under its parent
      <br>X8 did this with a Java applet. Here it is a CSS submenu that opens on
      `:hover` **and** on `:focus-within`, so the drop-down is reachable from
      the keyboard — which the applet never was. Evidence:
      `NavigationItems.test_an_indented_page_becomes_a_drop_down_under_its_parent`.
- [x] Buttons (p. 53) with a label and a link
      <br>`rel="noopener"` on every outbound one, which is not a 2008 concern
      and is why it is asserted. Evidence: `NavigationItems.test_a_button_publishes_with_its_label_and_its_link`.
- [x] Hyperlinks and actions (p. 56): page, URL, email, same-page anchor, other-page anchor
      <br>Video `BeKEqa6roXA` (*X4: Hyperlinks & Anchors*). Five link types in
      one case because the bug it guards is one branch of five falling through
      to `#`, which no single-link case would show. Evidence:
      `NavigationItems.test_all_five_kinds_of_hyperlink_publish_the_href_they_promise`.
- [x] Anchors (p. 61) as the element's own id
      <br>An anchor is not a separate object here: it renames the element, so
      `#contact` lands on the thing you named and the hoisted CSS rule follows
      it. That is the same `lift()` rewrite the Visitor Counter was falling out
      of (section **L**). Evidence: `NavigationItems.test_an_anchor_on_an_object_publishes_as_the_elements_own_id`.
- [x] Lightboxes (p. 62), with the overlay emitted once per page
      <br>Per page and not per image, which is what stops ten thumbnails
      shipping ten copies of the same dialog. Evidence:
      `NavigationItems.test_a_lightbox_image_publishes_the_overlay_and_its_script_once`.
- [ ] **Hotspots / image maps** — the Hotspot tool is on the rail, says "not available in this clone yet" when clicked, and is one of the five in section **M**. X8 used hotspots for two things: several links on one picture, and an irregular clickable region. The first has a better answer already — put the buttons on a panel over the picture — and the second does not, so the box is open. What it is waiting on is not markup (`<map><area>` is older than any of this) but the editor: a hotspot is drawn by dragging a polygon over an image, and there is no polygon editor on this canvas, which is the same thing the Pen / Curve and Node Edit stubs are waiting on.

## E. Interactive objects  (guide ch. 5, p. 65)

- [x] Sliders (p. 66) with arrows and dots
      <br>X8's Slider Studio is a dialog; what this register ticks is what
      reaches the page. Evidence: `InteractiveObjects.test_a_slider_publishes_its_slides_with_arrows_and_dots`.
- [x] Photo Gallery (p. 69): every photo it was given
      <br>Evidence: `InteractiveObjects.test_a_photo_gallery_publishes_every_photo_it_was_given`.
- [x] Google Maps (p. 73) — and **no API key**
      <br>No key is the feature, not a shortfall. X8's map needed one, and a key
      is a thing that expires on somebody else's schedule and takes the map on
      the published site with it. Evidence:
      `InteractiveObjects.test_a_google_map_publishes_an_embed_for_the_place_and_no_api_key`.
- [x] Rollover graphics (p. 75): both images published, and the swap
      <br>The hover image has to be published as a file of its own or the swap
      points at nothing, so the case counts the `<img>` elements. Evidence:
      `InteractiveObjects.test_a_rollover_picture_publishes_both_images_and_the_swap`.
- [x] Pop-up rollovers (p. 77): the panel the picture opens
      <br>Evidence: `InteractiveObjects.test_a_pop_up_rollover_publishes_the_panel_it_opens`.
- [x] Nineteen interactive objects X8 never had
      <br>Accordion, tabs, ticker, news feed, before/after wipe, 360° spin,
      page-flip, image zoom, lightbox gallery, portfolio with filters,
      background video, rotator, skills bars, back-to-top, visitor counter and
      the rest: 38 object types in all, and **every one of them is placed,
      published and looked for in the output** by section **L**'s census.
      Evidence: `PreviewingAndPublishing.test_every_object_type_publishes_an_element_the_mobile_css_can_find`.

## F. Smart objects  (guide ch. 6, p. 79)

X8's Smart Objects were Serif's servers wearing a WebPlus hat: the blog, the
forum, the login form, the member database and the mailing list all ran on
serif.com and stopped when the product did. This build has no server of ours,
so the chapter divides into the parts that can be done with none and the parts
that cannot.

- [x] Protecting pages with passwords (p. 102) — and **the password is never in the file**
      <br>The gate deters, it does not secure; the HTML is downloadable and the
      line says so rather than implying otherwise. The one thing it must never
      do is ship the password itself, which the case is there to keep true.
      Evidence: `SmartObjects.test_a_page_password_ships_a_hash_and_never_the_password`.
- [x] Site search (p. 88), without an index
      <br>A search engine query with a `site:` term, which is a different
      mechanism from X8's and the only one available with no server. Evidence:
      `SmartObjects.test_a_search_box_publishes_a_working_form_scoped_to_the_site`.
- [x] Using Smart Objects (p. 92) as embeds, including the gadget route
      <br>Video `7IDqx3ra9VQ` (*Add Gadgets…*). The HTML object carries the
      hosted services people actually use now — a comment thread, a
      mailing-list signup, a booking widget — which is what a 2026 "gadget" is.
      Evidence: `SmartObjects.test_the_embed_object_carries_the_third_party_smart_objects`.
- [x] E-commerce: PayPal Buy Now, Add to Cart and Donate, each posting PayPal's own form
      <br>Video `t-_lrAm6PKA` (*WebPlus X6 Makes E-commerce Easy*). Three modes,
      each the `cmd` value PayPal expects; a wrong one is a button that takes
      somebody's money to the wrong kind of checkout, which is the worst defect
      in this document's reach. All three are driven. Evidence:
      `SmartObjects.test_a_paypal_button_publishes_paypals_own_hosted_form`.
- [ ] **Blog (p. 81), forum (p. 84), login forms (p. 80), Site Membership Manager (p. 99), mailing lists (p. 104)** — all five are the same gap and it is a server. Each needs stored state and somebody's identity: posts and comments, threads, accounts, a subscriber list. WEBcreator publishes static files to a folder or an FTP account, which is what makes it possible to host a site for nothing anywhere, and that is the trade this line records. **Two of the five have an honest answer today** — a comment thread and a mailing-list signup are embeds (the line above) — and the box stays open on the other three rather than being declined, because "WEBcreator writes a small backend" is a decision somebody could make, not a thing that cannot be done. What is refused is the shape X8 had: an account on a service we run, which would make every site built here depend on this repository still existing.

## G. Social media  (guide ch. 7, p. 105)

- [x] Social bookmarking strip (p. 111) with a real share address per network
      <br>The networks that exist in 2026 rather than the four X8 shipped, and
      the case checks each one's host appears in the output, so a network added
      to `SHARE_NETS` without a URL cannot pass. Evidence:
      `SocialMedia.test_the_share_strip_publishes_a_real_share_address_per_network`.
- [x] Open Graph and Twitter Card head block
      <br>This is what a Facebook or Twitter *widget* was for in X8 — the site
      appearing properly when somebody shares it — and it is the half of
      chapter 7 that still has a job. Evidence:
      `SocialMedia.test_open_graph_and_twitter_cards_are_written_into_the_head`.
- [ ] **Facebook widget (p. 106), Twitter widget (p. 108), Google +1 button (p. 110)** — *declined.* Google+ was shut down in 2019 and the +1 button with it, so that third cannot be built at all. The other two can, and are refused on the same ground the YouTube embed is a `youtube-nocookie` one (section **H**): a Facebook Page plugin or a Twitter timeline is a third-party script that profiles every visitor to the page it is on, before they interact with it, which makes the cookie banner in section **L** a lie. The *purpose* of all three — this site, on social media, looking right — is the ticked line above, and the HTML object (section **F**) will embed any of them for somebody who wants one anyway.

## H. Media  (guide ch. 8, p. 113)

- [x] Videos (p. 114) as `<video>`, with no plugin and no Flash fallback
      <br>X8 wrote a Flash fallback. This writes `<video>` and nothing else, and
      the case asserts the *absence* of `.swf` and `<embed>` — the same refusal
      GRAPHICartist makes about SWF export, asserted the same way. Evidence:
      `Media.test_the_html5_video_player_publishes_a_video_element_not_a_plugin`.
- [x] YouTube (p. 118) — and the embed is `youtube-nocookie`
      <br>Not `youtube`: a page that drops a tracking cookie before the visitor
      has pressed play is a page whose own cookie banner is a lie. Evidence:
      `Media.test_a_youtube_object_publishes_a_no_cookie_embed_of_the_right_video`.
- [x] Vimeo (p. 119)
      <br>Evidence: `Media.test_a_vimeo_object_publishes_a_player_embed`.
- [x] Audio (p. 120): a single track **and** a playlist
      <br>X8's new Audio Player (p. 5), which the guide says does "single tracks
      or entire playlists". Both shapes are driven, because the playlist is a
      different branch and shipped later. Evidence:
      `Media.test_the_audio_player_publishes_a_single_track_and_a_playlist`.

## I. Forms  (guide ch. 9, p. 123)

- [x] Forms (p. 124): every field published
      <br>Evidence: `Forms.test_a_form_publishes_every_field_it_was_given`.
- [x] Submission (p. 131): Netlify, Formspree, and `mailto:`
      <br>X8 submitted to Serif's own form handler, which is gone. These are the
      three routes that work with no server of ours. **A form that looks right
      and posts nowhere is the single worst defect this object can have**, so
      all three branches are driven rather than one. Evidence:
      `Forms.test_each_of_the_three_submission_routes_publishes_its_own_markup`.
- [x] The pop-up form carries the same three routes in a dialog
      <br>Evidence: `Forms.test_the_popup_form_carries_the_same_three_routes_in_a_dialog`.

## J. Text  (guide ch. 10, p. 135)

- [x] Importing text from a file (p. 136): plain text, Markdown and HTML
      <br>Three input shapes, because the converter is the feature. Evidence:
      `Text.test_text_is_imported_from_a_file_and_lands_as_a_text_object`.
- [x] Artistic text (p. 137) — published as **text**, not as a picture
      <br>X8 rasterised fancy text on publish. This does not, so the words stay
      selectable, searchable and readable by a screen reader; the case asserts
      no `<img>` appears. Evidence:
      `Text.test_artistic_text_publishes_as_text_and_not_as_a_picture`.
- [x] Editing text on the page (p. 139), and all eight list styles survive publishing
      <br>Evidence: `Text.test_all_eight_list_styles_publish_their_css_list_style_type`.
- [x] Spell check
      <br>Not in X8's chapter 10 — it is ours, carried from the Python build's
      Format menu — but it is on Jan's menu, so it is in the register and it is
      driven. **Its own red line is written down**: the suggester walks
      single-character edits and does not transpose, so `teh` is correctly
      refused and `the` is not among what it offers back. The case asserts that
      suggestions come, not which. Evidence:
      `Text.test_the_spell_checker_finds_a_misspelling_and_leaves_a_word_alone`
      (skipped where the machine has no system dictionary — a skip is not
      evidence, and this is the one line in the register that can lose its
      evidence to the machine it runs on).

## K. Assets for creativity  (guide ch. 11, p. 141)

- [x] Using assets (p. 142): one file in the output however many objects use it
      <br>The thing that makes an asset an asset rather than a copy, and it is
      checked in the published folder rather than in the model. Evidence:
      `Assets.test_an_asset_is_stored_once_and_published_once_however_often_used`.
- [x] The same picture added twice is the same key
      <br>Content-addressed, so dragging the same photo in twice does not double
      the size of the site. Evidence: `Assets.test_the_same_asset_added_twice_is_the_same_key`.
- [x] Asset browsing (p. 144) and custom assets (p. 149) — the Assets panel, drag onto the page
      <br>Video `EQadNJNWNr8` (*X7: Design Your Own Website with Drag and Drop
      Simplicity*). The panel is one of section **A**'s fourteen, which says
      nothing about whether a thumbnail dropped on the page becomes anything —
      so the drop itself is driven, down the one path `place_asset_at` that the
      drop and the double-click share, including its refusal of a key the site
      has not got. Evidence: `Assets.test_an_asset_dragged_onto_the_page_lands_as_a_picture_there`.
- [x] The QuickShape gallery: 20 presets, each published as SVG
      <br>X8's own asset range is Serif artwork and is not shippable here. These
      twenty are ours and are **drawn from code**, which is what makes them
      shippable at all — the same rule GRAPHICartist's textures and brushes are
      generated under. Evidence: `Assets.test_the_quickshape_gallery_publishes_every_preset_as_svg`.
- [x] Type as an asset: a Google font used on a page is linked from **that page's** head
      <br>Per page and not site-wide, so a page that uses none fetches none —
      and the case drives the negative too, which is the half that silently
      regresses. Evidence: `Assets.test_a_google_font_used_on_a_page_is_linked_from_that_pages_head`.

## L. Previewing and publishing  (guide ch. 12, p. 153)

- [x] Tasks (p. 154) — the Task Monitor, as a Studio panel
      <br>Counted in section **A**'s fourteen.
- [x] Previewing (p. 155): website, tablet and phone
      <br>The half of X8's mobile story that survives: not a second site, a
      second width. Evidence: `PreviewingAndPublishing.test_the_device_preview_offers_website_phone_and_tablet`.
- [x] Publishing to a folder (p. 157): one file per page plus one stylesheet
      <br>Asserted as the exact set of files written, so a stray artefact in the
      output folder fails. Evidence:
      `PreviewingAndPublishing.test_publishing_writes_a_file_per_page_plus_one_stylesheet`.
- [x] Publishing to a third-party host (p. 157) over FTP
      <br>Video `hhrhh9802Tk` (*Setting up third party hosting*). Driven against
      a recording stand-in rather than a server: the walk and the `mkd` order
      are the part that breaks, and they need no network to check. Evidence:
      `PreviewingAndPublishing.test_the_ftp_walker_sends_every_file_and_makes_every_folder`.
- [x] Quick Publish (p. 159): a second publish rewrites only the page that changed
      <br>Measured off `publish_site.last_stats` rather than mtimes, because a
      filesystem with second granularity cannot tell. Evidence:
      `PreviewingAndPublishing.test_a_second_publish_rewrites_only_the_page_that_changed`.
- [x] One responsive page instead of X8's separate mobile site
      <br>Video `afk-vV-4NIw` (*Mobile Sites are Easy with WebPlus X6*). X8
      published a second site at a second address; this reflows the one page,
      and the ordering is the part that can silently be wrong — the phone column
      must follow the design's top-to-bottom reading order and not the DOM.
      Evidence: `PreviewingAndPublishing.test_the_responsive_publish_reflows_every_object_by_its_design_order`.
- [x] **Every one of the 38 object types publishes an element the mobile CSS can find**
      <br>This is the census that found the Visitor Counter. `lift()` rewrites
      `class="obj …" style="…"` into an `id="oN"` plus a hoisted rule, and the
      phone media query emits its `order` and `max-width` against that id. An
      object whose markup put `id=` *in between* was skipped by the rewrite,
      kept a long inline style, and had its mobile override written against an
      id that was on no element — so the counter never reflowed, on any site,
      and nothing on screen said so. Thirty-eight types, each one placed,
      published and looked for. Fixed in this change. Evidence:
      `PreviewingAndPublishing.test_every_object_type_publishes_an_element_the_mobile_css_can_find`.
- [x] Cookie consent banner on every page, with no outside script
      <br>Video `9x4WTj519Mc` (*X7/X8: Cookie Control Scripts*). Serif's answer
      was a third-party script you pasted in; ours is emitted, so there is
      nothing to paste and nothing that can be withdrawn. The case asserts the
      banner is on **both** published pages and that `cookieconsent.min.js` is
      on neither. Evidence:
      `PreviewingAndPublishing.test_the_cookie_banner_publishes_on_every_page_with_no_outside_script`.
- [x] Analytics id and custom head code, in the head
      <br>Evidence: `PreviewingAndPublishing.test_analytics_and_custom_head_code_land_in_the_head`.
- [x] `sitemap.xml` and `robots.txt`, on a base URL
      <br>Ours, not X8's — and conditional on an absolute base URL for a reason:
      a sitemap of relative URLs is worse than no sitemap. The case drives both
      sides of that condition. Evidence:
      `PreviewingAndPublishing.test_a_base_url_turns_on_the_sitemap_and_robots_points_at_it`.
- [ ] **Publishing to WebPlus.net (p. 156)** — *declined.* Serif's own paid hosting, retired with the product, and three of the 31 videos are about setting it up. There is nothing to build: the destination does not exist. Publishing to a folder and publishing over FTP are both ticked above and between them reach every host that does.

## M. The inert census

What is on the window and does nothing, **counted rather than remembered**.
GRAPHICartist has one of these per control and it is the half of its register
that catches the failure a parity list cannot: a command that is present,
enabled, documented — and wired to a hint that says it is not built. Those are
not gaps in the register; they are gaps *behind* it.

- [x] **Five controls are shipped inert, and the register names all five**
      <br>**Node Edit**, **Pen / Curve** and **Hotspot** on the tool rail, each
      of which says so in a hint when clicked; **Edit Properties** and
      **Position Image** on the photo bar, which go to `serif_stub` and say
      "part of the Serif suite, not available in this clone". The case walks the
      real menus and toolbars for that wording and asserts the set is **exactly**
      those five — so a sixth stub, or one of these five quietly going live
      without the register moving, fails. Evidence:
      `TheInertCensus.test_the_inert_controls_are_exactly_the_five_the_register_names`.
- [x] **Every other action on the window is connected to something**
      <br>A `QAction` with no receiver is a menu item that does nothing at all,
      which is a worse failure than an honest stub because nothing on screen
      says so. Every action on every menu and every toolbar, less the five
      above, the submenus, the disabled and the `QWidgetAction`s that are
      widgets parked on a bar rather than commands. Evidence:
      `TheInertCensus.test_every_other_action_on_the_window_is_connected_to_something`.
- [x] **Every tool on the rail inserts a type the publisher knows**
      <br>The rail and `DEF` are two lists that must stay one list: a tool that
      inserts a type the renderer has no branch for is a tool that drops an
      invisible object on the page. Evidence:
      `TheInertCensus.test_every_tool_on_the_rail_is_a_type_the_publisher_knows`.
- [x] **Every Insert-menu entry has a tool or a command behind it** (30+ rows)
      <br>Evidence: `TheInertCensus.test_every_insert_menu_entry_has_a_tool_or_a_command_behind_it`.

The three rail stubs are one gap and not three: **Node Edit**, **Pen / Curve**
and **Hotspot** all want a polygon editor on the canvas that does not exist.
Section **D**'s hotspot line is where that is written down.

## N. Serif's 31 WebPlus videos

Catalogued on JAN-596 from Serif's own channel (*Serif YouTube video index —
113 videos across PagePlus, DrawPlus, WebPlus*). Every one is either matched to
a line above or declined with a reason. **Twenty-seven matched, four declined**,
and the four are Serif's own paid hosting and an email service that no longer
exists — written in rather than left out, because a register that silently
omits them reads as incomplete and one that declines them reads as finished.

| video | title | where |
| --- | --- | --- |
| `3vH4ytouYco` | WebPlus X8 Overview | **A** — the window, tour for tour. Also the video id the YouTube embed case publishes |
| `TW2IXucNY2M` | See What's New in Serif WebPlus X8 | **A** Task Monitor, **E** Slider, **H** Audio Player, **K** Assets — X8's own new-features list (p. 3) |
| `Q4RiUElH8nw` | X8 Tutorial — Discover WebPlus | **A** |
| `xW3Kro_gUqE` | X8 Tutorial — Quick Start | **B** Startup Assistant + templates |
| `QYcBElNSjqc` | X7/X8 — Pictures 1: The Basics | **C** picture frames |
| `2CG_d6bOx30` | X7/X8 — Pictures 2: Positioning | **C** the three fits — the case names this video |
| `_Fjpc1A7SCQ` | X7/X8 — Pictures 3: Cutout Studio | **C** Cutout Studio — the case names this video |
| `9x4WTj519Mc` | X7/X8 — Cookie Control Scripts | **L** cookie banner — the case names this video |
| `hhrhh9802Tk` | X7/X8 — Setting up third party hosting | **L** FTP — the case names this video |
| `EQadNJNWNr8` | X7 — Design Your Own Website with Drag and Drop Simplicity | **K** Assets panel and the drop onto the page |
| `fq1Goq_AVqc` | X7 Tutorial — Quick Start! | **B** |
| `rh5tpbqz0is` | X6 Tutorial — Creating a Site From Scratch | **B** start from scratch (p. 18) |
| `ec9tYm2u2ag` | X6 Tutorial — QuickStart! | **B** |
| `CdhBO4vrkAc` | X6 — Create a Website Now! | **B** design templates |
| `xv5jjwyypyY` | Customizing a Website is So Easy with WebPlus X6 | **B** templates and their colour schemes |
| `afk-vV-4NIw` | Mobile Sites are Easy with WebPlus X6 | **L** one responsive page — and the line says how it differs |
| `t-_lrAm6PKA` | WebPlus X6 Makes E-commerce Easy | **F** PayPal, three modes — the case names this video |
| `Iw1zpiRg8Ec` | X5 Tutorial — Creating a Site From Scratch | **B** |
| `gEKxFr40Vsk` | X5 Tutorial — Getting Started | **B** |
| `VNk5KHv1ziI` | X5 — Create a Website Now! | **B** |
| `BeKEqa6roXA` | X4 Tutorial — Hyperlinks & Anchors | **D** all five link kinds — the case names this video |
| `9GiepfMPAhM` | X4 Tutorial — Quick Start | **B** |
| `6fWKQvEs3WY` | X4 Web Design Software — Overview | **A** |
| `UGLjvup6Ess` | WebPlus X2 Overview | **A** — an older window, every feature in it a subset of X8's |
| `7IDqx3ra9VQ` | Add Gadgets with the Free Web Designer, WebPlus Starter Edition | **F** the HTML/embed object — the case names this video |
| `_6y9Mn_rFa4` | Free Web Design with Serif WebPlus Starter Edition | **A**/**B** — the Starter Edition is X6 with features removed; nothing in it is outside this register |
| `0BqakbNPvzI` | Get Online, Publish Your Site Using the Free WebPlus Starter Edition | **L** publish to a folder, and FTP |
| `38qXxjzD6Y8` | Creating a Webplus.net Email Account | **declined** — an email service on Serif's hosting. It was retired with the product and WEBcreator is a web designer, not a mail host |
| `jziiPZ8vMrI` | X7/X8 — Hosting 1: Setting up WebPlus.net Hosting | **declined** — Serif's own paid hosting; the destination does not exist (section **L**) |
| `_OXLLfvHdgk` | X7/X8 — Hosting 2: Configuring WebPlus | **declined** — the same, from the WebPlus end: the publish dialog's WebPlus.net account fields |
| `8zRhQ842kOw` | X7/X8 — Hosting 3: Creating Email Accounts | **declined** — the same as `38qXxjzD6Y8`, tutorial length |

## Chapters 13 and 14

Chapter 13 is *Contacting Serif* and *Credits*, and chapter 14 is the guide's
own index. Neither describes anything a site builder does. Help ▸ About and the
two bundled guides are section **A**'s Help row.

---

## What is open, in one place

Seven boxes, every one of them with a reason written above:

1. **B** — Backing up your site to web / Maintain Web Site. *Declined*: Serif's FTP account, and a file manager's job.
2. **C** — WritePlus and the story overflow model. *Open*: the editor is a day's work; the overflow model is not wanted.
3. **C** — Linked pictures and the Resource Manager. *Open*: a real shortfall, traded against content-addressed assets.
4. **D** — Hotspots. *Open*: waiting on a polygon editor, which **M**'s three rail stubs all wait on too.
5. **F** — Blog, forum, login, membership, mailing lists. *Open on three of five*: it is a server; two have an embed answer today.
6. **G** — Facebook, Twitter and Google +1 widgets. *Declined*: one is shut down, two are visitor profiling, and the purpose is met by the Open Graph line.
7. **L** — Publishing to WebPlus.net. *Declined*: the destination does not exist.
