# Feature parity checklist — WEBcreator

The target is **Serif WebPlus X8**, the last version. Sections **A**–**L**
below follow the chapters of the published X8 user guide
(`docs/reference/webplus-x8-user-guide.pdf`, 167pp; the extracted text is
beside it as `.txt`, and `webplus-x7-user-guide.pdf` is here too because four
of Serif's tutorial videos are labelled X7/X8 and the X7 guide is the one
whose page numbers they match). Page numbers refer to the X8 guide.

Section **M** is the inert census — what is on the window and does nothing,
counted rather than remembered. Section **N** is Serif's own 31 WebPlus videos,
each one either matched to a line above or declined with a reason — **and as of
JAN-677 each one watched, not read off its title**. Section **O** is the other
axis: what WEBcreator has that X8 never had, pinned so a refactor cannot drop
it quietly. After **N**, and before **O**, is the triage of the 123 WebPlus
topics in `research/serif-forum-wishlist.md` §4, one verdict per item.

## Two passes, and what the second one changed

JAN-619 built **A**–**N** against the published X8 guide and against *Serif's
video index* — 31 titles. JAN-677 is the second pass and it had three sources
the first did not: the videos' **captions** (JAN-674), the **forum corpus**
(390 topics, 3,593 posts) and a measurement of this app against both.

It did not confirm the first pass. It moved eight of section **N**'s lines,
because a title is not a demonstration: `3vH4ytouYco` is a feature advert and
not the window tour **A** claimed, `2CG_d6bOx30` turns out to be ten minutes of
the two controls section **M** then listed as stubs (JAN-689 built both), and
`TW2IXucNY2M` — X8's own new-features reel — names a watermarker, a magnifier,
an animation set and a smooth scroll that **no line of this register
mentioned**, and three of those four were already built in this app and ticked
nowhere in it. A register assembled from titles says
what somebody skimmed. That is the mistake this pass exists to undo, and it is
the same mistake, one level up, that `grep` is to the suite.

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

**How many cases, ticks and open boxes there are is not written on this page.**
It is counted:

```
python3 tools/parity-counts.py
```

which prints the totals and a per-section breakdown. Why it is a command and
not a number is the next paragraph, and it is the most-repeated defect in this
document's history.

One case skips (the spell-checker's, on a machine with no system dictionary).
The suite needs nothing installed beyond PySide6 and runs headless under
`QT_QPA_PLATFORM=offscreen`. Two cases step aside when an optional library is
absent and say so (`Pillow` for the picture adjustments, `BeautifulSoup` for the
folder import); on this machine both are present and both ran.

Every case is cited by name below, so every case belongs to a box — and
from JAN-694 that is *checked* rather than asserted: the set of `def test_`
in `test_parity.py` and the set of names cited in this file were compared
both ways round, and nothing is cited that does not exist and nothing is
defined that no box claims.
**Four ticked boxes name no case of their own**
and each says where its evidence is instead: section **A**'s installer line
(shell, not Python, and the only tick in this document resting on something
outside the suite), section **B**'s start-from-scratch line (`tpl_blank`, which
every other case in the file is built on), section **L**'s Task Monitor line
(counted in **A**'s fourteen panels) and section **O**'s WebPlus-importer line
(its own suite, `test_webplus_import.py`, which needs Jan's archive). Those
four are listed here rather than left to be noticed.

**The numbers are counted by a tool now, and the reason is two defects and not
one.** This page used to carry two totals and a composition line at its head,
and asked each card to re-derive them; card after card moved the boxes and left
the totals. The head of the document was claiming **109 cases against a suite of
117, and 100 ticks against 103 boxes** by the time JAN-679 rebased onto it —
JAN-689, JAN-698 and JAN-691 had each added cases and none of the three had
moved a total, and the same gap was there before JAN-652 and JAN-688 closed it
by hand. Writing the recipe out in prose, which is what this paragraph used to
do, did not stop it happening again.

That was the first defect. The second is that two totals and a composition line
at a fixed place in one file, which **every** card must rewrite, make any two
cards conflict there by construction however different the boxes they ticked
were. Measured on 16 December 2026, five open pull requests conflicted over
WEBcreator and the register's whole share of the conflict was these lines: the
per-section boxes, where the cards' actual work was, merged clean (JAN-715).

So the recipe is `tools/parity-counts.py`, it runs in 30 ms, and this page no
longer states a total anywhere. **A card that ticks a box should tick the box
and nothing else.** The one number left to keep by hand is the per-section
figure a box's own prose quotes — "fourteen panels", "the three fits" — which
belongs to that box, is changed only by the card changing that box, and so
collides with nobody.

**The open count rose before it fell, and that was the pass working, not the app
getting worse.** It went from 7 to 19 on JAN-677: twelve of the nineteen were
new and every one was found by watching a video or re-reading a forum post, so
nothing regressed and nothing was lost. It has come down since, a card at a
time. **Which card closed which box, and what each one found, is written once —
in the struck list under *What is open, in one place* at the foot of this
document**, where each closure is its own numbered item. It used to be written
there and twice more up here, which is three copies of the same news for a card
to keep in step and two places for two cards to collide; see the paragraph on
counting above, which is the same defect in smaller type.

One thing that belongs here rather than in any single item, because it is a
statement about the register and not about a box: **every box this register has
closed by measuring the published page has also corrected the register's own
description of that box** — JAN-684's tablet band, JAN-688's headings, JAN-652's
linked pictures, JAN-689's picture positioning, JAN-692's store (which corrected
the *ticked* box beside it), JAN-679's WritePlus. The exception proves it is
about measurement and not about luck: JAN-691's untyped form field closed exactly
along the line its entry had drawn, and it is the one in the run that was closed
from a description rather than from a reading. A box is a hypothesis until
somebody publishes a page and looks at it.

**One thing neither count can catch, and JAN-694 added the check for it.** A case
name cited in this file that no longer exists in `test_parity.py` is a box resting
on nothing, and a case defined there that no box claims is evidence nobody is
reading. Neither shows up in a total, so both sets are compared *both ways round*.
They came back equal.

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

## How a box is addressed

Every box opens with its own id — its section's letter and a two-digit number:

```
- [x] `A-03` Context toolbar that swaps contents per tool and per selection ...
```

**An id is written once and never reused.** A card, a commit message or a branch
says *tick `L-04`*, *add `C-11`*, *reword `J-02`* and means one box, and which
box it means does not change when the prose does. It is the same rule *What is
open, in one place* already keeps for its closure numbers — *"the numbering
never changes, so a card citing a number still points at the same box"* — now
held by every box in the document rather than by the closed ones only. The two
schemes are separate and stay separate: a number down there names a **closure**,
an id up here names a **box**.

That rule is here because of what the prose cost. Before the ids the only way a
branch could say which box it meant was to quote it, so two branches that agreed
about a box could not both touch it without colliding on its text. On JAN-835
six pull requests against PAINTcanvas's register did exactly that, and seven of
the twelve conflicting regions were two branches editing the *same box* because
both had learned something about it. Two branches touching different ids now
touch different lines, even inside one section.

So, to change a box:

- **Tick, reword or correct one** — edit the line carrying that id and leave the
  id alone. Rewording never renumbers: the id is the only handle a card written
  last week still has.
- **Add one** — take the next free id for its section, which
  `python3 tools/parity-counts.py` prints at the end of each section's row. One
  *past the highest* written there, never the first gap.
- **Remove one** — the id retires with it. Nothing takes `C-04` again.
- **Move one between sections** — it takes a new id in the section it arrives
  in, because the letter *is* the section. The old id is retired, not
  re-pointed; say which it was in the commit message.

Two branches that add a box to the same section on the same day will be given
the same next id and will collide on one line. **That is the right failure.** A
conflict over an id costs thirty seconds; two boxes for one gap merging clean is
the quiet double-count nothing catches by reading the diff.

`python3 tools/check-parity-register.py` refuses a register with a box carrying
no id, an id used twice, an id whose letter is not the section it sits in, a box
ticked in one place and open in another, or a conflict marker left behind — and
it asks the one question the ids cannot answer, which is whether two boxes with
*different* ids open the same way.

---

## A. The window  (guide ch. 1–2, p. 11)

- [x] `A-01` Menu bar: File, Edit, View, Insert, Format, Arrange, Preview, Publish, SEO, Help
      <br>Ten rows, asserted item for item. **SEO is ours and not X8's** — X8 had
      no notion of a sitemap, `robots.txt`, Open Graph or structured data, and
      those are the four things a site published in 2026 is judged on before
      anybody looks at it. Evidence: `TheWindow.test_the_menu_bar_is_the_eight_rows_the_register_lists`.
- [x] `A-02` Five toolbars — Standard, Insert, Context, Photo tools, Tools rail — each with its own View-menu toggle
      <br>The toggle is the bar's own `toggleViewAction()`, not a second action
      that sets the same state, so a bar the user puts away comes back from the
      menu it went to and the two cannot disagree. Evidence:
      `TheWindow.test_every_toolbar_in_the_register_is_built_and_can_be_hidden`.
- [x] `A-03` Context toolbar that swaps contents per tool and per selection (p. 12)
      <br>Driven through `M`'s rail census rather than by enumerating states:
      every tool on the rail inserts a type the publisher has a branch for, so
      a tool that swapped in a row for an object the renderer cannot draw fails
      there. Evidence: `TheInertCensus.test_every_tool_on_the_rail_is_a_type_the_publisher_knows`.
- [x] `A-04` The Studio: 14 dockable panels (p. 12) — Site, Swatches, Colour, Line, Transparency, Transform, Layers, Fonts, Assets, Character, Paragraph, Align, Styles, **Task Monitor**
      <br>The Task Monitor is X8's headline new feature (p. 3) and is a panel
      here rather than a dialog, because a list of what is still wrong with the
      site is only useful while you are working on the site. A Studio tab is
      counted as a dock the user can move, float and close again, which is what
      distinguishes the fourteen from the hint row at the base of the window —
      that is also a `QDockWidget`, but pinned with `NoDockWidgetFeatures` and no
      grab handle, so it is chrome and not a panel (JAN-620). Evidence:
      `TheWindow.test_the_studio_is_fourteen_panels_including_the_task_monitor`.
- [x] `A-05` Hint row under the canvas, status row under that: the current tool, the selection, and a live cursor readout
      <br>Two rows as of JAN-620; it was one until then, with the hint sharing
      the status bar with the page and zoom readouts. Evidence:
      `TheWindow.test_the_base_of_the_window_is_a_hint_row_over_a_status_row`.
- [x] `A-06` Rulers, grid, snap-to-grid and crosshair, each a View-menu tick
      <br>Each is triggered **twice**: once to prove the tick changes the thing
      it names, once to put the window back. `trigger()` on a checkable action
      flips the check itself, so setting the state first and then triggering
      would fire the slot with the state it started from — which is exactly how
      a case like this passes against a dead control. Evidence:
      `TheWindow.test_rulers_grid_snap_and_crosshair_each_change_the_thing_they_name`.
- [x] `A-07` Zoom in, zoom out, 100% and fit-to-window
      <br>Read off `view.zoom` after each, not off the control. Evidence:
      `TheWindow.test_the_four_zoom_commands_move_the_view`.
- [x] `A-08` View HTML: the canvas swaps for the source the page would publish
      <br>Not a preview of a preview — the text in the pane is `page_html`
      itself, the same call the publisher makes, so the two cannot drift.
      Evidence: `TheWindow.test_view_html_swaps_the_canvas_for_the_page_that_would_publish`.
- [x] `A-09` Startup Assistant (p. 12): new, open, and the route in from a `.wpp`
      <br>Reachable before a site exists, which is the whole point of the
      screen, and the WebPlus route is on it because a WebPlus user's first act
      is to open what they already have. The importer itself has its own suite,
      `test_webplus_import.py`, which needs Jan's archive and so is not part of
      this register's 88 — section **O** is where that importer is a box of its
      own. Evidence:
      `TheWindow.test_the_startup_assistant_offers_new_open_and_the_webplus_route`.
- [x] `A-10` Light / dark / follow-the-desktop appearance
      <br>Ours, not X8's. Evidence: `TheWindow.test_the_appearance_submenu_offers_the_three_modes`.
- [x] `A-11` Help: User Guide, Quick Start Guide, Check for Updates, and Buy Me a Coffee last behind its own separator
      <br>Not X8's Help menu: two guides of our own (`manual.html`,
      `quickstart.html`, both in this folder), the updater, and the coffee link
      where it sits in every other app in the collection. Evidence:
      `TheWindow.test_the_help_row_is_ours_and_ends_with_the_coffee`.
- [x] `A-12` Installation (p. 8) — `install.sh`, `install.ps1`, `uninstall.sh`, desktop entry and MIME type
      <br>Not driven by this suite and not claimed as if it were: the installer
      is shell and PowerShell, its evidence is `tools/repo-audit.sh` and the
      install changelog in `janszafranski/webcreator-deploy`, and this line is
      ticked on those rather than on a case in `test_parity.py`. **It is the one
      ticked line in this document with no case behind it**, which is said here
      rather than left for somebody to discover.

## B. Sites and pages  (guide ch. 2, p. 11)

- [x] `B-01` 89 X8 design templates, each with its colour schemes (p. 14)
      <br>`serif-templates.json` carries Serif's *structure* — page names, file
      names, the page tree and the scheme names — and nothing of Serif's
      artwork: every page that comes out is drawn here, in the scheme you pick.
      That is the same clean-room rule GRAPHICartist's asset packs keep.
      Evidence: `SitesAndPages.test_the_eighty_nine_x8_design_templates_are_catalogued_and_build`.
- [x] `B-02` Start a site from scratch (p. 18)
      <br>`tpl_blank` is the one every other case in the suite is built on.
- [x] `B-03` Open an existing site (p. 19), and the document survives the round trip
      <br>Not a format test for its own sake: every other case in this file
      would pass on a document that could not be saved. Evidence:
      `SitesAndPages.test_a_site_survives_being_written_and_read_back`.
- [x] `B-04` Site structure (p. 20): add, remove, reorder and indent pages
      <br>Indenting is what makes a page a child, and chapter **D**'s drop-down
      menu is downstream of it. The delete confirmation is stubbed in the case
      because the case is about the page list, not the dialog. Evidence:
      `SitesAndPages.test_pages_are_added_removed_reordered_and_indented`.
- [x] `B-05` Master pages (p. 23): a master's objects appear on every page that uses it
      <br>Checked across two published files rather than in the model, which is
      the only place the claim can actually be wrong. Evidence:
      `SitesAndPages.test_a_master_pages_objects_appear_on_every_page_that_uses_it`.
- [x] `B-06` Site properties (p. 22) and page properties (p. 30): background colour, with the page beating the site
      <br>Evidence: `SitesAndPages.test_page_and_site_background_colour_reach_the_published_page`.
- [x] `B-07` A page can be kept out of the navigation bar (p. 30)
      <br>A thank-you page is in the site and not in the menu, which needs the
      nav to read the flag rather than the page list. Video `BeKEqa6roXA` opens
      on exactly this — the grey pages with no red tick — and `9GiepfMPAhM` and
      `gEKxFr40Vsk` both demonstrate it too. Evidence:
      `SitesAndPages.test_a_page_can_be_kept_out_of_the_navigation_bar`.
- [x] `B-08` An object can be attached to the **bottom** of the page, and stays there however tall the page is
      <br>Videos `rh5tpbqz0is` and `Iw1zpiRg8Ec`, both of which put a copyright
      line on a master page and say *"if I attach it to the bottom of the page,
      it will always appear at the bottom of any page that uses this master"*.
      Found by watching, not by reading: the feature was built and in no line of
      this register. The claim is only checkable in the output, where the
      footer's `top` has to move with the page's own height, so the case
      publishes a 600px page and a 2400px page and subtracts. Evidence:
      `PreviewingAndPublishing.test_an_object_anchored_to_the_bottom_stays_there_on_a_taller_page`.
- [x] `B-09` **A favicon, set in Site Properties** — video `rh5tpbqz0is` sets *"the
      site's favourites icon"* in the site properties dialog, next to the
      search-engine description. **Help ▸ Settings… ▸ Site ▸ Favourites icon (favicon)**
      is the field; `picture_uri` passes PNG/JPEG/GIF/WebP straight through and
      re-encodes everything else — including a `.ico` — as PNG, so any picture
      file works. The asset is copied into the published folder through the same
      `img()` every other picture goes through, and one `<link rel="icon">` with
      the right `type` goes into **every** page's head, not just the home page's.
      <br>Three things have to be true together or the tab stays blank, and the
      third is the one that rots: a link naming a file that was never copied out
      is exactly as blank as no link at all and looks right in the source. So
      the case asserts the link, asserts it on every page, and `os.path.isfile`s
      the thing it points at. A second case pins the empty case — no icon
      chosen emits no `<link>`, so a site that never set one keeps the head it
      had and no browser is sent after a 404. Evidence:
      `SitesAndPages.test_a_favicon_is_copied_out_and_linked_in_the_head_of_every_page`,
      `…test_a_site_with_no_favicon_publishes_no_icon_link_at_all`.
      <br>**One bug came out with it.** `asset_refs()` — the one rule that
      decides both the Resource Manager's *Used* column and what a save writes
      out, unified by JAN-652 — counted references from *objects*, plus
      `bgimage` and the watermark. A favicon is pointed at by the **site**, so
      the first save after choosing one would have deleted the picture and left
      the field still naming it. Three lines in `asset_refs()` fix it —
      `…test_a_favicon_survives_being_saved_and_is_not_pruned_as_unused` — and
      **the same hole was open on social-preview images**, which are referenced
      from `seo.og_image`, per-site and per-page, and nowhere else. Those are
      counted there too now. That one predates this card and was never in this
      register; JAN-652's rewrite of the rule widened it from four reference
      kinds to a dozen and still did not reach it, because every one of the
      twelve is a picture an *object* points at. A rule about what a document
      references has to be read from the document down, not from the objects up.
- [ ] `B-10` **Backing up your site to web (p. 30) / Maintain Web Site** — *declined, not deferred.* The whole feature is "download your `.wpp` back off the Serif FTP account you published it to". The account is WebPlus.net's, the service was retired with the product, and the general case — get a file back off an FTP server — is a file manager's job and not a web designer's. The thing the feature was really for, not losing the project, is `.wcr` files on disk and whatever Jan's machine already backs up. This is the same shape of refusal as GRAPHICartist's Flash SWF line.

## C. Layout items  (guide ch. 3, p. 33)

- [x] `C-01` Text frames (p. 34), published as their text
      <br>Evidence: `LayoutItems.test_a_text_frame_publishes_its_text`.
- [x] `C-02` Pictures (p. 36) in each of the four fits — cover, contain, stretch, none
      <br>Video `QYcBElNSjqc` (*Pictures 1: The Basics*) is the insert, and the
      fit has to survive publishing, so the case reads `object-fit` out of the
      written file for each of them. Three until JAN-689 added `none` — X8's
      *original size, no scaling* — which is why the case renamed. Evidence:
      `LayoutItems.test_a_picture_frame_publishes_an_img_in_each_of_the_four_fits`.
      <br>**The video this line used to cite was the wrong one.** JAN-619 named
      `2CG_d6bOx30` (*Pictures 2: Positioning*) here on the strength of its
      title. Watched, that video is ten minutes of **Position Image** and
      **Edit Properties** — which were then section **M**'s two inert controls —
      and the fits are half a sentence at the end of it. The box below is where
      that video belongs and it is where the fourth mode was built.
- [x] `C-03` **Panning and zooming a picture inside its frame, and the fourth scaling mode (p. 38)** — video `2CG_d6bOx30`, in full
      <br>X8 gave a framed picture an on-page control bar: *Position Image*
      (pan the photo inside the frame), zoom in and out, rotate inside the
      frame, and *Edit Properties ▸ Picture Frame* with **four** scaling modes —
      maximum fit, minimum fit, stretch, and the original size with no scaling —
      plus vertical and horizontal alignment. **This was the one box in the
      register where the stub census and a parity gap were the same gap**: the
      two controls that did the rest were section **M**'s two `serif_stub`
      entries. JAN-689 built all of it, which took the census from five to
      three; JAN-653 took the remaining three and it is empty.
      <br>**Position Image is a tool on the canvas**, not a dialog: it arms a
      pan on a selected frame and the drag moves the photo inside it while the
      frame's own x/y do not change. The pan, the frame alignment and X8's two
      alignment drop-downs are **one pair of numbers** (`posx` / `posy`,
      published as `object-position`) — the dialog is where you type them and
      the drag is where you feel them, and `framed_image_rect` is the one
      function the canvas and the browser both get their arithmetic from, so the
      page shows what the editor showed. Zoom is a scale factor over the fit and
      rotation turns the image inside the frame, both as a `transform` on the
      `<img>` whose origin is the point being panned to — so zooming in does not
      undo the pan. None of the four is emitted at its default, so a picture
      nobody has positioned publishes the bytes it always published.
      <br>Evidence, four cases:
      `LayoutItems.test_a_picture_frame_publishes_an_img_in_each_of_the_four_fits`
      (the fourth mode, `object-fit:none`, read out of the file beside the other
      three), `…test_a_positioned_photo_publishes_object_position_and_a_frame_transform`
      (both CSS properties out of the file, **and** the negative — an untouched
      frame's inline style matched exactly, so nothing extra is emitted),
      `…test_the_position_image_tool_drags_the_photo_inside_a_frame_that_stays_put`
      (the real canvas, real mouse events, the percentages *and* the frame
      staying put), and
      `…test_the_picture_frame_dialog_and_the_in_frame_zoom_and_rotate_are_live`
      (the real dialog, found by object name, read and written back).
- [x] `C-04` **Watermarking the published photos**
      <br>Named in X8's own new-features video `TW2IXucNY2M` (*"the new
      watermarking feature lets you imprint your own digital mark onto all of
      your photos"*) and in **no line of this register** until JAN-677. Text or
      a logo, five positions plus tile, opacity and scale, and a size floor so
      icons and buttons are not stamped. The half that is silently
      unforgivable is *which* copy gets the mark: stamping `site['assets']`
      would burn it into the project file with no way back, so the case
      publishes the same photo twice and asserts the bytes on disk differ while
      the asset string does not. Evidence:
      `LayoutItems.test_the_watermark_stamps_the_published_photo_and_never_the_asset`.
- [x] `C-05` **Picture adjustments in the app — X8's PhotoLab, in the part that matters**
      <br>PhotoLab is named in videos `Q4RiUElH8nw`, `CdhBO4vrkAc` and
      `6fWKQvEs3WY`. It was a *PhotoLab (PAINTcanvas)* button on the photo bar
      until JAN-749 took it off — it was one of three buttons there and on the
      Apps bar calling the one `edit_in_paint()`, which is the triplicate Jan
      counted (*"you have 'paint canvas' option 3 times on icon bar"*). The eleven
      adjustments it existed for — auto-contrast, greyscale, sepia, invert,
      brighter, darker, contrast, two saturations, sharpen, blur — are on the
      picture's own context menu and are real, and *Edit in PAINTcanvas* is
      beside them for anything beyond. Driven down `adjust_picture`, the same
      call the menu makes, and read back off the asset. Evidence:
      `LayoutItems.test_a_picture_adjustment_rewrites_the_assets_own_pixels`.
- [x] `C-06` **Cutout Studio** — the background comes off and the subject stays
      <br>Video `_Fjpc1A7SCQ` (*Pictures 3: Cutout Studio*). Driven rather than
      opened: a red square on white, the Discard wand on a white corner, OK, and
      then the two pixels that matter are read out of `result_rgba`. A case that
      only built the dialog would pass against a studio whose wand did nothing,
      which is the whole of what this feature is. Evidence:
      `LayoutItems.test_the_cutout_studio_takes_the_background_off_and_keeps_the_subject`.
      <br>**Watched against ours, control for control.** Serif's studio has a
      discard brush, a keep brush, erase, a grow-tolerance toggle with a value
      and a zoom slider — **and so does this one**, which is the answer the
      caption pass was for: the tick was taken on a title and it holds up.
      <br>***Show tinted*, closed by JAN-929.** This entry used to argue that the
      checkerboard answered the same question as Serif's tinted view and so the
      tint was a difference on purpose. The transcript grain on JAN-622 took that
      apart: three videos, across PagePlus, DrawPlus and WebPlus, teach the studio
      with the same sentence — *"to get a better idea of the areas that are to be
      kept and those that are to be discarded I can click the **show tinted**
      button — areas marked in red will be discarded"*. The checkerboard says
      *that* a pixel goes; it paints out *what* goes with it, which is exactly
      what you are looking for on a fiddly edge (*"you can see the area around the
      cat's ear hasn't been removed"*). **Show tinted** is now a checkbox beside
      **Show outline**, default off, and the two are independent rather than a
      radio pair, as they are in the videos. Evidence:
      `LayoutItems.test_show_tinted_reddens_what_is_to_be_discarded_without_hiding_it`.
      <br>What Serif has and this still does not is a preview mode whose
      background colour you can change; the tinted view and the checkerboard
      between them answer the edge question, so that one stays out on purpose.
- [x] `C-07` Panels (p. 42), and a new panel goes behind what is already on the page
      <br>A panel is the X8 layout primitive the other two apps have no
      equivalent of: a styled box that groups what is dropped on it. The
      z-order is the part that is silently wrong if nobody checks — a panel
      inserted on top of the text it is meant to sit behind looks like the text
      was deleted. Evidence: `LayoutItems.test_a_panel_publishes_as_a_box_and_sits_behind_what_is_on_it`.
- [x] `C-08` Tables (p. 45): every cell published, with a head row
      <br>Evidence: `LayoutItems.test_a_table_publishes_every_cell_with_a_head_row`.
- [x] `C-09` **WritePlus's editor, on one frame's text, and none of the story overflow model (p. 35)**
      <br>**Closed by JAN-679 — the editor half only**, and the entry it replaces
      is kept here because the line it drew is the scope of the fix. It read:
      *"in X8 a text frame holds a story, text that does not fit goes into a
      hidden overflow area, and WritePlus is the separate editor you write it in.
      None of that is here: a text frame is edited on the page (p. 139, section
      **J**) and on a web page it grows rather than overflowing, so there is
      nothing for an overflow area to hold and no AutoFlow for it to flow to.
      **The box is open rather than declined** because the editor itself is a real
      loss for a long page — writing 2,000 words into a box on a canvas is worse
      than writing them in a window — and 'open a bigger editor on the selected
      frame's text' is a day's work, not a server. What it must not become is X8's
      model: linked frames and a hidden overflow on a medium that has neither."*
      <br>**What shipped is the window and only the window.** Format ▸ **Writing
      Window…** (`Ctrl+Shift+E`, and on a text frame's right-click menu) opens the
      selected frame's text in a resizable top-level dialog with a word count;
      **Apply** writes it back to that same frame, **Cancel** leaves it untouched
      and costs no undo step. It is the long-form companion to section **J**'s
      on-page editing, not a replacement for it: the canvas editor is still what a
      headline gets typed in, and the window is what 2,000 words get typed in.
      <br>**No linked frames, no overflow area, no AutoFlow, and this is the line.**
      The window edits exactly one frame. Nothing it writes can fail to fit,
      because a web text frame grows to hold its text rather than hiding the
      remainder — so there is nothing for an overflow area to store and nowhere for
      an AutoFlow to flow to. **The next reader should not re-open this**: the three
      missing parts are missing on purpose and have nothing to hold on this medium.
      The forum's §4f (t1022) is declined on the same ground.
      <br>**The round trip is the risk, not the window.** It carries no format set
      of its own: it builds the frame's document with the same `make_doc` the canvas
      uses and writes it back through the same `_doc_body` → `o['html']` that the
      on-page editor's `finish_edit` does, so font, size, colour, bold, italic,
      underline, super/subscript, alignment, heading level, bulleted and numbered
      lists and hyperlinks all survive because they are what the text model carries
      — and nothing the publisher cannot emit was added. The drop cap is the one
      exception and it is a *look*, not text: `make_doc` swaps the first letter for
      a floated image, so the window asks for a document without that swap and
      Apply writes the letter back rather than an `<img>` where it used to be.
      <br>It also found a defect in section **J**'s ticked on-page editor, and fixed
      it for both: Qt copies a paragraph's format forward on Return, so a paragraph
      typed on the end of the text inherited the *no-gap* format of the one that used
      to be last, and the inline `margin-bottom:0` it stored beats `.obj-text p` on
      the published page — a blank line silently missing between the last two
      paragraphs. `restyle_blocks` (lifted out of `make_doc`) is re-run over the
      document before it is serialised.
      <br>Evidence: `LayoutItems.test_the_writing_window_opens_on_the_frame_and_apply_writes_back_to_it`,
      `…_cancel_leaves_the_frame_untouched`,
      `…_keeps_every_format_the_text_model_carries`,
      `…_writes_back_the_drop_capped_letter_not_its_picture`,
      `…_is_a_window_and_not_another_box_on_the_canvas`, and — for the half that was
      *not* built — `…_has_no_overflow_area_to_put_anything_in`, which puts 120
      paragraphs into an 80px frame through the window and reads every one of them
      off the published page.
- [x] `C-10` **Pictures linked rather than embedded, and the Resource Manager with them (p. 38)**
      <br>**Closed by JAN-652**, and the entry it replaces is kept here because
      the trade it recorded is the reason the fix has the shape it has. It read:
      *"X8 linked a placed photo to the file on disk by default, embedded it on
      request, and shipped a Resource Manager to relink the ones that moved.
      WEBcreator embeds everything, content-addressed (section **K**), so there
      is nothing to relink and the two commands that managed it have no job. **The
      shortfall is real and it is the one X8 users will notice**: a `.webc` with
      forty photos in it is forty photos big, and re-exporting a photo does not
      update the site."*
      <br>**Additive, as that entry asked.** Embedded is still the default and
      nothing converts an existing document: a linked asset is the same
      content-addressed entry in `site['assets']` with a `wcrlink:` path where
      the data URI would be, so every `key in assets` test in the renderer, the
      save-time prune, the Assets panel and delete-asset treat the two alike and
      only the places that read the *value* know the difference — they all go
      through `asset_data_uri()`. A `.webc` with no links in it loads, saves and
      publishes exactly as before.
      <br>**One place steps outside the content-addressed rule, and says so in
      the code.** Switching a picture between embedded and linked rewrites the
      entry *in place* rather than moving it to the key its new value hashes to.
      Moving it would be tidier and would need every reference to move with it —
      and the undo stack deliberately does not snapshot `site['assets']`, because
      a photo per undo step is not a trade worth making, so the store has to stay
      append-only for undo to be correct. Keeping the key means a relink or an
      embed cannot strand a reference; the cost is that two entries can hold the
      same bytes under different keys. The property the **K** line actually
      claims — the same photo dragged in twice is one entry — is `add_asset`'s
      and is untouched.
      <br>**The published file is the whole claim**, so the case publishes one
      photo twice — once embedded, once linked — and compares the bytes that land
      in `images/` and the `<img>` that points at them. Evidence:
      `LayoutItems.test_a_linked_picture_publishes_byte_for_byte_like_an_embedded_one`.
      <br>*"Re-exporting a photo does not update the site"* was the other half of
      the complaint, and it is now the half only linking can answer: the file is
      re-exported between two publishes of one untouched document. Evidence:
      `LayoutItems.test_a_linked_file_edited_on_disk_reaches_the_published_site`.
      <br>A link whose file has moved is **reported** — on open, on publish, and
      in the Site Checker — rather than drawing nothing, which is the failure the
      case exists for. Evidence:
      `LayoutItems.test_a_linked_picture_whose_file_moved_is_reported_and_not_left_blank`.
      <br>**File ▸ Resource Manager…** lists every resource with how it came in,
      how many places use it, and which are missing, and repairs them two ways:
      *Relink…* and *Embed* / *Embed All Linked*. Driven on the live dialog, not
      on the function behind it — a table that lists the right rows over a
      Relink button wired to nothing is exactly what section **M**'s census is
      for. Evidence:
      `LayoutItems.test_the_resource_manager_lists_every_resource_and_relinks_and_embeds`.
      <br>And the choice is **where the picture is**: an Embedded/Linked box on
      the picture's own context bar, at the end of the photo bar JAN-689 filled
      out, read and switched through the real bar. Evidence:
      `LayoutItems.test_the_choice_of_embedded_or_linked_is_on_the_picture_itself`.
      <br>**One defect fell out of building it.** The Resource Manager needs a
      *Used* column, and the rule it would count by turned out to be the
      renderer's rule, not the one `write()` pruned by — that one knew `src`,
      `images`, file links and `wcfile:`, and not rollover images, pop-ups, video
      posters, slider slides, timeline items or the watermark logo. So a picture
      with a rollover on it saved, reopened, and had lost its rollover. Both now
      count through one rule (`asset_refs`). Evidence:
      `Assets.test_saving_keeps_every_asset_the_site_still_references`.

## D. Navigation items  (guide ch. 4, p. 47)

- [x] `D-01` Navigation bars built from the site tree (p. 48)
      <br>Automatic is the point: nobody maintains the menu. Evidence:
      `NavigationItems.test_the_navigation_bar_builds_itself_from_the_site_tree`.
- [x] `D-02` Pop-up menus (p. 51): an indented page becomes a drop-down under its parent
      <br>X8 did this with a Java applet. Here it is a CSS submenu that opens on
      `:hover` **and** on `:focus-within`, so the drop-down is reachable from
      the keyboard — which the applet never was. Evidence:
      `NavigationItems.test_an_indented_page_becomes_a_drop_down_under_its_parent`.
- [x] `D-03` Buttons (p. 53) with a label and a link
      <br>`rel="noopener"` on every outbound one, which is not a 2008 concern
      and is why it is asserted. Evidence: `NavigationItems.test_a_button_publishes_with_its_label_and_its_link`.
- [x] `D-04` Hyperlinks and actions (p. 56): page, URL, email, same-page anchor, other-page anchor
      <br>Video `BeKEqa6roXA` (*X4: Hyperlinks & Anchors*). Five link types in
      one case because the bug it guards is one branch of five falling through
      to `#`, which no single-link case would show. Evidence:
      `NavigationItems.test_all_five_kinds_of_hyperlink_publish_the_href_they_promise`.
- [x] `D-05` Anchors (p. 61) as the element's own id
      <br>An anchor is not a separate object here: it renames the element, so
      `#contact` lands on the thing you named and the hoisted CSS rule follows
      it. That is the same `lift()` rewrite the Visitor Counter was falling out
      of (section **L**). Evidence: `NavigationItems.test_an_anchor_on_an_object_publishes_as_the_elements_own_id`.
- [x] `D-06` **A target window on every link** (p. 56, video `BeKEqa6roXA`): same window, a new one, or one you name
      <br>**JAN-693**, the first of the two details this line was open for. X8
      offered the choice on every link type and uses it twice in that video to
      put a terms page in its own window; here it was fixed *per type* — a page
      always in this tab, a URL or a document always in a new one — so *"open
      this PDF in the same tab"* had no answer. The defaults did not move, which
      is half of what the case asserts: two of its five links say nothing and
      must publish exactly as they always did. `rel="noopener"` rides with every
      `target="_blank"` and deliberately **not** with a named window, where the
      browser ignores a name the link also calls noopener and opens a fresh
      window instead — which would break the one thing naming a window is for.
      Evidence: `NavigationItems.test_a_link_opens_in_the_window_it_was_told_to`.
- [x] `D-07` **Anchors on the navigation bar** (video `BeKEqa6roXA`): *"include anchor in navigation"*, so one long page appears in the menu as its sections
      <br>**JAN-693**, the second. The drop-down was pages only; an anchor can
      now ask to be listed under its own page's nav button, with the title typed
      for it, and lands on `page.html#anchor` — the same address a link to that
      anchor would have used. It is the existing submenu and so it inherits what
      that submenu already had: it opens on `:hover` **and** `:focus-within`, so
      the sections are reachable from the keyboard, which X8's Java applet never
      was. Evidence: `NavigationItems.test_an_anchor_can_be_listed_in_the_navigation_bar`.
      (Until JAN-653 the line these two replace also said "nor a polygon editor".
      The polygon editor exists now — see the two boxes below.)
- [x] `D-08` Lightboxes (p. 62), with the overlay emitted once per page
      <br>Per page and not per image, which is what stops ten thumbnails
      shipping ten copies of the same dialog. Evidence:
      `NavigationItems.test_a_lightbox_image_publishes_the_overlay_and_its_script_once`.
- [x] `D-09` **Hotspots / image maps (p. 58)** — drawn over a picture, published as a real `<map>`/`<area>`
      <br>**JAN-653, and it closed three boxes with one editor.** The thing this
      was waiting on was never the markup — `<map><area>` is older than any of
      this — but the *editor*: a hotspot is a polygon drawn over a photo, which
      is the same interaction the Pen / Curve and Node Edit stubs wanted. One
      node-path editor, three live controls, and these were the last three on
      section **M**'s census — JAN-689 had already built the other two, so the
      census is now empty.
      <br>Two things in it are worth naming because they are where the obvious
      implementation is wrong. **First, the coordinates.** An `<area>`'s
      `coords` are *rendered* pixels and browsers do not rescale them when the
      image does — which is the whole reason image maps have a reputation for
      breaking on phones, and this app has had a responsive publish since
      JAN-684. So the nodes are stored normalised to the picture's frame, each
      area also publishes them as `data-coords`, and ten lines of self-contained
      script recompute `coords` from the image's actual box on load and on
      resize. A visitor with JS off still gets the desktop coordinates.
      **Second, a picture with a link of its own.** An `<area>` inside an `<a>`
      is nested interactive content and the outer link eats every click, so the
      wrapper goes back to a plain `div` and the picture's own link becomes the
      map's `shape="default"` region — the catch-all that has been in the spec
      since HTML 3.2. Nothing is dropped and nothing is nested.
      <br>A hotspot's link is also a link, so `Check Links` lists it like any
      other: an invisible region over a photo is the last broken link anybody
      would think to go and test by hand. Evidence:
      `NavigationItems.test_a_hotspot_drawn_over_a_picture_publishes_a_real_map_and_area`
      and `NavigationItems.test_a_picture_with_a_link_and_a_hotspot_publishes_both_and_nests_neither`.
      <br>X8 used hotspots for two things: several links on one picture, and an
      irregular clickable region. Both work now; the first still has a *better*
      answer in most cases — buttons on a panel over the picture — and that is
      advice, not a gap.
- [x] `D-10` **The Pen / Curve tool and Node Edit (p. 58)** — a path of nodes on the canvas
      <br>The other two of the three JAN-653 turned on, and the same editor:
      place nodes, drag one, double-click a side to add one, Delete to drop one,
      click the first node to close the path. A closed path takes a fill; the
      **Curve** button reads the same nodes as a Catmull-Rom spline so the curve
      passes *through* every node rather than near them, and canvas and
      publisher share one arithmetic for it (`poly_segments`) because a curve
      that bulges one way in the app and the other on the page is the sort of
      divergence nobody notices until a site is live. It publishes as one inline
      SVG `<path>` — no image, no script.
      <br>The nodes are normalised to the object's own box, which is what makes
      every other feature work on it for free: the eight resize handles scale
      the path, the responsive publish reflows it, and a hotspot keeps pointing
      at the same part of the photo at any size. The consequence worth writing
      down is that a node cannot describe a point *outside* its box, so dragging
      one past the edge grows the frame rather than clamping — a path that can
      only be reshaped inwards is not an editor. Evidence:
      `NavigationItems.test_the_pen_tool_draws_a_path_of_nodes_and_closes_it_on_the_first_one`
      and `NavigationItems.test_node_edit_moves_adds_and_deletes_a_node_on_a_drawn_path`,
      both of which click the real rail button and feed real presses to the real
      canvas handler — a case that called the finish method directly would pass
      against a rail button wired to nothing, which is the failure section **M**
      exists to catch.
- [ ] `D-11` **A WebPlus document's own hotspots still import as plain linked boxes** — the one piece of JAN-653 that is still open, and it is import and not authoring. `wpp_to_site` maps WebPlus's `link` object (its hotspot) to a visible, movable rectangle carrying the same link, which works and is honest, but it is a box over the photo rather than a region *on* it — so an irregular imported hotspot comes in as its bounding rectangle. Now that `hotspots` exist the importer could attach it to the picture it overlaps instead. **Open and small**; nothing published is wrong today, it is just squarer than the original.

## E. Interactive objects  (guide ch. 5, p. 65)

- [x] `E-01` Sliders (p. 66) with arrows and dots
      <br>X8's Slider Studio is a dialog; what this register ticks is what
      reaches the page. Evidence: `InteractiveObjects.test_a_slider_publishes_its_slides_with_arrows_and_dots`.
- [x] `E-02` Photo Gallery (p. 69): every photo it was given
      <br>Evidence: `InteractiveObjects.test_a_photo_gallery_publishes_every_photo_it_was_given`.
- [x] `E-03` Google Maps (p. 73) — with a pin label, and **no API key**
      <br>No key is the feature, not a shortfall. X8's map needed one, and a key
      is a thing that expires on somebody else's schedule and takes the map on
      the published site with it. The pin is here because videos `xW3Kro_gUqE`
      and `fq1Goq_AVqc` both spend a minute on *"add a marker… give your marker
      a name"*, which is the part of the map object people actually use.
      Evidence:
      `InteractiveObjects.test_a_google_map_publishes_an_embed_for_the_place_and_no_api_key`.
      <br>**This box was half-ticked until JAN-930** — see `E-09`. The label was
      one string and the videos describe a *section* of markers, so a site with
      two shops could not be drawn at all.
- [x] `E-04` **Street view on the map object** — videos `CdhBO4vrkAc`, `VNk5KHv1ziI` and `7IDqx3ra9VQ`, all three of which advertise *"an interactive Google map with street view if you want it"*, and `7IDqx3ra9VQ` shows the setting. A tick in the map's own dialog; `layer=c` is the keyless embed's own panorama mode, so **the one thing that made X8's map need an API key is still not needed here**. That pairing is the case, and it is asserted both ways round — off emits no `layer=c`, on emits it and still emits no `key=` — because a build that turned street view on unconditionally would pass either assertion alone. The editor placeholder says *"Street view · …"* instead of *"Map · …"* so the canvas does not claim to be showing the thing it is not. Evidence: `InteractiveObjects.test_the_map_can_open_in_street_view_and_still_needs_no_api_key`.
- [x] `E-05` Rollover graphics (p. 75): both images published, and the swap
      <br>The hover image has to be published as a file of its own or the swap
      points at nothing, so the case counts the `<img>` elements. Evidence:
      `InteractiveObjects.test_a_rollover_picture_publishes_both_images_and_the_swap`.
- [x] `E-06` Pop-up rollovers (p. 77): the panel the picture opens
      <br>Evidence: `InteractiveObjects.test_a_pop_up_rollover_publishes_the_panel_it_opens`.
- [x] `E-07` Interactive objects X8 never had — **fourteen, not nineteen**
      <br>JAN-619 wrote nineteen and listed image zoom among them. Watching
      X8's own new-features video `TW2IXucNY2M` corrects that: the *magnifier*
      — *"visitors can zoom and pan around to see your images at their highest
      resolution"* — is X8's, so `imgzoom` is parity and not an extra, as are
      the dedicated video player (`EQadNJNWNr8`) and the pre-made forms. The
      honest figure is **fourteen**, they are named and pinned in section
      **O**, and all 39 types are placed, published and looked for in the output
      by section **L**'s census. Evidence:
      `PreviewingAndPublishing.test_every_object_type_publishes_an_element_the_mobile_css_can_find`
      and `BeyondX8.test_the_fourteen_object_types_x8_never_had_are_exactly_these`.
- [x] `E-08` **Objects fade and animate into view, and the animation can be refused**
      <br>Another line `TW2IXucNY2M` named and this register did not: *"you'll
      enjoy having objects fade and animate in and out of view"*. Six effects,
      hung on one shared `IntersectionObserver` rather than a library. The half
      that must not be skipped is the escape — an animation a visitor has asked
      their system to suppress and that plays anyway is an accessibility defect,
      not a flourish — so the case asserts `prefers-reduced-motion` on every
      effect, and asserts an unanimated page carries no hook at all. Evidence:
      `InteractiveObjects.test_a_scroll_animation_publishes_its_hook_and_honours_reduced_motion`.
- [x] `E-09` **Several named map pins, each with a caption** — and still no API key
      <br>Three videos narrate the same sequence: *"use the map controls to add a
      marker — click in the **map markers** section, click on the map where you
      would like to add your marker… give your marker a name and caption"*. A
      repeatable section, not a field. `E-03` had one optional string, so a
      business with two locations, a walking route, or a venue plus its car park
      had nothing to put them in.
      <br>**The keyless promise and several pins are in genuine tension, and the
      measurement is the reason this is not a Google map.** Measured 2026-12-22:
      the Static Maps API answers two `markers=` with `403 You must use an API
      key`, and `/maps/d/embed` needs a `mid` that only exists for a map
      hand-built inside somebody's **My Maps** — a Google account plus a pin list
      maintained outside WEBcreator, which is worse than the key `E-03` exists to
      avoid. Google's free `q=` embed carries exactly one query and nothing adds a
      second pin to it. So two or more pins publish as a small slippy map over
      OpenStreetMap's raster tiles: no key, no account, no CDN and no library —
      this publisher has never emitted an external `<script src=>`. The markup is
      the pin list as a real `<ol>`, so the names and captions read without
      JavaScript and are in the page for a search engine; the script moves it
      off-screen (not `display:none`, so a screen reader keeps it) and draws the
      map from it. OpenStreetMap's attribution is in the markup and not left to
      the script, because it is a licence condition.
      <br>**Nought or one pin, and street view, are byte-for-byte unchanged** — a
      panorama stands in one spot, and a label both finds a place and names it
      where bare coordinates do not. A site saved before this still carries one
      `marker` string, which reads as a one-entry list and republishes identically.
      <br>Four cases, because four different things could each silently reduce this
      to one pin: the publisher
      (`test_a_map_with_two_shops_publishes_both_pins_and_survives_a_save`, which
      also round-trips the list through the real `write`/`load_path`), the dialog
      (`test_the_map_dialog_adds_a_second_pin_and_publishes_what_was_typed` — a
      `markers` list no dialog can fill is still a map that takes one pin),
      street view (`test_street_view_stays_a_google_panorama_even_with_several_pins`)
      and the reflow (`test_a_multi_pin_map_keeps_a_box_when_the_page_reflows` —
      every part of the drawn map is absolutely positioned, so with the `height:auto`
      a responsive publish gives it the box measured **0px** and the map was
      invisible on every site; found by rendering the published page, not by
      reading it).

## F. Smart objects  (guide ch. 6, p. 79)

X8's Smart Objects were Serif's servers wearing a WebPlus hat: the blog, the
forum, the login form, the member database and the mailing list all ran on
serif.com and stopped when the product did. This build has no server of ours,
so the chapter divides into the parts that can be done with none and the parts
that cannot.

**And the part that cannot is a choice, not a shortfall.** WEBcreator publishes
plain files — HTML, CSS, images, nothing else, which the case at the foot of
this section asserts file by file. That is the whole reason a site built here
costs nothing to host, anywhere, forever: there is no account with us to keep,
no server of ours to keep running, and nothing that stops working when this
repository does. A login form or a subscriber list that ran on our machine
would take all three of those away, and it would put every site built here back
in exactly the position WebPlus sites were in when serif.com went dark. So the
five things X8 hosted are answered here by **naming somebody else** — a real
provider, a real route through the app, a case that drives it and the honest
price — rather than by building the thing that would undo the trade.

- [x] `F-01` Protecting pages with passwords (p. 102) — and **the password is never in the file**
      <br>The gate deters, it does not secure; the HTML is downloadable and the
      line says so rather than implying otherwise. The one thing it must never
      do is ship the password itself, which the case is there to keep true.
      Evidence: `SmartObjects.test_a_page_password_ships_a_hash_and_never_the_password`.
- [x] `F-02` Site search (p. 88), without an index
      <br>A search engine query with a `site:` term, which is a different
      mechanism from X8's and the only one available with no server. Evidence:
      `SmartObjects.test_a_search_box_publishes_a_working_form_scoped_to_the_site`.
- [x] `F-03` Using Smart Objects (p. 92) as embeds, including the gadget route
      <br>The HTML object carries the hosted services people actually use now —
      a comment thread, a mailing-list signup, a booking widget, a poll — which
      is what a 2026 "gadget" is, and is also the standing answer to three of the
      forum's §4e asks (a blog t888, a comments thread t970, a poll).
      `Insert ▸ Embed…` names eight of them so nobody has to go and find the
      markup; the five that X8 ran itself are the subsection at the foot of this
      section.
      Evidence: `SmartObjects.test_the_embed_object_carries_the_third_party_smart_objects`.
      <br>**The video JAN-619 cited here is not about this.** `7IDqx3ra9VQ`
      (*Add Gadgets with WebPlus Starter Edition*) is 76 words of inserting
      objects *generally* — drag a photo gallery off the quick-build bar, pick a
      smart object for a blog, forum or poll, paste a YouTube address, drop a
      map and give it a marker and a street view. It belongs against **E** and
      **H** as much as here, which the section **N** row now says.
- [x] `F-04` E-commerce: PayPal Buy Now, Add to Cart and Donate, each posting PayPal's own form
      <br>Video `t-_lrAm6PKA` (*WebPlus X6 Makes E-commerce Easy*). Three modes,
      each the `cmd` value PayPal expects; a wrong one is a button that takes
      somebody's money to the wrong kind of checkout, which is the worst defect
      in this document's reach. All three are driven. Evidence:
      `SmartObjects.test_a_paypal_button_publishes_paypals_own_hosted_form`.
      <br>**And one of the three was wrong while this box was ticked.** JAN-692
      found `cmd=_cart` published on its own: PayPal's cart takes `add=1` to put
      the item in it and `display=1` to show it, and given neither it shows the
      cart. Add to Cart sent the customer to an empty one. The case drove the
      `cmd` value, which was the dangerous value this line names — it did not
      drive the parameter that value needs beside it. Fixed, and the case now
      reads `add=1` back out of the cart mode it was already driving.
- [x] `F-05` **A product rather than a button: options, shipping, and a second processor** — *was this section's open box; closed by JAN-692*
      <br>Video `t-_lrAm6PKA`, watched, is not the PayPal tour its title
      suggests: it is *stores* — *"you could go further by adding product
      options and shipping details, or even plug in other e-commerce solutions
      from other providers"* — and `CdhBO4vrkAc` names *"options like size,
      colour or model"*. The forum wanted the same thing from the other end
      (§4e, t1127: *PayPal / Stripe / Square, downloadable goods*; t473: a
      handling charge that *cannot be changed* — edited to £3, still charges £2).
      It was one box and not three on purpose, and it is built as one feature:
      the object is a **product**, carrying up to two option pairs (PayPal's
      `on0`/`os0` and `on1`/`os1`, published as real dropdowns the buyer picks
      from), postage on the first item and on each extra (`shipping`,
      `shipping2`), a handling charge, a quantity — fixed, or
      `undefined_quantity` so the buyer chooses — and a digital-goods flag that
      sends `no_shipping=1` and omits postage rather than charging zero for it.
      <br>**Stripe and Square are the second and third processors, and they are
      not symmetric with PayPal, deliberately.** A Payment Link and a Square
      checkout link are one URL per product whose price, postage and variants
      were set in that processor's own dashboard; neither documents a parameter
      for pushing ours in. So none is sent. Writing `amount=9.99` at a
      `buy.stripe.com` address would be a figure Stripe does not read — which is
      t473 itself, a charge the owner edited and nobody applied, rebuilt
      somewhere new — and the two cases below assert PayPal's parameter names are
      *absent* for exactly that reason. What Stripe does document as worth adding
      is `client_reference_id`, which it shows against the payment; it is sent,
      and anything already on the pasted link survives beside it. The dialog
      switches off the boxes a link processor owns instead of offering them.
      <br>t473 is answered twice over: the handling charge is read, and it is
      read under the name the mode needs (`handling` on a Buy Now button,
      `handling_cart` in a cart — the wrong one of those is dropped in silence).
      Evidence, eight cases:
      `SmartObjects.test_a_product_writes_every_field_under_the_name_paypal_reads_it_by`,
      `…test_an_option_name_and_its_chosen_value_arrive_as_a_pair`,
      `…test_digital_goods_ask_for_no_address_and_post_no_postage`,
      `…test_letting_the_buyer_choose_how_many_is_paypals_own_undefined_quantity`,
      `…test_a_hosted_button_id_still_supersedes_every_field_a_product_now_has`,
      `…test_a_stripe_payment_link_is_published_without_a_price_of_our_own`,
      `…test_a_square_checkout_link_is_published_with_no_invented_parameters`,
      and `…test_the_handling_charge_the_dialog_was_given_is_the_one_published`,
      which is the only one of the eight that types into the real dialog rather
      than handing the publisher a dict, because t473 is a report about a value
      that was *edited* and then ignored.
      <br>**What is still not here:** a price that differs per option. PayPal
      can do it (`option_index` with `option_select0_0`/`option_amount0_0`) and
      Stripe and Square want a link per variant; neither is built, so every
      choice of an option costs the same. Two option pairs is PayPal's own
      limit, not a shortcut. Neither is a store with a basket of its own — a
      cart here is PayPal's cart.

### The five things X8 hosted for you

Blog (p. 81), forum (p. 84), login forms (p. 80), Site Membership Manager
(p. 99) and mailing lists (p. 104). Each needs stored state and somebody's
identity — posts and comments, threads, accounts, a subscriber list — and X8
got all five by giving you an account on Serif's own service. **Jan's decision
of 2026-12-15 was to stay static and name a third-party answer for every one**
(JAN-700), so each line below names four things: the provider, the exact route
through this app, the case that drives that route, and what it costs. A line
with three of the four is not closed.

What is ticked is **the answer**, not a server: WEBcreator does not run any of
these and is not going to. Prices were read from each provider's own pricing
page on **2026-12-16** and are the kind of thing that changes without telling
anybody — check before you commit to one.

The menu entry the routes below shorten to `Insert ▸ Embed…` is
**Insert ▸ Code & Embeds ▸ Embed (blog, forum, members, forms…)…** — the group
is JAN-749's, which put Insert's 44 object types into flyouts instead of one
column — and its preset list is
`EMBED_PRESETS` in `webcreator.py`; the markup each preset writes is
`embed_snippet`, which is a module-level function precisely so the cases can
drive the real generator rather than a copy of it.

- [x] `F-06` **Blog (p. 81) → [Bear Blog](https://bearblog.dev)**
      <br>**Why this one**: free to start with no card, Markdown in a browser,
      an RSS feed out, and — the reason it is first for somebody with no account
      anywhere — *"no trackers, ads, or scripts"*, no JavaScript and no cookies,
      so adding it does not make section **L**'s cookie banner a lie.
      <br>**Route**: a blog is a *section of a site, not a widget*, and nothing
      embeds one — this register is not going to pretend otherwise. So
      `Insert ▸ Embed… ▸ Blog (Bear Blog)` takes the blog's address and writes
      an HTML fragment carrying the link and the feed address; put that object
      on a **master page** and it is on every page. The feed's
      `<link rel="alternate" type="application/rss+xml">` goes in
      **Publish ▸ Custom head code / Google Analytics ▸ Options…**, which
      `head_extra` writes into every page's `<head>`.
      <br>**And half of it never needed a provider at all**: the *reading* side
      of a blog is section **O**'s News Feed over dated child pages, which is in
      this app already. Bear is for *writing from a browser*, away from the
      desktop.
      <br>**Cost**: free on a `bearblog.dev` subdomain. A **custom domain**,
      media uploads and email subscriptions need the paid tier — $6/month,
      $49/year, or $189 once. Account required; no tracking, no ads.
      <br>Evidence: `SmartObjects.test_a_hosted_blog_publishes_its_link_and_its_feed_on_every_page`.
- [x] `F-07` **Forum (p. 84) → [Discourse](https://www.discourse.org/pricing)**
      <br>**Why this one**: it is the forum people actually run in 2026, it has
      a documented embed rather than a screen-scrape, and its hosted tier costs
      nothing to start.
      <br>**Route**: `Insert ▸ Embed… ▸ Forum (Discourse)` writes Discourse's own
      documented embed — `<div id='discourse-comments'></div>` plus the loader
      that pulls `javascripts/embed.js` off your forum's address — into an HTML
      fragment, which puts a topic's replies on a WEBcreator page. The forum
      itself lives at its own address and a **Navigation Bar** or a link reaches
      it. The address has to survive publish exactly, because `embed.js` is
      loaded *off it*; the case asserts the whole snippet byte for byte.
      <br>**Cost, and it is the worst of the five**: the free hosted tier is 2
      staff seats, 10 categories, 5 GB and 500k page views a month on a
      `*.discourse.group` subdomain — **no custom domain on free** — and the
      first paid plan is **$100/month**. That is real money and this line says
      so rather than sending you to it blind. Posters need an account on your
      forum; Discourse sets its own cookies.
      <br>Evidence: `SmartObjects.test_a_hosted_forum_publishes_discourses_own_embed_pointing_at_the_forum`.
- [x] `F-08` **Login / password-protected pages (p. 80) → [Cloudflare Access](https://www.cloudflare.com/plans/zero-trust-services/)**
      <br>**Why this one**: it is free for up to 50 users, and its one-time-PIN
      method emails the visitor a code, so **your members need an account
      nowhere** — not with Cloudflare, not with us, not with anybody.
      <br>**Route, and this is the one that is not a snippet.** The gate is at
      the *host*, in front of the folder this app publishes: serve the published
      site from Cloudflare Pages, or from any origin proxied through Cloudflare,
      and write the policy in the Zero Trust dashboard. Nothing goes in the page.
      Saying otherwise would be the exact dishonesty this document exists to
      avoid — a gate written into a file is a gate the visitor has already
      downloaded.
      <br>**Which is the difference that matters.** Access never serves the HTML
      to somebody who has not passed. The first line of this section —
      **Format ▸ Page Properties… ▸ Access ▸ Protect this page…** — cannot do
      that, and its own dialog says so in orange: *"it is NOT real security,
      because the page content is still downloadable"*. Use ours to keep a page
      out of the way; use Access when it genuinely must not be read.
      <br>**Cost**: free to 50 users, **$7/user/month** above that. Needs a
      Cloudflare account and the domain's DNS at Cloudflare. Access sets its own
      session cookie on the gated host and keeps up to 24 hours of logs on the
      free plan.
      <br>Evidence: `SmartObjects.test_a_published_site_is_plain_files_an_edge_gate_can_sit_in_front_of`
      — which drives the *precondition* rather than Cloudflare: that publishing
      writes only files a static host can serve, so there is a folder for an
      edge gate to sit in front of at all.
- [x] `F-09` **Site Membership Manager (p. 99) → Cloudflare Access, or [Memberstack](https://www.memberstack.com/pricing)**
      <br>**Two answers, because X8's one feature was two things.**
      <br>**(a) A list of people who may read these pages, which you curate** —
      Cloudflare Access again, the same route and the same free 50 users. Your
      member list *is* the Access policy's list of addresses, and "apply to
      join" is section **I**'s ordinary contact form landing in your inbox. For
      a club, a committee or a family site this is the whole feature, free.
      <br>**(b) Members who sign themselves up, with free and paid tiers** —
      **Memberstack**, which is the closest thing to X8's member database that
      works on a hand-built static site. **Route**, three places and all three
      driven: the loader
      (`<script data-memberstack-app="app_…" src="https://static.memberstack.com/scripts/v2/memberstack.js">`)
      goes in **Publish ▸ Custom head code / Google Analytics ▸ Options…**; the
      signup/login form comes from `Insert ▸ Embed… ▸ Members only`; and **any
      object on any page** becomes members-only by typing
      `data-ms-content=members` into **Advanced HTML ▸ Attributes** — the `{ }`
      button on the selected object's properties bar — which publishes it onto
      that object's own tag.
      <br>**Cost, and read this one before you start**: Memberstack is free to
      build and test with no card, but **it is a paywall at launch** — $29/month
      plus **4% of what your members pay** on the first plan (1,000 members),
      $49/month and 2% above it, and Stripe's own fees on top of either. It also
      runs third-party JavaScript on every page it gates, which is a cookie
      banner question. Account required. If (a) covers what you need, do (a).
      <br>Evidence: `SmartObjects.test_a_members_only_gate_publishes_its_loader_in_the_head_and_its_attribute_on_the_object`.
- [x] `F-10` **Mailing lists (p. 104) → [Buttondown](https://buttondown.com/pricing)**
      <br>**Why this one**: free for the first 100 subscribers, and the signup is
      a plain `<form action>` with **no JavaScript at all** — the cheapest and
      most durable thing a static page can carry, and the only one of the five
      that needs nothing in the `<head>`. Open- and click-tracking is a paid
      add-on rather than a default, which keeps section **L**'s banner honest.
      <br>**Route**: `Insert ▸ Embed… ▸ Mailing list (Buttondown)` takes your
      username and writes the form at
      `https://buttondown.com/api/emails/embed-subscribe/<username>`; put the
      object on a **master page** and the signup is in every page's footer. The
      two things that must stay true are that the `action` survives publish byte
      for byte and that the page does not wrap it in a `<form>` of its own — a
      nested form posts somebody's address to the wrong place — and the case
      asserts both.
      <br>**Cost**: free to 100 subscribers, paid above, account required. The
      older **Mailchimp** preset is still in the list for anyone already on it.
      <br>Evidence: `SmartObjects.test_a_mailing_list_signup_publishes_the_providers_own_form_intact`.

A sixth case, `SmartObjects.test_the_five_hosted_features_each_name_a_provider_in_the_embed_dialog`,
reads `EMBED_PRESETS` and asserts the four provider-backed presets are still
offered *and* still generate markup, so a provider renamed in the app without
its snippet following fails the suite rather than quietly becoming a label.

**What is still refused** is the shape X8 had: an account on a service *we* run.
Every provider above is one you hold directly, can leave, and can replace with
another by editing one fragment — which is the difference between a dependency
and the thing that happened to WebPlus.

## G. Social media  (guide ch. 7, p. 105)

- [x] `G-01` Social bookmarking strip (p. 111) with a real share address per network
      <br>The networks that exist in 2026 rather than the four X8 shipped, and
      the case checks each one's host appears in the output, so a network added
      to `SHARE_NETS` without a URL cannot pass. Evidence:
      `SocialMedia.test_the_share_strip_publishes_a_real_share_address_per_network`.
- [x] `G-02` Open Graph and Twitter Card head block
      <br>This is what a Facebook or Twitter *widget* was for in X8 — the site
      appearing properly when somebody shares it — and it is the half of
      chapter 7 that still has a job. Evidence:
      `SocialMedia.test_open_graph_and_twitter_cards_are_written_into_the_head`.
- [ ] `G-03` **Facebook widget (p. 106), Twitter widget (p. 108), Google +1 button (p. 110)** — *declined.* Google+ was shut down in 2019 and the +1 button with it, so that third cannot be built at all. The other two can, and are refused on the same ground the YouTube embed is a `youtube-nocookie` one (section **H**): a Facebook Page plugin or a Twitter timeline is a third-party script that profiles every visitor to the page it is on, before they interact with it, which makes the cookie banner in section **L** a lie. The *purpose* of all three — this site, on social media, looking right — is the ticked line above, and the HTML object (section **F**) will embed any of them for somebody who wants one anyway.

## H. Media  (guide ch. 8, p. 113)

- [x] `H-01` Videos (p. 114) as `<video>`, with no plugin and no Flash fallback
      <br>X8 wrote a Flash fallback. This writes `<video>` and nothing else, and
      the case asserts the *absence* of `.swf` and `<embed>` — the same refusal
      GRAPHICartist makes about SWF export, asserted the same way. Evidence:
      `Media.test_the_html5_video_player_publishes_a_video_element_not_a_plugin`.
- [x] `H-02` YouTube (p. 118) — and the embed is `youtube-nocookie`
      <br>Not `youtube`: a page that drops a tracking cookie before the visitor
      has pressed play is a page whose own cookie banner is a lie. Evidence:
      `Media.test_a_youtube_object_publishes_a_no_cookie_embed_of_the_right_video`.
- [x] `H-03` Vimeo (p. 119)
      <br>Evidence: `Media.test_a_vimeo_object_publishes_a_player_embed`.
- [x] `H-04` Audio (p. 120): a single track **and** a playlist
      <br>X8's new Audio Player (p. 5), which the guide says does "single tracks
      or entire playlists". Both shapes are driven, because the playlist is a
      different branch and shipped later. Evidence:
      `Media.test_the_audio_player_publishes_a_single_track_and_a_playlist`.

## I. Forms  (guide ch. 9, p. 123)

- [x] `I-01` Forms (p. 124): every field published
      <br>Evidence: `Forms.test_a_form_publishes_every_field_it_was_given`.
- [x] `I-02` Submission (p. 131): Netlify, Formspree, and `mailto:`
      <br>X8 submitted to Serif's own form handler, which is gone. These are the
      three routes that work with no server of ours. **A form that looks right
      and posts nowhere is the single worst defect this object can have**, so
      all three branches are driven rather than one. Evidence:
      `Forms.test_each_of_the_three_submission_routes_publishes_its_own_markup`.
- [x] `I-03` The pop-up form carries the same three routes in a dialog
      <br>Evidence: `Forms.test_the_popup_form_carries_the_same_three_routes_in_a_dialog`.
      X8's new-features video `TW2IXucNY2M` names *"pre-made forms including
      feedback, contact us and signup"*, so the pop-up form is parity here and
      not an extra — which is why it is **not** in section **O**'s fourteen.
- [x] `I-04` **A form field has a type** — eleven of them, plus **Required**, plus the file upload §4e/t724 asked for
      <br>A field used to be a string and nothing else, and the publisher guessed
      its control from the words in it. It still does, for a field left on
      **Automatic** — which is every field in every site built before this, so
      no existing site changes shape and an untyped field is still stored as the
      plain string it always was. On top of that each field now carries a type
      (single line, paragraph, email, telephone, number, date, time, web
      address, drop-down with its choices, tick box, file upload) and a
      `required` tick. **The work was the field editor and not the output**, so
      the case that matters drives the real editor widget rather than reading
      markup: it takes a type and a tick and hands back a typed field, and
      leaves the field nobody touched a string. Evidence:
      `Forms.test_one_of_every_field_type_publishes_its_own_control`,
      `Forms.test_the_field_editor_sets_a_type_and_leaves_an_untyped_field_a_string`.
- [x] `I-05` **A file field says what each of the three submission routes does with it**
      <br>t724 asked for a styled upload button, which is CSS over
      `input[type=file]` and was the last ten minutes of the work. The half that
      could go wrong is that **only two of the three routes can carry a file**:
      Netlify stores it, Formspree takes it on its paid plans, and `mailto:`
      cannot carry an attachment at all. So a file field gets
      `enctype="multipart/form-data"` on the two that can honour it — without
      which the browser posts the file's *name* and none of its bytes — and on
      `mailto:` it is published **switched off with a line saying why**, in the
      shape section **M**'s SFTP case established: a route that cannot do the
      thing says so at the point of use rather than accepting the field and
      dropping it. Said twice, in fact: in the published page where the visitor
      is standing, and in the editor's note where the type was chosen, which the
      case reads back off all three routes. Evidence:
      `Forms.test_a_file_field_says_what_each_of_the_three_routes_does_with_it`.

## J. Text  (guide ch. 10, p. 135)

- [x] `J-01` Importing text from a file (p. 136): plain text, Markdown and HTML
      <br>Three input shapes, because the converter is the feature. Evidence:
      `Text.test_text_is_imported_from_a_file_and_lands_as_a_text_object`.
- [x] `J-02` Artistic text (p. 137) — published as **text**, not as a picture
      <br>X8 rasterised fancy text on publish. This does not, so the words stay
      selectable, searchable and readable by a screen reader; the case asserts
      no `<img>` appears. Evidence:
      `Text.test_artistic_text_publishes_as_text_and_not_as_a_picture`.
- [x] `J-03` Editing text on the page (p. 139), and all eight list styles survive publishing
      <br>Evidence: `Text.test_all_eight_list_styles_publish_their_css_list_style_type`.
      <br>**The long-form companion to this line is section **C**'s writing window**
      (p. 35, closed by JAN-679), which is the same text and the same round trip in
      a resizable window rather than in a box on the canvas. Neither replaces the
      other: a headline is typed on the page, 2,000 words are not. JAN-679 also
      fixed a defect in *this* editor — a paragraph typed on the end of a frame
      inherited the no-gap format of the one that used to be last, and published a
      missing blank line. Evidence:
      `Text.test_a_paragraph_typed_on_the_end_on_the_page_keeps_the_frames_gap`.
- [x] `J-04` Superscript and subscript, applied to the selection and surviving the trip out
      <br>The forum's §4f (t1091, 21 posts) is a superscript in WebPlus that
      *adds leading above the line* and a symbol table missing half its digits.
      Here it is a character format, so the case drives the real Character-panel
      command on a real editor and then publishes — a case that only checked the
      markup survives the publisher would pass against a button that formatted
      nothing. Evidence: `Text.test_superscript_and_subscript_reach_the_published_page`.
- [x] `J-05` **A heading is a level, not a look: Format ▸ Heading publishes a real `<h1>`–`<h6>`** — *was JAN-677's largest new open box; closed by JAN-688*
      <br>The forum's §4f (t1172): *H1–H6 heading styles cannot be found or
      configured; users resize body text instead.* That was true here too. The
      Styles panel's **Heading** entry set a size, a weight, a font and a colour,
      and the frame it was applied to still published
      `<p style="font-size:34px;font-weight:700">` — a paragraph that looks like
      a heading, which a screen reader reads as a paragraph and a search engine
      finds no outline in. §4f, t822 reports the uglier version of the same
      complaint — *tables publish as images, so their text is not readable by
      accessibility software* — and that half **is** fixed here (chapter **C**'s
      table line publishes a real `<table>`, cell by cell). This was the half
      still true in this build.
      <br>**Two things JAN-677 got wrong, both measured on JAN-688 before the
      work started, and both worth keeping written down.** (1) The publisher has
      *always* passed an `<h1>` through — `clean_html` strips Qt's editor-only
      properties and nothing else — and `news_from_link` has always built text
      frames holding one. The gap was never the publisher; it was that **no
      control in the app could put a level on a paragraph**, and that the
      importers threw away the levels they read. (2) The `<h1>` lookup this
      register called dead is in `parse_article`, which reads *other people's*
      pages for the news importer. `seo_head` never had one. JAN-688 added it,
      which is a different claim from reviving it.
      <br>**What is built.** `Format ▸ Heading` sets a level on the selected
      paragraphs (Normal, 1–6, `Ctrl+Alt+0`–`6`), carried as the Qt block's
      heading level and published as the tag. The look that comes with a level is
      the frame's own size times `HEADING_SCALE`, not a fixed pixel count, so the
      same Heading 1 is 32px on a 16px frame and 48px on a 24px one, and
      `PUBLISH_CSS` carries the same ratios as `em` so a heading still looks like
      one after the inline size is cleared. The **Heading** style sets level 1 as
      well as the look. Both importers keep the level they read, and `seo_head`
      now prefers the page's own `<h1>` to its name in the Site tree for the
      search title.
      <br>**One Qt fact the design turns on**, measured over three round-trips:
      `setHtml` overwrites any pixel size stored inside an `<h1>` with its own
      keyword (`xx-large`), every load. A heading's look therefore *cannot* be
      baked into the markup and survive; it has to be re-derived from the level,
      which is what `heading_look` does.
      <br>Evidence: `Text.test_a_heading_level_set_in_the_editor_publishes_as_a_real_h1`
      (the real command on a real editor, then the real publisher, then
      `seo_head`'s title), and beside it
      `Text.test_format_holds_a_heading_control_for_every_level_and_for_normal`,
      `Text.test_every_heading_level_one_to_six_publishes_its_own_tag`,
      `Text.test_a_heading_is_sized_from_the_frames_own_type_and_survives_reopening`,
      `Text.test_the_styles_panels_heading_entry_sets_a_level_and_not_just_a_look`
      and `Text.test_an_imported_heading_keeps_the_level_it_came_in_with`. All six
      fail on `main` at `d9c20c4`; the last of them fails there with
      `'<p>Type your text here…</p>'`, which is the defect in one line.
- [x] `J-06` Spell check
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

- [x] `K-01` Using assets (p. 142): one file in the output however many objects use it
      <br>The thing that makes an asset an asset rather than a copy, and it is
      checked in the published folder rather than in the model. Evidence:
      `Assets.test_an_asset_is_stored_once_and_published_once_however_often_used`.
- [x] `K-02` The same picture added twice is the same key
      <br>Content-addressed, so dragging the same photo in twice does not double
      the size of the site. Evidence: `Assets.test_the_same_asset_added_twice_is_the_same_key`.
- [x] `K-03` Asset browsing (p. 144) and custom assets (p. 149) — the Assets panel, drag onto the page
      <br>Videos `xW3Kro_gUqE` and `fq1Goq_AVqc`, both of which open the asset
      browser and drag a graphic onto the page. (JAN-619 cited `EQadNJNWNr8`
      here on its title; watched, that one is an advert and never opens the
      panel — see section **N**.) **The two panels are not the same object and
      the difference is on purpose**: X8's browser is a searchable catalogue of
      Serif's own shipped artwork, which cannot be redistributed here, so this
      panel is the site's own assets plus the twenty generated QuickShapes
      below — a grid of things you already have rather than a shop you search.
      That is why there is no search box and why that is not an open box. The
      panel is one of section **A**'s fourteen, which says nothing about whether
      a thumbnail dropped on the page becomes anything —
      so the drop itself is driven, down the one path `place_asset_at` that the
      drop and the double-click share, including its refusal of a key the site
      has not got. Evidence: `Assets.test_an_asset_dragged_onto_the_page_lands_as_a_picture_there`.
- [x] `K-04` The QuickShape gallery: 20 presets, each published as SVG
      <br>X8's own asset range is Serif artwork and is not shippable here. These
      twenty are ours and are **drawn from code**, which is what makes them
      shippable at all — the same rule GRAPHICartist's textures and brushes are
      generated under. Evidence: `Assets.test_the_quickshape_gallery_publishes_every_preset_as_svg`.
- [x] `K-05` Type as an asset: a Google font used on a page is linked from **that page's** head
      <br>Per page and not site-wide, so a page that uses none fetches none —
      and the case drives the negative too, which is the half that silently
      regresses. Evidence: `Assets.test_a_google_font_used_on_a_page_is_linked_from_that_pages_head`.

## L. Previewing and publishing  (guide ch. 12, p. 153)

- [x] `L-01` Tasks (p. 154) — the Task Monitor, as a Studio panel
      <br>Counted in section **A**'s fourteen.
- [x] `L-02` Previewing (p. 155): website, tablet and phone
      <br>The half of X8's mobile story that survives: not a second site, a
      second width. Evidence: `PreviewingAndPublishing.test_the_device_preview_offers_website_phone_and_tablet`.
- [x] `L-03` Publishing to a folder (p. 157): one file per page plus one stylesheet
      <br>Asserted as the exact set of files written, so a stray artefact in the
      output folder fails. Evidence:
      `PreviewingAndPublishing.test_publishing_writes_a_file_per_page_plus_one_stylesheet`.
- [x] `L-04` Publishing to a third-party host (p. 157) over FTP **and FTPS**
      <br>Video `hhrhh9802Tk` (*Setting up third party hosting*). Driven against
      a recording stand-in rather than a server: the walk and the `mkd` order
      are the part that breaks, and they need no network to check. Evidence:
      `PreviewingAndPublishing.test_the_ftp_walker_sends_every_file_and_makes_every_folder`.
      <br>**FTPS is one half of the forum's largest cluster** (§4b, ~12
      topics: `550 SSL/TLS required on the control channel`, *"the remote folder
      public_html does not exist"*, a ten-minute hang at the manifest stage, and
      a user installing Bitvise as an FTP-to-SFTP bridge). `ftplib.FTP_TLS` is
      here, the remote folder is created rather than assumed, the saved password
      sticks when asked to, and Quick Publish is the fast manifest. **SFTP/SSH
      is the other half and is the box below.**
      <br>**The two details of X8's dialog that were missing are here** (JAN-694).
      *One:* a **list of named accounts**, so a staging host and a live host are
      a drop-down apart instead of a retype — Save as… / Forget, and the one
      remembered set stays beside them as "whatever was typed last", so an
      install that never names an account behaves exactly as it did.
      *Two:* a **Test** button that signs in, checks the remote folder and
      leaves, for all three protocols. The thing it buys is learning the
      password is wrong, or `public_html` is spelt differently here, *before* an
      upload starts writing half a site. The case asserts the whole transcript —
      `connect, login, pasv, cwd, quit` — because a test that writes is not a
      test, and asserts that a refused login comes back carrying the server's own
      words rather than as a silent success. Evidence:
      `PreviewingAndPublishing.test_a_named_publish_account_round_trips_and_carries_no_password`,
      `…test_the_test_button_signs_in_and_checks_the_folder_without_uploading`.
      <br>**Three:** the saved password no longer goes into `QSettings` as plain
      text wherever a keyring exists — see the §4b row in the triage table.
- [x] `L-05` **Publishing over SFTP (SSH) — the other half of §4b, and the thread that closes it**
      <br>Not an X8 box: X8 could not do this, which is the whole point. The
      opening quote of the forum's largest cluster is the error itself —
      `FTP has been disabled, use SFTP instead` — and the community's answer
      (t727) was to install **Bitvise as an FTP-to-SFTP bridge**, a third-party
      SSH daemon, to upload a web page. Choosing **SFTP (SSH)** in the publish
      dialog now uploads the site, so there is nothing to bridge.
      <br>**It drives OpenSSH's own `sftp -b -`, not paramiko** (JAN-678 chose
      between the two). The deciding fact is `install.sh`: the app installs
      either into the system interpreter — where it cannot add a Python
      package — or into a private venv, so a hard paramiko dependency works on
      one of the two paths and turns into *"run `sudo pacman -S
      python-paramiko` first"* on the other. That would have moved the refusal
      box from the dialog to the terminal. Driving `sftp` also honours the
      person's `~/.ssh/config`, keys and agent, which is what anybody already
      publishing over SSH has set up.
      <br>**The walker is shared, not mirrored.** `ftp_upload_tree` and
      `sftp_batch_script` both go through one `upload_tree`, so the file set,
      the parents-first directory order and the relative remote paths are one
      implementation — and the case *proves* that by running both transports
      over the same published tree and comparing the transcripts, rather than by
      saying so. Evidence:
      `PreviewingAndPublishing.test_the_sftp_script_walks_the_tree_with_the_same_code_as_the_ftp_walker`.
      <br>**Three things about this route can be got wrong silently, so all
      three are pinned.** *One:* `sftp -b` appends its own `-obatchmode yes` as
      it parses `-b`, and the first ssh option on a command line wins — so
      `-o BatchMode=no`, which is what lets `SSH_ASKPASS` hand over a password
      at all, only works if it comes **before** `-b`. Put it after and the
      askpass helper is never called, auth dies as `Permission denied`, and
      nothing says why. *Two:* `sftp` splits its batch lines on whitespace and
      glob-expands `put`'s local argument, so `my pics/shot[1].png` is two
      broken arguments and a file that never arrives while sftp reports
      success. *Three:* host keys. `StrictHostKeyChecking` is `yes` and never
      `accept-new`, because an unknown host is scanned and its **fingerprint
      shown to the person to accept** first, and a key that later changes under
      a known host must stay a hard stop — no `AutoAddPolicy` and no trust
      without a line in `known_hosts` afterwards. Evidence:
      `PreviewingAndPublishing.test_the_sftp_arguments_let_a_password_through_and_never_auto_trust`,
      `…test_a_path_with_a_space_or_a_glob_in_it_survives_the_sftp_script`,
      `…test_an_unknown_host_key_is_shown_and_written_down_rather_than_auto_added`.
      <br>**Key auth, password auth and a non-default port all work**, and the
      password never lands in a file: `SSH_ASKPASS` points at a throwaway
      three-line helper that echoes an environment variable, which is no more
      exposed than the copy QSettings already keeps for FTP. Credentials persist
      in the same `ftp/*` QSettings keys as the FTP ones — §4b asks twice for
      *"saved credentials that stick"*. Driven end to end against a stand-in
      `sftp` binary that keeps OpenSSH's side of the contract (asks
      `$SSH_ASKPASS`, parses the quoted batch script off stdin, echoes each
      command back) and then compared tree-to-tree, byte for byte — the same
      bargain the FTP recorder makes, for the same reason. Evidence:
      `PreviewingAndPublishing.test_choosing_sftp_in_the_dialog_uploads_instead_of_apologising`,
      `…test_the_sftp_upload_puts_the_whole_published_tree_on_the_far_side`.
      <br>**What this box does not claim.** Progress is per file and comes from
      sftp's own `sftp> put` echo, which is coarser than `ftplib`'s — that is
      the price of route 2 and it is written down rather than hidden. The rest
      of §4b — `550 SSL/TLS required` diagnostics and retry/resume on a dropped
      upload — is not this box and is JAN-677's to triage.
- [x] `L-06` Quick Publish (p. 159): a second publish rewrites only the page that changed
      <br>Measured off `publish_site.last_stats` rather than mtimes, because a
      filesystem with second granularity cannot tell. Evidence:
      `PreviewingAndPublishing.test_a_second_publish_rewrites_only_the_page_that_changed`.
- [x] `L-07` One responsive page instead of X8's separate mobile site
      <br>Video `afk-vV-4NIw` (*Mobile Sites are Easy with WebPlus X6*), watched
      and confirmed: X8 built *separate mobile pages* and *"smart browser
      detection so mobile devices are automatically redirected"*. This reflows
      the one page, and the ordering is the part that can silently be wrong —
      the phone column must follow the design's top-to-bottom reading order and
      not the DOM.
      Evidence: `PreviewingAndPublishing.test_the_responsive_publish_reflows_every_object_by_its_design_order`.
- [x] `L-08` **Two breakpoints, and the hamburger is a real sidebar**
      <br>The measured answer to the loudest thing in the WebPlus forum (§4a,
      7 topics: *"there is no responsive layout"*, people hand-building a second
      site at 375px and uploading `m.index.html`). There are two layout
      breakpoints and this box says exactly where: `@media (max-width:760px)`
      makes every object full-width in one column, and
      `@media (min-width:761px) and (max-width:<design width − 1>px)` is the
      tablet band below. The burger is a real `:checked`-driven slide-in sidebar
      rather than three decorative lines. Both sides are asserted, because a
      static publish growing a media query is the same bug backwards.
      Evidence: `PreviewingAndPublishing.test_the_responsive_publish_has_both_breakpoints_and_a_real_burger`.
- [x] `L-09` **The tablet band is fluid, not scaled** — *was this register's largest open box; closed by JAN-684*
      <br>§4a asks for *breakpoints* plural and *fluid frames*, and this is the
      half that was missing. Between the phone column and the design width the
      page used to be **scaled**, which is why a 960px design in an 800px window
      put 16px body text on screen at **13.08px** — measured in Chromium, before
      the change. It is fluid instead now: `.pf-page` becomes a flow column at
      100%, every object's `width` and `margin-left` become percentages of the
      design width, heights go to `auto`, and the design's own vertical gaps are
      carried over as margins. Remeasured across 761–959px: the text stays at
      **16px** at every width, the frames narrow with the window, and nothing
      scrolls sideways. Scaling now owns one band, the design width and up.
      Evidence: `PreviewingAndPublishing.test_the_tablet_band_goes_fluid_rather_than_shrinking_the_text`.
- [x] `L-10` **The phone breakpoint is the author's**
      <br>The other half of *breakpoints* plural is being able to say where one
      is. Publish ▸ Responsive carries **One column below**, stored as
      `site['breakpoint']`, and moving it moves the tablet band's floor with it
      so the two can neither overlap nor leave a gap. 760px by default, which is
      what every responsive site published before it was settable used.
      Evidence: `PreviewingAndPublishing.test_the_phone_breakpoint_is_the_users_and_moves_both_bands`.
- [x] `L-11` **Responsive is the default, and an existing site is left alone**
      <br>§4a is in a register of *our* app partly because the machinery was here
      and nobody found it: the New Site checkbox started clear and the Publish
      dialog pre-selected Static. Both start on Responsive now, and `base_site`
      writes the flag. A document saved before that carries no flag and publishes
      exactly as it always did — upgrading the app does not change what an
      existing site puts on a server.
      Evidence: `PreviewingAndPublishing.test_a_new_site_is_responsive_and_one_saved_without_the_flag_is_not`.
- [x] `L-12` **A reflowed headline wraps instead of being cut off**
      <br>§4a's *"text overflows and gets clipped on phones"* was true of our own
      output, and only measuring found it: artistic text is one unwrappable line
      under `overflow:hidden`, so a headline whose `scrollWidth` was **739px**
      lost half of itself in a 360px phone column. Both reflow bands let it wrap
      and let the frame grow. A button was the same bug inverted — `height:auto`
      collapsed a 44px button onto its own 18px line box — so a button and a nav
      keep their drawn height as a floor.
      Evidence: `PreviewingAndPublishing.test_a_reflowed_headline_wraps_instead_of_being_cut_off`.
- [x] `L-13` **A meta description on every page, configured or not**
      <br>The forum's §4c (t1017, t823, t837, t878, t1173, t713, t239) reports
      that WebPlus's Page Properties *Description* box **emits no
      `<meta name="description">` at all** — confirmed there by inspecting
      WebPlus's own output, and the reason Google showed one site's description
      on every page. It was a real X8 defect and it is not one here. Both
      branches are driven, because the one that silently regresses is the
      *unconfigured* page: `seo_head` has an early return for it, and a site with
      nothing filled in is the common case. Evidence:
      `SocialMedia.test_a_meta_description_is_emitted_whether_or_not_seo_is_configured`.
- [x] `L-14` **Smooth page scroll, opt-in**
      <br>`TW2IXucNY2M` again: *"a smooth page scroll when moving up and down
      your pages"*. Opt-in, and both sides are asserted — a page that scrolls
      smoothly without being asked is the same defect in the other direction.
      Evidence: `PreviewingAndPublishing.test_smooth_page_scroll_is_opt_in_and_reaches_the_published_css`.
- [x] `L-15` **Check Links — X8's Site Checker, and it reports something**
      <br>Video `0BqakbNPvzI` is where Serif demonstrates *"web Plus's automated
      site checker"*; the forum's §4g (t403) says it takes *"an eternity"* on
      5,000 pages *and reports nothing*. Here it walks every object link and
      every `<a href>` inside every text frame, on pages and masters alike, and
      names what is wrong with each: a page that no longer exists, a document
      that is missing, an anchor with no name. Driven down the pair the dialog
      itself uses — `all_links` to find and `describe_link` to judge — so the
      case covers the verdict and not just the table. **Website links are a
      third state and say so** ("Not tested yet") rather than being guessed at,
      which the case asserts too. Evidence:
      `PreviewingAndPublishing.test_the_link_checker_finds_every_link_and_calls_the_dead_one_broken`.
- [x] `L-16` **Every one of the 38 object types publishes an element the mobile CSS can find**
      <br>This is the census that found the Visitor Counter. `lift()` rewrites
      `class="obj …" style="…"` into an `id="oN"` plus a hoisted rule, and the
      phone media query emits its `order` and `max-width` against that id. An
      object whose markup put `id=` *in between* was skipped by the rewrite,
      kept a long inline style, and had its mobile override written against an
      id that was on no element — so the counter never reflowed, on any site,
      and nothing on screen said so. Thirty-nine types, each one placed,
      published and looked for. Fixed in this change. Evidence:
      `PreviewingAndPublishing.test_every_object_type_publishes_an_element_the_mobile_css_can_find`.
- [x] `L-17` Cookie consent banner on every page, with no outside script
      <br>Video `9x4WTj519Mc` (*X7/X8: Cookie Control Scripts*). Serif's answer
      was a third-party script you pasted in; ours is emitted, so there is
      nothing to paste and nothing that can be withdrawn. The case asserts the
      banner is on **both** published pages and that `cookieconsent.min.js` is
      on neither. Evidence:
      `PreviewingAndPublishing.test_the_cookie_banner_publishes_on_every_page_with_no_outside_script`.
- [x] `L-18` Analytics id and custom head code, in the head
      <br>Evidence: `PreviewingAndPublishing.test_analytics_and_custom_head_code_land_in_the_head`.
- [x] `L-19` `sitemap.xml` and `robots.txt`, on a base URL
      <br>Ours, not X8's — and conditional on an absolute base URL for a reason:
      a sitemap of relative URLs is worse than no sitemap. The case drives both
      sides of that condition. Evidence:
      `PreviewingAndPublishing.test_a_base_url_turns_on_the_sitemap_and_robots_points_at_it`.
- [ ] `L-20` **Publishing to WebPlus.net (p. 156)** — *declined.* Serif's own paid hosting, retired with the product, and three of the 31 videos are about setting it up. There is nothing to build: the destination does not exist. Publishing to a folder and publishing over FTP are both ticked above and between them reach every host that does.
- [ ] `L-21` **`<meta name="keywords">`** — *declined, and the first thing to say is that the SEO dialog's **focus keyword** is a different thing and does exist.* Video `rh5tpbqz0is` sets *"the search engine description and keywords"* in X8's site properties, so this is a real X8 field; it is refused because Google stopped reading the tag in 2009 and the others followed, which makes it a box whose only effect is to tell a competitor what you are targeting. **The correction that belonged with the refusal is made** (JAN-694): the Auto-generate SEO command's tooltip said it fills in *"titles, descriptions and keywords"*, and what it fills in is a title, a description and a single **focus keyword** that no tag carries. The refusal was right and the tooltip was wrong, so the tooltip now says *"the title, description and focus keyword"*. A one-line edit with no case of its own — there is no behaviour under it to drive, and a case asserting the text of a tooltip is the kind of case this register is written to avoid.
- [x] `L-22` **Deleting a page on the server, and pruning what the site no longer has** — *was the one open box in this chapter with a correctness argument rather than a convenience one; closed by JAN-690*
      <br>The forum's §4h (t1179). Publishing wrote and overwrote and never
      deleted: no unlink, no orphan sweep, no record of what went out last time
      anywhere in the publish path. So renaming *About* to *About Us* left
      `about.html` on the host forever — still reachable, still in anybody's
      index, still linked from any page that cached it — while `sitemap.xml` had
      moved on to `about-us.html`. The site and its own sitemap disagreed and
      nothing on screen said so. **Quick Publish made it worse rather than
      better**, because it is the feature that stops a full rewrite, so the
      stale file was never even passed over.
      <br>**A manifest and a diff, never a sweep of the output folder.**
      `.webcreator-publish.json` is written beside the output and uploaded with
      it, holding the set of files this site believes it published; the next
      publish diffs it and the difference lands in
      `publish_site.last_stats['orphans']`. That shape is the whole safety
      argument: a host folder holds things this app did not put there — a
      `.htaccess`, a favicon somebody uploaded by hand, a folder the host
      installed — and a publisher that removes whatever it does not recognise
      removes those. A folder published before the manifest existed has no
      manifest, and **not knowing means offering nothing** rather than offering
      everything; so does a corrupt one.
      <br>**Shown, and acted on only on consent.** `publish_site` deletes
      nothing at all. The list is presented, `Leave them` is the default button
      so the answer <kbd>Enter</kbd> gives is the safe one, and both answers are
      driven — a dialog that is shown and then ignored is the same defect as one
      that was never shown. **`Leave them` means *not now* and not *never
      mention this again***: a file somebody declined to remove is still out
      there, so it goes back into the manifest and is named again at the next
      publish. The cost of that is being asked twice; the cost of the other way
      is one "not now" turning into a live page nothing can ever find for them
      again, which is this card's own defect wearing a consent dialog. The
      published folder and the web host are offered
      separately, because they are separately stale, and the folder is offered
      **first**: Netlify and GitHub Pages both replace a tree from that folder,
      so a stale file leaves those hosts only if it leaves the folder before the
      deploy runs. The forum's claim that Pages "already prunes" is true only in
      that sense and is written down here rather than repeated.
      <br>**One deleter, three transports, the same shape as the walker above.**
      `delete_tree` is `upload_tree`'s neighbour and mirror: the two must agree
      about what `remote_dir` means and how a relative path joins to it, or an
      upload and a prune aimed at the same host would act on two different
      trees. Folders that held nothing but orphans go out as directory removals,
      deepest first — and every transport refuses one that still holds
      something (FTP's `RMD`, sftp's `-rmdir`, `os.rmdir`), which is the safety
      rather than a check of ours. Driven against the same recording FTP
      stand-in as the walker box above, so it needs no network, and the upload is
      asserted to send **no delete at all**. Evidence:
      `PreviewingAndPublishing.test_a_renamed_page_leaves_a_stale_file_the_next_publish_names`,
      `…test_the_orphan_list_is_shown_and_nothing_is_removed_without_consent`,
      `…test_the_orphan_dialog_lists_the_files_and_defaults_to_leaving_them`,
      `…test_leaving_an_orphan_alone_means_it_is_offered_again_and_not_forgotten`,
      `…test_a_folder_the_app_did_not_publish_into_is_never_offered_for_deletion`.
- [x] `L-23` **Clean URLs, without the `.html`** — *closed by JAN-690, and deliberately not before it*
      <br>The forum's §4h (t1219). Every page published as `<name>.html` and
      every link pointed at it, measured. The gap was never the file name — a
      static host serves `/about/index.html` at `/about` on its own — it was
      that nothing in the app could be told to emit that shape. Behind
      `site['clean_urls']`, every page but the home page is published as
      `<name>/index.html` and addressed as `<name>/`; the home page does not
      move, because it is already the one address a host serves clean.
      <br>**This rode with the box above and could not have shipped before it.**
      Switching an indexed site from `about.html` to `about/` orphans a file on
      the server for *every page at once* — each one live, each one indexed, each
      one now contradicting the new sitemap — which is precisely the defect the
      box above exists to fix. Doing clean URLs first would have been shipping
      the bug before the fix. The switch now produces an orphan list the person
      is shown, which is what makes it safe to offer at all; the case that
      measures that is named below.
      <br>**One place, because the failure is always one of the places being
      forgotten.** The nav, a button, a hotspot, a text frame's own `<a href>`,
      the lightbox and a raw HTML fragment the person pasted in all go through
      `page_html` and all come out through one rewrite, which maps a page link to
      its clean address *and* adds the `../` the moved page now needs for the
      stylesheet, the pictures and the fonts. The two halves have to happen
      together: a page moved down a folder with its stylesheet link left at the
      top is a site with no styling. The sitemap, the canonical tag, `og:url`,
      `news.json` and the RSS item links go through one `page_url_path` for the
      same reason.
      <br>**Off unless asked for, and the preview is always built with it off.**
      Changing the addresses of an indexed site breaks every inbound link to
      them, so it is a decision somebody takes and never something an upgrade
      does to them — a document saved without the flag publishes byte for byte
      what it always did, measured across all 38 object types. And a preview
      opens over `file://`, where `about/` is a directory and not a page, so a
      clean-URL site would preview as a set of broken links; only a web server
      turns `/about` into `about/index.html`. Served from a real HTTP server the
      shape resolves as promised: `/about` → 301 → `/about/` → 200, and every
      relative link on that page returns 200. Evidence:
      `PreviewingAndPublishing.test_clean_urls_move_every_page_and_every_link_and_address_that_names_it`,
      `…test_turning_clean_urls_on_orphans_the_old_address_of_every_page_at_once`,
      `…test_a_site_that_was_never_told_about_clean_urls_publishes_as_it_always_did`,
      `…test_the_preview_is_always_built_with_clean_urls_off`,
      `…test_a_clean_url_page_carries_a_linked_picture_and_a_real_heading`.
      <br>That last one is the merge's case rather than the feature's. `clean_urls`
      was built while **C**'s linked pictures (JAN-652) and **J**'s heading levels
      (JAN-688) were being built beside it, and the three met without a single
      textual conflict — because the rewrite is a pass over the *emitted* page
      rather than a parameter threaded through the publisher, so every object
      type goes through it by construction. That argument is sound and it is
      still an argument, so a linked picture and a real `<h1>` are published onto
      a moved page and read back: a linked asset is the one picture whose bytes
      come off the person's disk at publish time, which makes "it lands in
      `images/` and the moved page can still see it" two claims and not one.

## M. The inert census

What is on the window and does nothing, **counted rather than remembered**.
GRAPHICartist has one of these per control and it is the half of its register
that catches the failure a parity list cannot: a command that is present,
enabled, documented — and wired to a hint that says it is not built. Those are
not gaps in the register; they are gaps *behind* it.

- [x] `M-01` **No control on the window is shipped inert, and the census is empty**
      <br>The case walks the real menus and toolbars looking for the wording a
      stub uses — "not available in this clone" — and asserts the set it finds
      is **exactly** `KNOWN_INERT`, which is now the empty set. Evidence:
      `TheInertCensus.test_no_control_on_the_window_is_shipped_inert`.
      <br>**It was five, and two cards emptied it.** **JAN-689** built the photo
      bar's pair, **Edit Properties** and **Position Image**, which had said
      "part of the Serif suite, not available in this clone" and are now the
      Picture Frame properties dialog and a pan tool on the canvas (section
      **C**). That left three, and **JAN-653** built those: **Node Edit**, **Pen
      / Curve** and **Hotspot** were all waiting on the same missing thing — an
      editor for a path of nodes on the canvas — so they came off in one change
      and not three. Where they are now ticked is section **D**.
      <br>**Empty is not this case retiring.** It failed on each of those cards,
      which is exactly what it is for: a label set changed and the register had
      to change with it, in the same commit. What it asserts now is that nothing
      new arrives wired to a hint saying it is not built — the one gap a parity
      list cannot catch, because the control is present, enabled and documented.
- [x] `M-02` **Every other action on the window is connected to something**
      <br>A `QAction` with no receiver is a menu item that does nothing at all,
      which is a worse failure than an honest stub because nothing on screen
      says so. Every action on every menu and every toolbar, less the submenus,
      the disabled and the `QWidgetAction`s that are widgets parked on a bar
      rather than commands (and less anything the census above has named, which
      is nothing today). Evidence:
      `TheInertCensus.test_every_other_action_on_the_window_is_connected_to_something`.
- [x] `M-03` **Every tool on the rail inserts a type the publisher knows**
      <br>The rail and `DEF` are two lists that must stay one list: a tool that
      inserts a type the renderer has no branch for is a tool that drops an
      invisible object on the page. The exceptions — the tools that work on what
      is already on the page rather than inserting anything — are declared in
      `MODAL_TOOLS` beside the tools themselves and read from there by the case,
      so a new one has to say so in the app rather than be excused in the test;
      the case also asserts every name in that list is a tool the rail really
      built, so it cannot become a place to park a stub. Evidence:
      `TheInertCensus.test_every_tool_on_the_rail_is_a_type_the_publisher_knows`.
- [x] `M-04` **Every object type has a name the window can show** (39 types)
      <br>`TYPE_NAMES` and `DEF` are a third pair of lists that have to stay one
      list, and this one is a crash rather than a cosmetic gap: the status row,
      the context bar and `Check Links` all index `TYPE_NAMES` by the selected
      object's type, so a type with no name raises `KeyError` the moment
      somebody clicks one. **Added by JAN-653, which found the census already
      out of step**: `hitcounter` had been missing since the Visitor Counter
      shipped, so selecting one on the page threw — a live object nobody could
      select, behind a register that ticked it. The case selects every one of
      the 39 types on a real page and reads the name back off the window.
      Evidence: `TheInertCensus.test_every_object_type_has_a_name_the_window_can_show`.
- [x] `M-05` **Every Insert-menu entry has a tool or a command behind it** (30+ rows)
      <br>Evidence: `TheInertCensus.test_every_insert_menu_entry_has_a_tool_or_a_command_behind_it`.

### The three rail stubs were one gap and not three, and that is how they went

This section used to end by saying that **Node Edit**, **Pen / Curve** and
**Hotspot** all wanted a polygon editor on the canvas that did not exist, that
section **D**'s hotspot line was where that was written down, and that the one
piece of work was what would empty the census. **JAN-653 built the editor, all
three went live in one change, and the census is empty.** The prediction the
register made — one missing thing behind three apparently separate stubs — is
worth leaving on the record because it is the whole argument for counting inert
controls rather than listing them: a census that had logged three unrelated
gaps would have been scheduled as three cards and costed as three.

The other two went the same way and a card earlier: **Edit Properties** and
**Position Image** were a `serif_stub` pair waiting on a Serif application that
no longer exists, which looked like the *least* tractable entry on the list
until JAN-689 read them as a frame-properties dialog and a pan tool and built
them. Neither card was scoped off this census, and both had to move it.

What is left here is the case, and an empty set is a stricter assertion than a
named one: the next control that ships with a hint saying it is not built fails
it on the way in.

### The FTP dialog's SFTP option was the sixth question, and it is answered

It was asked here because the combo is not a `QAction` and the census walks
`QAction`s, so *"is the protocol combo's third entry a sixth inert control?"*
could not be answered by the census itself. **JAN-678 answered it by deletion:
SFTP/SSH uploads now, so there is no inert control and no refusal to judge.**
The rule that was being derived to judge it is worth keeping, because the next
control like it will need it:

> **A control that refuses at the point of use, naming the cause, is not a
> stub. A stub is a control that looks live and says nothing.**

Where the behaviour is now asserted is chapter **L**'s secure-publish box, and
the case that used to pin the refusal is replaced by its inverse —
`PreviewingAndPublishing.test_choosing_sftp_in_the_dialog_uploads_instead_of_apologising`
picks SFTP in the real dialog and asserts there is no refusal in what it says
back and no message box, and that the typed host, port, user, password and
remote folder reach the upload. Dropping the transport and putting the red note
back would fail it.

## N. Serif's 31 WebPlus videos — watched, not listed

Catalogued on JAN-596 from Serif's own channel (*Serif YouTube video index —
113 videos across PagePlus, DrawPlus, WebPlus*). **Twenty-seven matched, four
declined**, and the four are Serif's own paid hosting and an email service that
no longer exists — written in rather than left out, because a register that
silently omits them reads as incomplete and one that declines them reads as
finished.

**JAN-619 wrote this table from the titles. JAN-677 watched the captions.** The
transcripts are at `~/.local/share/paperclip-tools/serif-transcripts/raw/`
(JAN-674) and `to-text.py` beside them flattens a `json3` into prose.

- **26 of the 27 matched videos have captions and all 26 were read.** The miss
  is `_6y9Mn_rFa4` (*Starter Edition overview*), for which YouTube holds no
  caption track at all — recorded as uncaptioned below rather than left silent.
  `38qXxjzD6Y8`, one of the four declines, is also uncaptioned; it changes
  nothing, because the decline is about a dead mail service and not about what
  the video shows.
- **The corpus's own shape, corrected while counting it.** 702 files, **372
  videos** — but *not* two files each: **330** videos landed as both
  `<id>.en.json3` and `<id>.en-orig.json3`, and **42** as `en-orig` only
  (330×2 + 42 = 702). `QYcBElNSjqc` is one of the 42, which is why a de-dup
  that only globs `*.en.json3` — as `to-text.py` does — silently loses it and
  reports 330. The *Pictures 1* row below was read from its `en-orig` file.
- **Eight rows moved.** A title is not a demonstration; the "watched" column
  says what each video actually shows and the "where" column is now the answer
  to that rather than to the title.

| video | title | watched → where |
| --- | --- | --- |
| `3vH4ytouYco` | WebPlus X8 Overview | **moved.** Not *"the window, tour for tour"* — it is 158 words of advert and names no part of the window. It sweeps **B** templates, **C** drag-and-drop pictures, **E** galleries and sliders, **G** social, **H** music and video, **I** forms, **F** e-commerce, **E** the Google map, HTML5 output and the task assistant. The actual window tour is the next row but one. Still the video id the YouTube embed case publishes |
| `TW2IXucNY2M` | See What's New in Serif WebPlus X8 | **moved, and the most productive row in the table.** Said **A** Task Monitor, **E** Slider, **H** Audio Player, **K** Assets. The Audio Player is not in it at all. What *is*: photo galleries and a photo timeline, the **magnifier** (= our `imgzoom`, so **E**, and the reason that line now says fourteen and not nineteen), **watermarking** (→ new **C** line), a rollover Pinterest button (**G**), **pre-made forms** (**I**), **objects that fade and animate in and out of view** (→ new **E** line), **smooth page scroll** (→ new **L** line), the Slider Studio (**E**), the Task Monitor (**A**), embeddable fonts (**K**), site membership (**F**), *export objects as widgets* |
| `Q4RiUElH8nw` | X8 Tutorial — Discover WebPlus | **confirmed, and this is the real window tour**, 748 words of it, menu bar → context toolbar → tool rail → tabs → Task Monitor → hint line → zoom, matching **A** panel for panel. It also names **PhotoLab** (→ **C**'s adjustments line) and X8's saved *workspaces* with a Reset to Default, which nothing here has and which is not worth a box |
| `xW3Kro_gUqE` | X8 Tutorial — Quick Start | **widened** from *"Startup Assistant + templates"*: also template page selection, add/delete/rename page, the navbar **overflow warning**, *Edit on master page* (**B**), the asset browser's **search box** (**K**), Slider Studio's autoplay/dwell/transition (**E**), and **map markers** (**E**) |
| `QYcBElNSjqc` | X7/X8 — Pictures 1: The Basics | **confirmed → C**, and the **C** fit line now cites this instead. Also shows picture-from-remote-link, TWAIN scanner acquire, **empty placeholder frames**, ctrl-drag duplicate, **dynamic guides**, and a picture outline set from the Line tab. (Read from `en-orig`; see the de-dup note above) |
| `2CG_d6bOx30` | X7/X8 — Pictures 2: Positioning | **moved, and it is the finding that mattered.** Cited by **C** for *the three fits*; watched, it is almost entirely **Position Image** and **Edit Properties ▸ Picture Frame** — which were then section **M**'s two inert controls — with **four** scaling modes and vertical/horizontal alignment. It became **C**'s own box and **JAN-689 built it**, which is how a mis-cited video ended up closing two census lines |
| `_Fjpc1A7SCQ` | X7/X8 — Pictures 3: Cutout Studio | **confirmed → C**, control for control: discard brush, keep brush, erase, grow tolerance, zoom slider — all present here, and *show tinted* with them since JAN-929. Serif additionally has a preview whose background colour changes; the **C** line says why ours does not need that one |
| `9x4WTj519Mc` | X7/X8 — Cookie Control Scripts | **confirmed → L**, exactly: a Civic UK script pasted into *View ▸ Page HTML Source* with a second file added through *Site Manager ▸ File Manager*. Ours is emitted, which is the **L** line. Also shows that every X8 template ships a privacy-policy page |
| `hhrhh9802Tk` | X7/X8 — Setting up third party hosting | **confirmed → L**. It was the source of two small gaps on that line — a *list* of named FTP accounts, and a **Test** button that checks the login before publishing — and **both were built on JAN-694**. Still outstanding from it: publish selected pages vs all pages |
| `EQadNJNWNr8` | X7 — Design Your Own Website with Drag and Drop Simplicity | **moved.** Not the Assets panel: 153 words of advert for X7 generally — custom layouts, *"even add your own code"*, ready-made graphics, nav bars, social gadgets, forms, the site manager for SEO, **a dedicated video player** (**H**, and the reason `videoplayer` is parity and not an extra), HTML5, 64-bit. **K**'s assets line now cites `xW3Kro_gUqE`'s asset-browser search instead |
| `fq1Goq_AVqc` | X7 Tutorial — Quick Start! | **confirmed → B**, the same arc as X8's quick start. Its one feature nothing here has: the **Objects tab**, a tree of every object on the page with thumbnails, used to reach a slider's third panel. Our Layers panel is the near relative |
| `rh5tpbqz0is` | X6 Tutorial — Creating a Site From Scratch | **confirmed → B** (p. 18). Source of two new **B** lines: **attach an object to the bottom of the page** and **a favicon in Site Properties** — both now ticked, the favicon on JAN-694. Also: page *name* vs *title* vs *file name* as three fields, and site-properties keywords (declined in **L**) |
| `ec9tYm2u2ag` | X6 Tutorial — QuickStart! | **confirmed → B**, and adds *autofit text to frame*, dynamic guides, and dragging a **page-layout asset** onto the page edge to create a sibling or child page |
| `CdhBO4vrkAc` | X6 — Create a Website Now! | **moved** from *"design templates"*: 486 words sweeping the whole product — Flickr-linked galleries, 40 import file types, Button Studio / PhotoLab / Cutout Studio, smart guides, mobile pages with device detection, blog, forums, **surveys**, e-commerce with **product options** (→ **F**'s product box, closed by JAN-692), **a Google map with street view** (→ **E**'s new open box), Site Checker, analytics, mailing lists, password-protected pages |
| `xv5jjwyypyY` | Customizing a Website is So Easy with WebPlus X6 | **confirmed → B** — 97 words, and it is precisely templates and their colour schemes: *"over 60 templates… choose from a hundred colour schemes"* |
| `afk-vV-4NIw` | Mobile Sites are Easy with WebPlus X6 | **confirmed → L**, and it confirms the difference the line claims: X8 inserted *separate mobile pages* and set up *"smart browser detection so mobile devices are automatically redirected"* |
| `t-_lrAm6PKA` | WebPlus X6 Makes E-commerce Easy | **widened → F.** Not a PayPal tour — PayPal is never named. It is *stores*: product photos through the cutout studio, step-by-step wizards, *"as many products and pages as you want"*, **product options and shipping details**, and plugging in other providers. **F**'s product box is this row, and JAN-692 closed it: options, postage and a second and third processor |
| `Iw1zpiRg8Ec` | X5 Tutorial — Creating a Site From Scratch | **confirmed → B.** Also: attach-to-bottom again, the colour **Scheme Designer** re-applied to a finished site, and the Styles tab's *modify Normal* cascading to every style built on it |
| `gEKxFr40Vsk` | X5 Tutorial — Getting Started | **confirmed → B.** Adds the **page locator** in the preview window, and the picture control bar's replace/zoom/rotate/pan — `2CG_d6bOx30`'s subject again, so it is four versions old and not an X8 flourish (built, **C**) |
| `VNk5KHv1ziI` | X5 — Create a Website Now! | **confirmed → B** as an overview. Names street view (**E**), Flickr-linked slideshows, online booking with email confirmations, and *"tooltips and handy status bar hints"* — which is **A**'s hint row |
| `BeKEqa6roXA` | X4 Tutorial — Hyperlinks & Anchors | **confirmed → D**, all five link kinds, and the case keeps citing it. Source of **D**'s new open box: a **target window** per link, and **anchors listed on the navigation bar**. Also: a ready-made *top* anchor (our back-to-top object) and linking a thumbnail to its full-size picture |
| `9GiepfMPAhM` | X4 Tutorial — Quick Start | **confirmed → B.** Also *make a child* on the site tab (our indent, **B**) and the page locator |
| `6fWKQvEs3WY` | X4 Web Design Software — Overview | **moved** from **A** to an overview with no window in it: quick Builder, forums, blogs, live news feeds, Flash photo galleries, podcasts, free form processing, **PhotoLab** (**C**), Cutout Studio, *import Word / OpenOffice documents*, booking with calendar, a CMS, AdSense, analytics |
| `UGLjvup6Ess` | WebPlus X2 Overview | **confirmed → A** as an older window, *"every feature in it a subset of X8's"* — which the captions bear out, with one wrinkle: X2 advertised **live RSS news feeds**, fetched from somebody else's server. Section **O**'s News Feed is not that and says so |
| `7IDqx3ra9VQ` | Add Gadgets with the Free Web Designer, WebPlus Starter Edition | **moved.** Cited by **F** for the HTML/embed object; watched, it is 76 words of inserting objects generally — drag a gallery off the quick-build bar, pick a smart object for a blog, forum **or poll**, paste a YouTube address, drop a map with **a marker and street view**. Belongs against **E** and **H** as much as **F** |
| `_6y9Mn_rFa4` | Free Web Design with Serif WebPlus Starter Edition | **uncaptioned** — YouTube holds no caption track for it, so this row is still a title-match and says so. **A**/**B** on the reasoning that the Starter Edition is X6 with features removed; nothing in it can be outside this register, which four other X6 videos in this table confirm from the inside |
| `0BqakbNPvzI` | Get Online, Publish Your Site Using the Free WebPlus Starter Edition | **moved.** Said *"publish to a folder, and FTP"*; what it actually opens with is **Site Checker** — *"check it for potential issues with WebPlus's automated site checker"* — then preview, then *"you can publish to any host"*. The Site Checker half is **L**'s new Check Links tick |
| `38qXxjzD6Y8` | Creating a Webplus.net Email Account | **declined** (uncaptioned) — an email service on Serif's hosting. It was retired with the product and WEBcreator is a web designer, not a mail host |
| `jziiPZ8vMrI` | X7/X8 — Hosting 1: Setting up WebPlus.net Hosting | **declined**, and the captions confirm it is wall-to-wall serif.com account setup: hosting packages, a domain prefix *"you can't change once it's created"*, payment details. The destination does not exist (section **L**) |
| `_OXLLfvHdgk` | X7/X8 — Hosting 2: Configuring WebPlus | **declined** — the same, from the WebPlus end: the publish dialog's WebPlus.net account fields |
| `8zRhQ842kOw` | X7/X8 — Hosting 3: Creating Email Accounts | **declined** — the same as `38qXxjzD6Y8`, tutorial length |

**What the 26 added, in one place.** Three ticked lines that existed in the code
and in no line of this register (watermarking, the scroll animations, smooth
scroll — all three from X8's own new-features reel), two more ticked lines
whose features were built and unrecorded (attach-to-bottom, Check Links), one
corrected count (fourteen extras, not nineteen), five new open boxes (the
picture-frame controls, a favicon, link target and nav anchors, street view,
product options) and one correction to the **C** fit line's citation. That is
the dividend from reading what was on screen instead of what was in the title.

### Features Serif demonstrates that this register declines without a box

Each named in the captions, each decided here so the next reader does not
re-raise it: **saved workspaces with a reset** (`Q4RiUElH8nw`) — our docks save
and restore and the layout version resets them, which is the same end;
**Flickr-linked galleries** (`CdhBO4vrkAc`, `VNk5KHv1ziI`) — a dead API against
a photo service most of whose users left; **Flash photo galleries**
(`6fWKQvEs3WY`, `UGLjvup6Ess`) — refused on the same ground chapter **H**
refuses the Flash fallback; **export objects as widgets** (`TW2IXucNY2M`) — the
export format was a Serif container nothing else reads; **a content management
system and AdSense** (`6fWKQvEs3WY`) — one is a server, the other is a
third-party tracking script that would make the cookie banner a lie, which is
chapter **G**'s reasoning; and **the Objects tab** (`fq1Goq_AVqc`) — the Layers
panel is its near relative and a second tree of the same objects is not a gap.

## The WebPlus forum, 123 topics, triaged

`research/serif-forum-wishlist.md` §4 (`4a`–`4h`) distils 123 WebPlus topics
from Alfred's Serif Users' Forums. The source posts are at
`~/.local/share/paperclip-tools/serif-forum/forum-corpus.json` (390 topics,
3,593 posts) and every item cites its topic ids, so every claim below was
re-read against the post it came from rather than taken on faith.

**Every item gets exactly one verdict and the verdict names its evidence.** A
register that repeats a complaint we already fixed is worse than no register —
and three of these were already false when the card was written, which is
exactly why the corpus is kept.

| § | the forum's claim | verdict | evidence |
| --- | --- | --- | --- |
| **4a** | *"There is no responsive layout"* — no breakpoints, no fluid frames, no hamburger (t849, t445, t1128, t391, t695, t1141, t387) | **satisfied — the hamburger and the phone column were already here, the rest by JAN-684** | Single-column reflow in design reading order and a real `:checked`-driven slide-in burger were here and opt-in. **L**, five lines. `PreviewingAndPublishing.test_the_responsive_publish_has_both_breakpoints_and_a_real_burger` |
| **4a** | …*breakpoints* plural and *fluid frames* | **was the largest gap; closed by JAN-684** | A second breakpoint — the tablet band, 761px to one under the design width — where the design goes fluid (percentage widths and insets, `height:auto`) instead of being scaled down. Breakpoint settable. The band it replaced put 16px text on screen at 13.08px. **L**. `…test_the_tablet_band_goes_fluid_rather_than_shrinking_the_text` |
| **4a** | *text overflows and gets clipped on phones* | **was true here too; closed by JAN-684** | Found by measuring, not by reading: artistic text is `white-space:nowrap` under `overflow:hidden`, so a 739px headline kept 360px of itself in a phone column. Both reflow bands wrap it. **L**. `…test_a_reflowed_headline_wraps_instead_of_being_cut_off` |
| **4a** | *page size is fixed and cannot be made fluid* | **satisfied** | The design width is still what you draw against, and it is no longer what a visitor gets: below it the page is fluid, above it it grows to fill the window to 150% and then centres |
| **4b** | `FTP has been disabled, use SFTP`; TLS required on the control channel (t892, t1014, t882, t866, t727 …) | **satisfied — the second half by JAN-678** | FTPS/TLS was already here (`ftplib.FTP_TLS`). SFTP/SSH is now here too, over OpenSSH's own `sftp`, so the Bitvise bridge of t727 has nothing left to bridge. Two boxes in **L**; the sixth-control question in **M** is answered by deletion. `PreviewingAndPublishing.test_the_sftp_upload_puts_the_whole_published_tree_on_the_far_side` |
| **4b** | *"the remote folder public_html does not exist"* (t882) | **already satisfied** | `ftp_upload_tree` creates every folder on the way down rather than assuming it. `PreviewingAndPublishing.test_the_ftp_walker_sends_every_file_and_makes_every_folder` |
| **4b** | *the saved password is silently discarded every session* | **satisfied — and the honesty note is closed too (JAN-694)** | A "Remember password" tick, which is the wish. It used to stick in `QSettings` **in plain text with nothing on screen saying so** — what WebPlus did, which is not a defence. It now goes to the **desktop keyring** through libsecret's own `secret-tool` (no new dependency: WEBcreator's only import is PySide6, and `secret-tool` is what GNOME Keyring and KWallet both answer to), and when the keyring takes it any `QSettings` copy is removed, so turning a keyring on does not leave yesterday's plaintext behind. On a desktop with no keyring the old fallback is still the behaviour **and the dialog says so in as many words**, which is the part that was missing. Both branches are driven, against a stand-in rather than Jan's real keyring: `PreviewingAndPublishing.test_a_remembered_password_goes_to_the_keyring_and_leaves_no_plain_copy` |
| **4b** | *a ten-minute hang at the "remote manifest update" stage* | **already satisfied** | There is no remote manifest: Quick Publish diffs locally off `publish_site.last_stats`. `PreviewingAndPublishing.test_a_second_publish_rewrites_only_the_page_that_changed` |
| **4b** | *resumable uploads* | **declined** | A resume needs server-side state about a part-sent file. Re-publishing is incremental already, so the thing a resume saves is one large file's worth of bytes on a dropped connection |
| **4c** | **the Description box emits no `<meta name="description">` at all** (t1017, t823, t837, t878, t1173, t713, t239) | **already satisfied — the claim was false here before this pass** | Emitted on every page, configured or auto-derived, with Open Graph and Twitter beside it. New **L** line. `SocialMedia.test_a_meta_description_is_emitted_whether_or_not_seo_is_configured` |
| **4c** | *no way to inject a cookie banner, analytics, or arbitrary head markup* | **already satisfied** | The banner is emitted (no script to paste), and analytics plus custom head code go in the head. `PreviewingAndPublishing.test_analytics_and_custom_head_code_land_in_the_head`, `…test_the_cookie_banner_publishes_on_every_page_with_no_outside_script` |
| **4c** | *only "editable" fragments of the page HTML can be edited; the HTML editor's cut/copy/paste are greyed out* | **already satisfied, differently** | View ▸ HTML shows the real `page_html`, the HTML object takes any markup, and Insert ▸ Custom CSS takes site-wide rules. What is *not* offered is editing the generated page by hand — deliberately, because the generator would overwrite it on the next publish. **A**, **F**, **O** |
| **4c** | *a Google verification tag, once inserted, cannot be removed* | **already satisfied** | It is `site['head_code']`, a text field you can clear |
| **4d** | `webm` / `webp` import fails (t671) | **already satisfied** | Both are in the picture and video file filters and in `IMG_DROP_EXTS`; `webp` is also an *export* format |
| **4d** | the audio player can only **link** to a local file, never **embed** (t750, t342, t394, t427) | **already satisfied** | `src` is an embedded asset key, `url` is the link — both branches, single track and playlist. `Media.test_the_audio_player_publishes_a_single_track_and_a_playlist` |
| **4d** | no MP3/OGG fallback; no player skinning | **already satisfied** | The player is the browser's own `<audio>` with the page's fill, ink, accent and radius applied, so there is nothing to skin and no codec to fall back from |
| **4d** | the YouTube widget is broken; the fix is a manual document frame (t950, t425) | **already satisfied** | A first-class object, and a `youtube-nocookie` embed. `Media.test_a_youtube_object_publishes_a_no_cookie_embed_of_the_right_video` |
| **4d** | *embedded videos keep disappearing per-browser* (t257, t1018, t874) | **already satisfied** | `<video>` with no plugin and no Flash, asserted by the *absence* of `.swf` and `<embed>`. `Media.test_the_html5_video_player_publishes_a_video_element_not_a_plugin` |
| **4d** | no autoplay control on embeds (t711) | **already satisfied** | `autoplay` is a field on the video player, off by default |
| **4d** | **video as a master-page background — 32 posts, the most-discussed single request in the forum** (t716) | **already satisfied** | `bgvideo` is one of section **O**'s fourteen and a master page's objects appear on every page that uses it, so the two compose. `SitesAndPages.test_a_master_pages_objects_appear_on_every_page_that_uses_it` + `BeyondX8.test_the_fourteen_object_types_x8_never_had_are_exactly_these` |
| **4d** | animated GIFs are referenced, not embedded — delete the file and the page loses the image (t1027) | **already satisfied** | Embedding is the default and is content-addressed, and GIFs are exempted from the watermarker so the animation survives. `Assets.test_an_asset_is_stored_once_and_published_once_however_often_used`. Since JAN-652 a picture *can* be linked instead (chapter **C**) — which is the state this topic complains about, so it is opt-in, visible on the picture itself, and a file that goes missing is reported rather than silently dropped: `LayoutItems.test_a_linked_picture_whose_file_moved_is_reported_and_not_left_blank` |
| **4d** | Flash galleries are dead with no migration path (t1025) | **declined** | No browser will load Flash. The replacement is the gallery, slider and lightbox-gallery objects; what cannot be done is reading a `.swf` back |
| **4e** | secure contact form with no first-party gateway left alive (t1053, t605) | **already satisfied** | Netlify, Formspree and `mailto:`, all three driven. `Forms.test_each_of_the_three_submission_routes_publishes_its_own_markup` |
| **4e** | a styled file-upload button (t724) | **was a real gap; closed by JAN-691** | A field has a type now — eleven of them plus `required`, set in a field editor — and the upload button is CSS over `input[type=file]` in the form's accent colour. The care went on the routes: Netlify and Formspree get `enctype="multipart/form-data"`, `mailto:` cannot carry an attachment and says so instead of dropping the field. **I**. `Forms.test_one_of_every_field_type_publishes_its_own_control`, `…test_a_file_field_says_what_each_of_the_three_routes_does_with_it` |
| **4e** | a store: PayPal / Stripe / Square, downloadable goods, and a handling charge that **cannot be changed** (t1127, t473) | **was a real gap — medium; closed by JAN-692** | Was one item, one price, one currency, PayPal only. Now a product with options, postage and a handling charge in PayPal's own parameter names, and Stripe Payment Links and Square checkout links as the other two targets. Downloadable goods are the digital flag (`no_shipping=1`, no postage). t473's handling charge is read, and read under the name the mode needs. **F**, eight cases |
| **4e** | date-aware event lists that auto-expire past events (t848) | **satisfied by JAN-694** | *Hide entries dated before today* on the News Feed, a filter over the sort that was already there. Today itself stays and undated entries stay; `news.json` and the RSS get the same filter. t848's author's method was *"to delete and re-stack by hand"*, and that is the thing that is gone. Ticked in **O**. `BeyondX8.test_the_news_feed_can_drop_entries_whose_date_has_passed` |
| **4e** | auto-updating index/link page (t274) | **already satisfied** | Insert ▸ Index Page, grouped and linked, updatable in place. `BeyondX8.test_the_index_page_links_to_every_other_page_in_the_site` |
| **4e** | a blog (t888), a comments thread (t970) | **answered on both, by JAN-700** | A comment thread is a Disqus or Discourse embed. A blog's *reading* side — dated child pages rendered as cards — is section **O**'s News Feed; its *posting* side is Bear Blog, named with its route and its price in **F**. Neither needs a server of ours, which was the open half of this row |
| **4f** | superscripts add leading and half the digits are missing (t1091, 21 posts) | **already satisfied** | A character format, driven on a real editor and read out of the published CSS. New **J** line. `Text.test_superscript_and_subscript_reach_the_published_page` |
| **4f** | **H1–H6 heading styles cannot be found or configured; users resize body text instead** (t1172) | **was a real gap here too — closed by JAN-688** | `Format ▸ Heading` sets a level on the selected paragraphs and it publishes as `<h1>`–`<h6>`; the **Heading** style sets level 1 as well as a look. **J**'s line, and six cases |
| **4f** | **tables publish as images, so their text is not readable by accessibility software** (t822) | **already satisfied** | A real `<table>`, every cell, with a head row. `LayoutItems.test_a_table_publishes_every_cell_with_a_head_row` |
| **4f** | the Paragraph Styles toolbar vanished and cannot be restored (t646) | **already satisfied** | Every toolbar's View-menu toggle *is* its own `toggleViewAction`, so a bar that is put away comes back from the menu it went to. `TheWindow.test_every_toolbar_in_the_register_is_built_and_can_be_hidden` |
| **4f** | default font not settable (t514) | **declined as stated, open as meant** | This is cross-cutting item **X-3** (*defaults that do not persist*), reported in all five Serif apps, and it belongs to a suite-wide mechanism rather than to WEBcreator's register. Noted, not boxed |
| **4f** | text no longer flows between linked frames in HTML output (t1022) | **declined** | Chapter **C**'s WritePlus box: linked frames and a hidden overflow area are a print model on a medium that has neither. A web text frame grows. JAN-679 closed that box with the *editor* and left this half declined, in writing |
| **4f** | added dictionary words are ignored by the spell checker (t517) | **already satisfied** | The checker keeps its own added-words list and consults it. `Text.test_the_spell_checker_finds_a_misspelling_and_leaves_a_word_alone` covers the checker; the added-words path is the same list |
| **4f** | HTML output does not match the on-screen layout; ragged margins fixed by hand (t979) | **already satisfied** | The canvas and the publisher share the geometry: an object's `x`/`y`/`w`/`h` becomes the hoisted CSS rule, so what is on screen is what is written. Section **L**'s 38-type census is the guard |
| **4g** | editor *"incredibly slow — I mean REALLY slow"*, stalling on pages that merely link to YouTube (t1203, t497) | **not reproducible — and it cannot be, by construction** | Nothing on this canvas fetches anything: the News Feed cards, the YouTube thumbnail and the map are all drawn locally and the embeds exist only in the published file. There is no network call in the editor to stall on |
| **4g** | **deleting one redundant page wipes the Home page's content** (t1227) — data loss | **already satisfied** | A page's objects live on the page dict; deleting it removes that dict and touches no other, and a site survives the save/load round trip. `SitesAndPages.test_pages_are_added_removed_reordered_and_indented` + `…test_a_site_survives_being_written_and_read_back` |
| **4g** | phantom duplicate image objects in the browser but not the editor (t832) | **already satisfied** | The published page is generated from the object list each time, so there is nowhere for an object the editor cannot see to live. Section **L**'s census is the standing check |
| **4g** | CSS show/hide popup actions stopped working (t1142, t1193, 18 posts) | **already satisfied** | The pop-up rollover and pop-up form are emitted markup plus a few lines of our own script, not a Serif action library. `InteractiveObjects.test_a_pop_up_rollover_publishes_the_panel_it_opens` |
| **4g** | corrupt project files with no repair path (t129, t412) | **real gap — small** | A `.wcr` is JSON, so a broken one is readable and often hand-fixable, which is most of the answer. What is missing is the *recovery on next launch* of cross-cutting item **X-5**. Noted as suite-wide, not boxed here |
| **4g** | Site Checker takes *"an eternity"* on 5,000 pages and reports nothing (t403) | **already satisfied** | Check Links walks the object list, names the cause for each, and reports website links as untested rather than guessing. New **L** line |
| **4g** | nav submenu reordering previews correctly but does not change on incremental upload (t721) | **already satisfied** | The nav is generated from the site tree on every publish, and Quick Publish rewrites any page whose HTML changed — which reordering does. `NavigationItems.test_the_navigation_bar_builds_itself_from_the_site_tree` |
| **4g** | dropdown children run off the right edge (t858) | **fixed — JAN-693, and still not a box** | Our submenu opened left-aligned under its parent with no edge detection, so a drop-down under the last nav item could overflow a narrow window. One rule fixes it: `.obj-nav:not(.v) .nv:last-child>.sub{left:auto;right:0}` — the last item's menu hangs from its right edge instead. Horizontal bars only; a vertical bar's items are already the full width of the bar, and in the phone sidebar `.sub` is `position:static`. **Deliberately no case**: `offscreen` has no window width to overflow, so a case for this would pass whether or not the bug was live, which is the one thing this document will not do. The evidence is a before/after in real Chromium at an 860px window, attached to JAN-693 — the drop-down's text is clipped at x=859 before and the panel ends at x=834 after |
| **4g** | *"there was an error generating the navbar"* appears as the Google search result text (t495) | **already satisfied** | The nav cannot fail into a string: it is built from the page list, and if there are no pages there are no items. And the search result text is now the meta description, which is the **4c** line above |
| **4h** | **download a live site back into the editor** (t465, t425) | **already satisfied, approximately** | File ▸ Import Website Folder reads a folder of HTML into pages and objects — the thing WebPlus support said *"cannot be converted back into design elements"*. Approximate by nature, and the import dialog says so. `BeyondX8.test_an_existing_website_folder_is_imported_back_into_pages` |
| **4h** | publish clean URLs without the `.html` (t1219) | **was a real gap — small; closed by JAN-690** | `site['clean_urls']`; a tick in **L** |
| **4h** | delete a page **on the server**, with sitemap and manifest kept consistent (t1179) | **was a real gap — medium; closed by JAN-690** | The manifest, the diff and the consented sweep; a tick in **L** |
| **4h** | target a specific PHP version — hosts are forcing 8.2 (t396) | **declined** | Nothing published here is PHP. A static site has no server-side version to target, which is the point of publishing static |
| **4h** | HTTPS/SSL as a first-class concern — visitors warned the site is unsafe (t252, t366, t428) | **already satisfied** | Certificates are the host's, and all three hosting routes the app guides you to (GitHub Pages, Netlify, the guided hosts) are HTTPS by default. What the app owns is not emitting anything that breaks the padlock: no `http://` asset, no outside script, no third-party widget. **G** and **L** |

**Count.** Fifty items, fifty verdicts: **36 satisfied** (of which four are
satisfied *differently* from the way WebPlus did it and say how, and four were
gaps when this table was written and were closed before it had been read twice
— §4b's SFTP by JAN-678, §4a's tablet band and §4a's clipped headline by
JAN-684, §4f's headings by JAN-688), **6 real gaps**, **5 declined with a
reason**, and **3 that are none
of those** — one true of the posting half of a blog and false of the reading
half, one (the slow editor) that this architecture cannot reproduce because
nothing on the canvas fetches anything, and §4a's fixed page size, which the
tablet band answered on its way past.

Of the six gaps: **five became a box above** — two medium (§4e's store, §4h's
server-side delete) and three small (§4e's field types, §4e's event expiry,
§4h's clean URLs). **Four of those five are ticks now**: §4h's server-side
delete and §4h's clean URLs were closed together by JAN-690, in that order and
not the other, because turning clean URLs on is itself the largest orphan a
site can produce; §4e's field types by JAN-691; and §4e's store by JAN-692,
which is the only medium one left after JAN-690's. **The fifth and last is
§4e's event expiry, closed by JAN-694**, so all five are ticks now and the
column above no longer says *real gap* for any of them. The sixth is cross-cutting item
**X-5**, crash recovery on next launch, which belongs to the suite and not to
this app. One more — the drop-down running off the right edge — is a CSS fix
on the last nav item that `offscreen` cannot witness, so it is *not* ticked or
boxed here, for the same reason no line in this document claims anything about
where a window lands. **It is fixed, on JAN-693**, and its evidence is a browser
screenshot on that card rather than a case in the suite. (This paragraph's
arithmetic did not add up before JAN-688 either: it said *five* open boxes and
then named six, and said *three small* and then named four. It names what it
counts now.)

**Three of the forum's loudest claims were already false here before this pass
started**, and they are the reason the corpus is kept rather than the summary:
there *is* a responsive publish, the description meta *is* emitted, and FTP over
TLS *does* work. Had this pass trusted the wishlist, three build cards would
have been opened to rebuild things that already exist.

**And one of its claims was true here, which is the reason the corpus is not
enough on its own.** §4a's *"text overflows and gets clipped"* was reported of
WebPlus and reproduced in our own output — a headline keeping 360px of its 739px
— and no amount of re-reading the forum would have found it. JAN-684 found it by
publishing a real multi-object page both ways and measuring what came back, which
is the method §4a's row above now rests on rather than a read-through.

## Chapters 13 and 14

Chapter 13 is *Contacting Serif* and *Credits*, and chapter 14 is the guide's
own index. Neither describes anything a site builder does. Help ▸ About and the
two bundled guides are section **A**'s Help row.

---

## O. Beyond X8 — Jan's own

**A**–**L** measure this app against the X8 guide, so everything in it that X8
never had is *invisible to them*. That is a hole with a shape: a refactor could
drop the page-flip object, the GitHub publish route or the whole SEO menu and
every box above would still be ticked and the suite would still be green. This
section is the other axis.

**For this app the risk is not that Jan's work was left behind.** WEBcreator
*is* the original app — one PySide6 file — and the Qt/C++ rebuild its two
siblings had never happened here, so there is nothing to port. The risk is that
*this pass's own augmentation* regresses it. Hence: inventory, and a case each.

- [x] `O-01` **Fourteen object types X8 had no equivalent of**
      <br>News feed, text rotator, accordion, skills bars, 360° spin,
      background video, back-to-top, page-flip, before/after wipe, lightbox
      gallery, tabs, ticker, portfolio with filters, visitor counter.
      **Asserted as a set and not as a count**, because section **L**'s census
      proves each of the 39 types publishes *something* — which a build that
      quietly dropped the page-flip and gained a replacement would still pass.
      <br>**It is fourteen and not nineteen, and being strict about that is the
      point.** Watching X8's own new-features video `TW2IXucNY2M` moved three
      candidates back across the line: the **magnifier** is X8's, so `imgzoom`
      is parity; the **dedicated video player** is X8's (`EQadNJNWNr8`), so
      `videoplayer` is parity; **pre-made forms** are X8's, so `popupform` is
      parity. A register that claims credit for X8's own features is the same
      lie as one that misses ours. Evidence:
      `BeyondX8.test_the_fourteen_object_types_x8_never_had_are_exactly_these`.
- [x] `O-02` **The News Feed — the site's own sub-pages, rendered at publish**
      <br>Not X8's RSS gadget, and the difference is the whole feature. X2 and
      X4 advertised *"live RSS news feeds"* (`UGLjvup6Ess`, `6fWKQvEs3WY`):
      somebody else's feed, fetched at view time, from Serif's servers. This is
      the site's own dated child pages, rendered into the markup **at publish**,
      so the cards work offline, over `file://` and in the in-app preview, and a
      search engine sees real links rather than an empty box. The half that
      silently rots is the order — newest first, by the page's own date and not
      by authoring order — so that is what the case reads. Evidence:
      `BeyondX8.test_the_news_feed_publishes_a_card_per_child_page_newest_first`.
- [x] `O-03` **The News Feed can drop entries whose date has passed** — the forum's §4e (t848), whose author's method for an events list was *"to delete and re-stack by hand"*. *Hide entries dated before today* turns the feed into a what's-on list; left off — which is the default — an old news story is still worth reading and nothing changes. `news_drop_past` filters over the existing sort, which was the hard half and was already done.
      <br>**Two edges are the feature, and both are cases.** *Today stays*: an event is on all day, and a list that drops this morning's talk at 00:01 is the same bug pointing the other way. *Undated entries stay*: no date is not a past date, and dropping them would make the flag delete half of an ordinary hub. Driven against real dates either side of a real `date.today()` rather than a frozen clock, because the thing being tested is a date comparison and a frozen clock is the one thing that cannot catch it going stale.
      <br>**And the cards are not the only copy of the list.** `news.json` and the per-hub RSS are built from the same items, so the flag reaches them too — a feed reader showing last month's talk is the same bug one file over. The editor canvas honours it as well, and pays for the byline scan it normally skips only when the flag is on. Evidence: `BeyondX8.test_the_news_feed_can_drop_entries_whose_date_has_passed`, `…test_the_events_flag_reaches_news_json_and_the_rss_feed_too`. It is in **O** rather than **E** because the News Feed is ours; X8 never had one of these to get wrong.
- [x] `O-04` **Publishing to GitHub Pages**
      <br>X8 published to a folder, to FTP, or to Serif's own hosting. This is a
      third route and it is ours, per-site, configured on the document rather
      than the app. Driven with the shell stood in for, so the case reads the
      deploy script the app actually composes — including the two files GitHub
      Pages needs and that nothing on screen would tell you about: `.nojekyll`,
      without which Pages silently drops every folder whose name starts with an
      underscore, and `CNAME`, without which a custom domain is lost on the next
      push. Evidence:
      `BeyondX8.test_publishing_to_github_pages_writes_nojekyll_cname_and_pushes`.
      <br>**What standing the shell in could not see, and JAN-698 did.**
      `QProgressDialog::close()` emits `canceled()` — measured offscreen, not
      assumed. Both publish helpers closed their 'please wait' dialog and *then*
      read the flag that signal sets, so every run came back cancelled, and both
      `publish_github` and `publish_netlify` return silently on that word: a push
      that genuinely reached GitHub showed no dialog at all, and a push that
      failed had git's own complaint replaced by a cancellation nobody asked for.
      The case above never met it because it replaces `_run_shell` wholesale.
      The two cases that would have are now here, driving the real helpers — git
      against a bare repository on disk, the Netlify CLI against a stand-in that
      prints what `netlify deploy` prints — and both fail on the old code.
      Evidence:
      `PreviewingAndPublishing.test_a_github_publish_that_worked_says_so_instead_of_going_quiet`,
      `…test_a_netlify_deploy_that_worked_says_so_instead_of_going_quiet`.
- [x] `O-05` **Auto-generated SEO for every page, with AI as the optional half**
      <br>The SEO menu is ours (section **A**): X8 had no notion of a meta
      description it could write for you. The generator runs with no key and no
      account — title, a 120–160 character description from the page's own text
      *in visual reading order*, and a focus keyword — and an OpenAI key, if one
      is in Settings, replaces the heuristic rather than being required by it.
      Driven down `_auto_seo_fields`, the no-key path, and then published,
      because a generator whose output never reaches the head is the forum's
      §4c complaint with our name on it. Evidence:
      `BeyondX8.test_auto_generated_seo_reaches_the_published_head`.
- [x] `O-06` **Importing an existing website folder back into the editor**
      <br>The thing WebPlus support told the forum *"cannot be converted back
      into design elements"* (§4h, t465, t425). Approximate by nature — the
      import dialog says so to the user's face — and the approximation is: a
      folder of HTML in, pages and objects out, with their text and the links
      between them. Evidence:
      `BeyondX8.test_an_existing_website_folder_is_imported_back_into_pages`
      (steps aside where BeautifulSoup is not installed).
- [x] `O-07` **Opening a WebPlus `.wpp` publication**
      <br>Cross-cutting item **X-2** of the forum register — *users locked out of
      decades of their own work*, people begging strangers to convert files —
      and on that evidence the single biggest reason somebody would install this.
      **This box names no case in `test_parity.py`**: the importer has its own
      suite, `test_webplus_import.py`, which needs Jan's archive and so cannot
      be part of this file's 88. Said here rather than left to be discovered.
- [x] `O-08` **Custom CSS, site-wide**
      <br>Insert ▸ Custom CSS. X8 let you paste markup into a page's source; it
      had no stylesheet of your own. Published into `style.css` and **not**
      inlined per page, which is the whole reason to have it — the case asserts
      the rule is in the stylesheet and in neither published page. Evidence:
      `BeyondX8.test_custom_css_reaches_the_published_stylesheet`.
- [x] `O-09` **Insert ▸ Index Page — a grouped, linked index that can be regenerated**
      <br>The forum's §4e (t274), whose author's current method is *"delete and
      re-stack by hand"*. The off-by-one that would make it link to itself is
      the only way this can be wrong and still look right, so that is the
      assertion. Evidence:
      `BeyondX8.test_the_index_page_links_to_every_other_page_in_the_site`.
- [x] `O-10` **Arrange ▸ Move Repeated Objects to Master Page**
      <br>Ours, and the tidy-up that every site imported from a folder needs,
      because each of its pages carries its own copy of the footer. Driven down
      `find_repeated`, the half that decides: it has to spot the copy on all
      three pages and leave the one-off on the home page alone. Evidence:
      `BeyondX8.test_an_object_repeated_on_every_page_is_offered_to_the_master`.
- [x] `O-11` **File ▸ Export As Picture**
      <br>X8 exported a website; it could not hand you a PNG of the page. Scale,
      DPI or an explicit pixel width, optional supersampling, optional
      transparency, PNG/JPEG/TIFF/BMP/WebP. Driven down `render_page_image`, the
      shared paint path the exporter and the Site panel's thumbnails both use,
      and the case reads a pixel rather than trusting a non-null image.
      Evidence: `BeyondX8.test_the_page_exports_as_a_picture_of_itself`.
- [x] `O-12` **Insert ▸ Contact details — one set of details, any number of frames**
      <br>X8 had no such link, and a phone number typed into nine pages is a
      phone number wrong on eight of them. The email has to come out clickable
      or the frame is a picture of a contact, which is what the case reads.
      Evidence:
      `BeyondX8.test_a_contact_details_frame_carries_the_field_from_site_properties`.
- [x] `O-13` **Snowfall and a custom scrollbar, both opt-in**
      <br>The two smallest things in this section, included because the
      alternative is that they are remembered. Both sides asserted: a site that
      snows without being asked is a worse defect than one that cannot snow.
      Evidence:
      `BeyondX8.test_the_snowfall_and_the_custom_scrollbar_are_opt_in_and_reach_the_page`.
- [x] `O-14` **The How to panel — forty-two recipes you can read *and* run**
      <br>X8 answered "how do I…" with a help file in another window. This is
      forty-two jobs, grouped and searchable, in the How to tab beside Assets
      (the tab the left side opens on, since JAN-1009), with a picture of the
      control under the steps that name one — and each one carries the **id of the command it describes**, so
      *Do it* runs the very thing the steps name. That is the whole argument for
      it over a page of the manual, and it is also the thing that rots silently:
      a recipe pointing at a command nobody wired is the dead-menu-item fault one
      level in. Hence the census — every `action` resolved against the window's
      own registry, not against a list of ids — and the button driven through to
      the object it inserts. Which recipe you were reading survives the session,
      and Follow turns the tab to the job about whatever was last clicked.
      Evidence:
      `HowTo.test_every_recipe_action_names_a_command_this_window_really_has`,
      `HowTo.test_do_it_runs_the_command_the_chosen_recipe_describes`,
      `HowTo.test_a_new_session_opens_on_the_recipe_the_last_one_was_reading`,
      `test_howto.py`, and `tools/check-howto.py` for the same question on a
      shown window.

**Already ticked in A–L, and ours rather than X8's.** These are not repeated as
boxes here; the lines above say so where they sit: the **SEO menu** and the
sitemap/`robots.txt` it drives (**A**, **L**), light/dark/follow-the-desktop
(**A**), View ▸ HTML (**A**), the two bundled guides and the updater (**A**),
spell check (**J**), the twenty generated QuickShapes (**K**), the
`youtube-nocookie` embed (**H**), the emitted cookie banner (**L**), the
keyboard-reachable nav drop-down (**D**), the no-API-key map (**E**), search
without an index (**F**), the modern share networks and the Open Graph block
(**G**), and the one responsive page that replaces X8's second site (**L**).

**And one thing in this section is a liability, not an asset.** Page password
protection (**F**) *deters*, it does not secure — the HTML is downloadable — and
that line says so rather than implying otherwise, which is the only honest way
to ship it.

---

## What is open, in one place

Every box still open has a reason written above, against the box itself. How
many there are is `python3 tools/parity-counts.py`, not a number on this line —
see *What holds a tick up* for why this page stopped carrying totals.

**The list below is the single record of what has closed.** Each closure is its
own numbered item, struck where the box stood, carrying the card that closed it
and what that card found. There is no summary of it, here or at the head of the
document, because there were two and keeping three copies of the same news in
step is what made two cards ticking unrelated boxes conflict (JAN-715). **The
numbering never changes**, so a card citing a number still points at the same
box; a closed box is struck in place rather than removed.

So, to close a box: strike its item below, add your paragraph to that item, tick
the box in its own section, and touch nothing else in this file.

**Closed since this list was written:**

1. ~~**J** — no text frame publishes an `<h1>`–`<h6>`.~~ **Closed by JAN-688.** There is a `Format ▸ Heading` control now — Normal and levels 1–6 — and a level publishes as the tag, carries the frame's own type scale as its look, is kept by both importers, and gives `seo_head` a page headline to use as the search title. **Two of the three sentences this line used to make its case were wrong**, both measured before anything was built: the publisher had always passed an `<h1>` through (nothing could *make* one), and the "dead `<h1>` lookup" was in `parse_article`, which reads other people's pages — `seo_head` never had one to revive. (Forum §4f, t1172.)
2. ~~**L** — nothing happens between 761px and the design width.~~ **Closed by JAN-684**, which measured the band rather than reasoning about it: the page was not unscaled there as this line said, it was *scaled*, which took 16px body text to 13.08px on an 800px window and left a 15px-wide band where neither the script nor a media query was laying the page out at all. There is a fluid tablet band now, the breakpoint is settable, and responsive is the default. The forum's loudest single theme (§4a, 7 topics), and its own standard for it was *"95% of web traffic is on mobiles"*.
2a. ~~**D** — Hotspots, waiting on a polygon editor that **M**'s three rail stubs all wait on too.~~ **Closed by JAN-653, and the prediction held exactly.** One node-path editor turned on all three — **Hotspot**, **Node Edit** and **Pen / Curve** — in a single change, and they were the last three on section **M**'s census, so **the census is now empty** (item 10 took the other two). Hotspots publish a real `<map>`/`<area>` whose coordinates survive the responsive reflow; the Pen draws straight or Catmull-Rom-smooth paths that publish as one inline SVG `<path>`. One box of this list remains and it is import, not authoring: a WebPlus document's own hotspots still come in as their bounding rectangle (section **D**).
4. ~~**C** — WritePlus and the story overflow model. *Open*: the editor is a day's work; the overflow model is not wanted.~~ **Closed by JAN-679**, exactly along the line the open entry drew. The editor is a day's work and it is built: Format ▸ **Writing Window…** (`Ctrl+Shift+E`) opens the selected text frame's text in a resizable window, Apply writes it back to that frame, Cancel leaves it alone. The overflow model is still not wanted and now it is *refused in writing* on the box, so the next reader does not re-open it — a web text frame grows, so a hidden overflow area has nothing to hold and an AutoFlow has nowhere to flow. The window carries no format set of its own, which is the part worth copying: it builds the frame's document with the same `make_doc` the canvas uses and writes it back through the same path `finish_edit` does, so what survives the round trip is exactly what the text model carries and nothing the publisher cannot emit was invented for it. It found one defect on the way, in section **J**'s *ticked* on-page editor — a paragraph typed on the end of a frame inherited the no-gap format of the one that used to be last, and published a missing blank line — a box correcting the *ticked* box beside it rather than its own description, the way item 14's missing `add=1` did.
5. ~~**C** — Linked pictures and the Resource Manager.~~ **Closed by JAN-652.** Additive, as the open entry asked: embedded stays the default, a linked asset is the same content-addressed entry holding a path, and no existing document converts. Six cases, listed on the box.
7. ~~**F** — Blog, forum, login, membership, mailing lists. *Open on three of five*: it is a server.~~ **Closed by JAN-700**, and it is the one box in this list that closed without anything being built. Jan's decision of 2026-12-15 was to stay static, so all five now name a provider, a route through the app, a case that drives it and the price: Bear Blog, Discourse, Cloudflare Access, Cloudflare Access or Memberstack, Buttondown. Two of those prices are not small and section **F** says so — Discourse is $100/month past its free tier and Memberstack is $29/month plus 4% from launch. The open box was never *"this cannot be done"*; it was *"a backend is a decision somebody could make"*, and this is the decision, written down with what it buys: free hosting anywhere, no account with us, no server to keep running.
10. ~~**C** — Position Image, Edit Properties, the fourth scaling mode and frame alignment.~~ **Closed by JAN-689**, and it closed section **M**'s two photo-bar stubs with it, which is what being the one box where the stub census and a parity gap were the same gap meant. The output side was the two CSS properties this line predicted — `object-fit:none` and `object-position` — and the work was the editor it predicted too: a pan tool on the canvas, in-frame zoom and rotate, and the Picture Frame properties dialog. That left a census of three, all of them the polygon editor's (item 6) — and item 2a built it, so the census is empty.
11. ~~**B** — a favicon in Site Properties.~~ **Closed by JAN-694.** It was the smallest open box in this document and the one thing a visitor sees on every tab of every site built here: a field in Settings ▸ Site, the asset copied out through the same `img()` as every other picture, and one `<link rel="icon">` in the head of **every** page. The case `os.path.isfile`s the thing the link points at, because a link naming a file that was never copied out is exactly as blank as no link at all and looks right in the source.
13. ~~**E** — street view on the map object.~~ **Closed by JAN-694**: a tick in the map's dialog and `layer=c` on the embed — the keyless embed's own panorama mode, so the one thing that made X8's map need an API key is still not needed here. Three separate Serif videos named it, which is why a one-parameter gap was a box at all.
14. ~~**F** — a product rather than a button: options, shipping, a second processor.~~ **Closed by JAN-692**, as one feature and not three: the object is a product with option pairs, postage, a handling charge, a quantity and a digital-goods flag, published under PayPal's own parameter names, and Stripe Payment Links and Square checkout links as the second and third targets. The two link processors are deliberately *not* sent a price or a postage charge of ours — neither reads one, and a figure a processor ignores is t473 again. It also found a defect in the ticked box above it: Add to Cart published `cmd=_cart` with no `add=1`, which is PayPal's instruction to show the cart rather than put the item in it.
15. ~~**I** — a form field is a label with no type: no dropdown, no date, no required, no file upload.~~ **Closed by JAN-691.** Eleven types and a `required` tick, set in a real field editor — which was the work, as this line said it would be. The output was the easy half; the half worth the care was that **only two of the three submission routes can carry a file**, so `mailto:` now publishes an upload field switched off with a line saying why, rather than taking the field and dropping it. t724's styled upload button was the last ten minutes. A field left on **Automatic** is still stored as a plain string and still guessed from its label, so no site built before this changes shape (§4e, t724).
16. ~~**L** — clean URLs without the `.html`.~~ **Closed by JAN-690** (§4h, t1219), and deliberately not before it: switching an indexed site to `/about` orphans a file on the server for every page at once, which is item 17's defect, so this half rode with that one rather than shipping the bug before the fix.
17. ~~**L** — deleting a page on the server, and pruning what the site no longer has.~~ **Closed by JAN-690** (§4h, t1179) — this was *the one with a correctness argument rather than a convenience one*, and it is a manifest and a diff rather than a sweep, shown rather than acted on, because the way to get this wrong is to delete somebody's files.
19. ~~**O** — the News Feed keeps entries whose date has passed.~~ **Closed by JAN-694**: *hide entries dated before today*, off by default, a filter over the sort that was already the hard half. Today itself stays and undated entries stay, and `news.json` and the RSS get the same filter (§4e, t848).

**From JAN-619's pass, unchanged:**

3. **B** — Backing up your site to web / Maintain Web Site. *Declined*: Serif's FTP account, and a file manager's job.
6. **D** — Hotspots. ~~*Open*: waiting on a polygon editor, which **M**'s three rail stubs all wait on too.~~ **Closed by JAN-653** — see 2a. What is left open under this heading is the WebPlus importer's own hotspots, which arrive as their bounding rectangle.
8. **G** — Facebook, Twitter and Google +1 widgets. *Declined*: one is shut down, two are visitor profiling, and the purpose is met by the Open Graph line.
9. **L** — Publishing to WebPlus.net. *Declined*: the destination does not exist.

**New, from the captions:**

12. ~~**D** — a target window per link, and anchors on the navigation bar.~~ **Closed by JAN-693**, which was both of them plus §4g's drop-down running off the right edge, because all three are the nav-and-links corner of the app. Two boxes and two cases in section **D**; the third is a one-rule CSS fix with a browser screenshot and deliberately no case, for the reason the §4g row gives.

**New, from the forum:**

18. **L** — `<meta name="keywords">`. *Declined*: dead since 2009, and the focus keyword that does exist is a different thing. The tooltip that overpromised by a word was corrected on JAN-694.

**Not boxed here, and why:** cross-cutting items **X-3** (defaults that do not
persist) and **X-5** (crash recovery on next launch) are suite-wide mechanisms
reported in all five Serif apps, not WEBcreator features; and §4g's drop-down
running off the right edge is a CSS fix on the last nav item that `offscreen`
cannot witness, for the same reason no line in this document claims anything
about where a window lands — **done on JAN-693**, evidenced by a browser
screenshot on that card and by no case at all.
