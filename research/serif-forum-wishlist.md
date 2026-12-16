# User wishlist and defect register — Alfred's Serif Users' Forums

**Source:** <https://punster.me/serif/> — "Alfred's Serif Users' Forums", an independent
forum for the Serif software community (PunBB, no registration required to read).

**Method.** Full crawl of the nine product/technical forums on 2026-12-15:
PagePlus (145 topics), WebPlus (123), MoviePlus (46), PhotoPlus (23), Fonts (19),
DaisyTrail/CraftArtist (18), DrawPlus (13), ImpactPlus/3DPlus (2), Print Media (1).
**390 topics, 3,593 posts, 1.57 M characters** — every topic on every page of every
one of those forums, not a sample.

Crawler and cached HTML: `~/.local/share/paperclip-tools/serif-forum/`
(`crawl.py`, `forum-corpus.json`, `raw/`). Re-runnable; the cache makes it resumable.

Topic references below are `tNNN` = `https://punster.me/serif/viewtopic.php?id=NNN`.

> **Scope note.** This register records what *users of the original Serif apps*
> ask for and complain about. It is evidence of demand, not a build plan. Roughly
> 70 of the 390 topics are purely "where do I get the installer / my key is
> rejected" — those are not features, but they are the loudest signal in the whole
> corpus and item X-1 below is the conclusion drawn from them.

---

## X. Cross-cutting — applies to every app in the suite

These are the themes that recur in all nine forums. They are worth more than any
single feature below.

| # | Finding | Evidence | What it means for us |
| --- | --- | --- | --- |
| **X-1** | **Activation is the #1 cause of user pain.** Dead product keys, a retired activation server, a retired codec-unlock server, "serial used too many times", the folklore universal key `881887`. ~70 topics. | t593, t653, t657, t689, t854, t875, t879, t889, t1206, t1212, t404, t408, t712, t923, t154, t464, t660, t666, t738 | Our apps must install and run **offline, forever, with no key, no activation, no phone-home, no feature unlock**. This is the single clearest differentiator available to us and it costs nothing to honour. |
| **X-2** | **Users are locked out of decades of their own work.** `.ppp`, `.ppb`, `.wpp`, `.dpp`, `.mvp`, `.spp`, CraftArtist `.pack` digikits. People are begging strangers to convert files for them. | t431, t690, t510, t949, t886, t195, t129, t1030 | A **legacy-format importer** is the biggest acquisition lever in this corpus. Read-only import of `.ppp`/`.wpp`/`.dpp` would, on this evidence, move more users than any new tool. |
| **X-3** | **Defaults that do not persist.** Reported independently in all five main apps: default font, margins, quick-shape line colour, pen colour/width, frame anchoring, image text-wrap, print range, text-frame column count. | t1159, t452, t1216, t862, t504, t764, t181, t407, t515 | One suite-wide mechanism: *"make current settings the default"* that actually survives a restart, per tool, with a visible reset. Treat a default that silently reverts as a P1 bug. |
| **X-4** | **"Why is this greyed out?"** Users hit disabled controls with no explanation and assume the app is broken. | t1222, t240, t377, t116, t36 | Every disabled control gets a tooltip saying *why*. Cheap; removes a whole class of support traffic. |
| **X-5** | **Crash recovery is not findable.** Autosave is on, the app crashed, the user cannot find the file. | t582, t1211, t719, t879 | Recovery must be offered **on next launch**, not hidden in a temp path. |
| **X-6** | **Error reporting goes nowhere.** Serif's crash dialog "offers to notify Serif of a difficulty that it has no intention of receiving". | t225, t1211, t707 | Either a local, readable crash log the user can attach, or no dialog at all. Never a dead "send report" button. |
| **X-7** | **No per-tool documentation.** "I've tried right-clicking, the Manual and the Help tab, and looked on YouTube — I cannot find a tutorial on the Table Tool." | t410, t106, t697, t261, t1221 | Searchable in-app help keyed to the tool that is currently active. Our feature registers already exist; wire them to F1. |
| **X-8** | **No shell thumbnails for native documents.** | t940 | Ship a thumbnailer for each native format. |
| **X-9** | **Stability under real workloads.** Long books, 1,000+ footnotes, 10,000-image catalogues, 30-minute renders, 5,000-page sites. Users' projects are *big*. | t213, t632, t853, t403, t859, t1203 | Performance targets should be set from these numbers, not from toy documents. |

---

## 1. PAGEdesigner / pagecreator — from the PagePlus forum (145 topics)

PagePlus is the app this community loves most and refuses to leave. "Still head and
shoulders above others I have used" (t1188). The requests are therefore detailed and
specific.

### 1a. Genuinely missing features (confirmed absent in all Serif versions)

| Want | Evidence | Note |
| --- | --- | --- |
| **Column rule lines** between the columns of a text frame | t456 | A regular answered flatly: *"That is not possible in any version."* Users draw them by hand. |
| **Insert Caption** — auto "Figure N" + description, numbered and placed under the image | t870 | Asked for after seeing it in Word. |
| **Path text with an independent bottom arc** — top and bottom text on one circle, both reading upright | t470, and DrawPlus t725 | The Serif workaround is two circles of different radii, which puts the two texts in different annuli. A real, visible quality win. |
| **Complex signature pagination** and **automatic creep allowance** for booklets | t1200, t1088 | User's own words: *"not even InDesign offers it"* — they had to use a third-party web tool. Strong differentiator for the bookbinding/parish-magazine audience, which is a big slice of this forum. |
| **Colour-to-transparency** — click a colour in a bitmap and knock it out | t720 | Currently only whole-object opacity. |
| **Vignette** on a placed image | t422 | |
| **Vertical / stacked text** | t869 | *"There is no option for Vertical Words."* |
| **Roman numerals** for front matter, and page numbering that can restart at an arbitrary page | t1201, t1175, t1220, t223, t426 | Five separate topics about page numbering. Our numbering model should support sections with independent formats. |
| **Open a PDF into separate objects/layers** so individual items can be locked or hidden | t930 | *"There is no way you can alter the way PDFs are opened in PagePlus."* Everything lands in one flat layer. |
| **ICC/ICM printer profile** selection in the print dialog, and CMYK soft-proof / gamut warning | t613, t790 | t790 is a published author whose book covers print measurably darker than screen. This is a real, costly defect for anyone selling print. |
| **Mail merge from CSV/XLSX directly**, with no column-count limit, and **merged images into picture frames** | t362, t380 | Users currently rename `.csv` to `.sdb` to get round a 32-bit reader limit. |
| **Embedded video in exported PDF, with transport controls** | t591 | Controls were requested in the dialog and did not appear in the output. |
| **PDF forms with a working submit target** | t401, t697 | The original relied on a Serif web gateway that no longer exists. Ours should submit to mailto/SMTP/any URL. |
| **Serial/variable numbering in N-up output** (numbered raffle tickets) | t50 | |
| **Footnotes, endnotes, and a story-editor (WritePlus) equivalent** | t225, t213 | A long-form user states that Affinity Publisher *"has still failed to produce a solution for footnotes/endnotes and cannot match the convenience of PagePlus's WritePlus"* — their words, not a verified claim about Affinity's current build. One user has run 1,000+ real footnotes through a single project. **Highest-leverage single feature in this document.** |
| **A book facility** — multi-file book, per-chapter documents, shared TOC and index, gutter/mirrored margins | t989, t974, t383, t512, t876 | *"One main gripe was the lack of a 'Book' facility"* — in t512 the same user says Affinity has since added one, so this is table stakes rather than a differentiator; the differentiator is what sits on top of it (§1a signature pagination and creep). |

### 1b. Features that exist but are broken or unusable (do not reproduce these)

| Problem | Evidence |
| --- | --- |
| **Table of Contents** — six topics. Will not collect headings from other pages, loses custom styles on regenerate, ignores Heading 1 on master pages, produces inconsistent line lengths, sometimes stops generating entirely. | t193, t261, t364, t679, t884, t974 |
| **Indexing** — `Sort By`, `Sub Entry` and `Cross Reference` fields exist with no explanation; index marks allegedly require WritePlus but BookPlus generates them anyway, and misses ~15 % of identically-styled entries. | t1221, t432 |
| **Table tool** — cells grow when you type and break alignment with a neighbouring table; rows go unequal while resizing columns; no column number formatting (leading zeros, stripping trailing digits); cut/paste erases cell border colour with no way to restore. | t379, t581, t410, t580 |
| **Asset browser / Asset Manager** — you can tag assets and search them, but there is **no way to get a search result onto the page**. *"What is the point of being able to search tags if you cannot easily use graphics?"* Assets also show wrong or placeholder thumbnails and paste as "Clipboard". | t809, t880, t742, t415 |
| **MyDesigns is not portable** between machines — `.ppack` stores machine-local paths. | t814 |
| **Aspect lock cannot be released** in the Transform tab — changing width changes height, so exact-size shapes are impossible. | t1228, t399 |
| **Z-order sticks** — boxes jump to front and then ignore Send Backward / Send to Back permanently. | t912 |
| **N-up "Fill Last Page" does nothing.** | t916 |
| **Partial label sheets** cannot be printed — only whole sheets. | t575 |
| **Find & Replace** paragraph-mark regex `^.` does not match paragraph marks. | t1180 |
| **Unsupported-character warning with no locator** — the app says the document contains characters not in their font but will not tell you where. Same bug in WebPlus (t403, on a 5,000-page site). | t987, t403 |
| **New text frame inherits the line colour as text colour**, and renders bold. | t413 |
| **Bullets apply to only the first line** of a multi-line selection. | t454 |
| **Overtype mode is undiscoverable** — two separate users believed the app was eating their text. | t503, t627 |
| **Startup assistant hangs**, 50 % of launches. | t1230 |
| **Dropping a second PDF onto a new page destroys the first page's content.** | t871 |
| **Guides and margins disappear** and `Guide Lines` greys out, recoverable only page-by-page. | t377, t524, t468 |
| **Calendar event files are not editable.** | t359 |
| **Font size list jumps 72 → 120** with no free entry. | t807 |
| **Mesh warp has no numeric angle entry** — the user's workaround is to draw a reference line and eyeball it. | t545 |
| **Return/tab distance not adjustable.** | t907 |
| **Cannot group/lock several frames to move as one.** | t624 |
| **Cannot insert a range of pages from another document as a block** — only one page at a time via copy/paste-in-place. | t266 |
| **Chart tool is effectively undocumented.** | t106 |
| **Graph-paper / grid background guides** — user knows they exist, cannot find them. | t1187 |

---

## 2. GRAPHICartist / draw / drawartist — from the DrawPlus forum (13 topics)

Low traffic, but every topic is a concrete request.

| Want / problem | Evidence |
| --- | --- |
| **Align text to a path by cap-height, not baseline** — a circular logo's lower text folds inward and sits in a different annulus from the upper text. The user describes the two-circle workaround as *"artistically displeasing"*. | t725 |
| **Fit/snap an imported image to the page format**, and **lock import dimensions for a project** so every subsequent image lands at the same size. | t1085 |
| **Print range "Current Page" must survive in a saved print profile** — it reverts to "Entire Drawing" every time. Greetings-card users print one side at a time. | t515 |
| **Non-paper canvas presets** (16:9 video frame) so a video still imports without white bars. | t1020 |
| **PDF export with crop/registration marks** for print-on-print work. | t1050 |
| **Tools silently greyed out** in both DrawPlus and PagePlus with no explanation. | t1222 |
| **Artistic text crashes on curved button text** on modern Windows — a forum regular could not reproduce a working recipe. | t725, t212 |

---

## 3. PAINTcanvas — from the PhotoPlus forum (23 topics)

| Want / problem | Evidence |
| --- | --- |
| **Auto-colourise a black-and-white photo** | t1224 — *"it doesn't have an autocolourise option."* |
| **Configurable brush/eraser cursor** — colour and ring thickness. On busy images users cannot see where the eraser is. | t507 |
| **Text tool defaults** — set font, size, colour, weight once, before typing, instead of fixing four properties on each of twenty titles. | t407 |
| **Extend the canvas and fill** — add a person who was cropped off the edge of a group photo. | t630 |
| **Print/compose two images on one sheet** (contact sheet / print layout). | t453 |
| **Layer masks must survive export** — mask renders on screen and in PDF, but only half-applies in exported JPG. | t272 |
| **Grid line weights** — sub-division lines render faint and cannot be made uniformly bold. | t1183 |
| **"Paste into" a PNG mask / creative shape** — users have libraries of these from Photoshop tutorials. | t242 |
| **Sphere / 3D montage** effect. | t655 |
| **One-touch Photo Fix / Photo Adjust** — the two features users name as the reason they stay. | t1186 |
| **Clone tool alt-click workflow**; **brush tools failing or crashing** and failing to write brush tips to AppData. | t811, t707, t447 |
| **Batch processing** fails with "The parameter is incorrect" on scanner output until each file is re-saved. | t861 |
| **A real photo organiser** — PhotoStack/AlbumPlus analogue: IPTC tag tree that is portable between machines, tag search, thumbnail results, and 10,000+ images per album without dying. Also: it must actually exit (25 % CPU after close). | t699, t269, t859 |

---

## 4. WEBcreator — from the WebPlus forum (123 topics)

The richest and most urgent seam. WebPlus users are not asking for polish; the web
moved and the app did not. Eight clusters, in order of topic count.

### 4a. Responsive / mobile — the #1 theme (6+ topics)
There is no responsive layout. Users hand-build a second site at 375 px and upload
`m.index.html` alongside `index.html`; text overflows and gets clipped on phones;
page size is fixed and cannot be made fluid; there is no hamburger menu.
→ t849, t445, t1128, t391, t695, t1141, t387
**Requirement:** one source document → responsive output, with breakpoints, fluid
frames, and a built-in collapsing nav. A user was told by a web designer that
"95 % of web traffic is on mobiles"; that is the standard we are judged against.

### 4b. Publishing / FTP — the largest single cluster (~12 topics)
`FTP has been disabled, use SFTP instead`; `550 SSL/TLS required on the control
channel`; "the remote folder public_html does not exist"; "error opening remote file
index.html for writing"; a **ten-minute hang** at the "remote manifest update" stage;
the saved password is silently discarded every session. One user's fix was to install
Bitvise as an FTP-to-SFTP bridge (t727) — that thread is the community's workaround
for a dead publisher.
→ t892, t1014, t882, t866, t390, t397, t462, t648, t424, t238, t1226, t727, t195, t222, t553
**Requirement:** modern SFTP/FTPS with current TLS, saved credentials that stick, a
fast incremental manifest, resumable uploads, and error messages that name the cause.

### 4c. Direct HTML and `<head>` access (6 topics)
Only "editable" fragments of the page HTML can be edited; the HTML editor's
cut/copy/paste are greyed out; the Page Properties *Description* box **does not emit
a `<meta name="description">` tag at all** (confirmed by inspecting output — Google
then shows the site description on every page); there is no way to inject a cookie
banner, analytics, or arbitrary head markup; and a Google verification tag, once
inserted, cannot be removed.
→ t1017, t823, t837, t878, t1173, t713, t239
**Requirement:** full source view and edit, per-page `<head>` fields that are
actually emitted, and a site-wide snippet injector.

### 4d. Media (10 topics)
- `webm` / `webp` import fails (t671) — the format strings are in the app but the import path does not work.
- Audio player can only **link** to a local file, never **embed** to the server; no MP3/OGG fallback; no player skinning (t750, t342, t394, t427).
- The YouTube widget is broken; the community's fix is a manual `document frame` → `youtube.com/embed/ID` (t950, t425).
- Embedded videos "keep disappearing" per-browser (t257, t1018, t874 playlist returns 404).
- No autoplay control on embeds (t711).
- **Video as a master-page background** — 32 posts, the most-discussed single request in the forum (t716).
- Animated GIFs are referenced, not embedded — delete the local file and the web page loses the image (t1027).
- Flash galleries are dead with no migration path (t1025).

### 4e. Forms, commerce, dynamic content (7 topics)
- Secure contact form with no first-party gateway left alive; needs SMTP or own-PHP submission (t1053, t605).
- Styled file-upload button (t724).
- A store: PayPal / Stripe / Square, downloadable goods (t1127). The existing e-commerce handling charge **cannot be changed** — edited to £3, still charges £2 (t473).
- Date-aware event lists that auto-expire past events (t848) — the user's current method is to delete and re-stack by hand.
- Auto-updating index/link page (t274), a blog (t888), a comments thread (t970).

### 4f. Text, typography, accessibility (7 topics)
- Superscripts add leading above the line and half the digits are missing from the symbol table (t1091, 21 posts).
- H1–H6 heading styles cannot be found or configured; users resize body text instead (t1172).
- The Paragraph Styles toolbar vanished and cannot be restored from the Toolbar menu (t646).
- Default font not settable (t514).
- Text no longer flows between linked frames in HTML output (t1022).
- **Tables publish as images, so their text is not selectable and not readable by accessibility software** (t822) — an accessibility defect, not a cosmetic one.
- Added dictionary words are ignored by the spell checker (t517).
- HTML output does not match the on-screen layout; ragged right margins are fixed by hand-substituting words (t979).

### 4g. Performance and robustness (8 topics)
- Editor "incredibly slow — I mean REALLY slow" on an ordinary site; stalls and freezes while editing pages that merely *link* to YouTube (t1203, t497).
- **Deleting one redundant page wipes the Home page's content** (t1227) — data loss.
- Phantom duplicate image objects that exist in the browser but not in the editor and cannot be selected or deleted (t832).
- CSS show/hide popup actions stopped working (t1142, t1193 — 18 posts).
- Corrupt project files with no repair path and no recovery (t129, t412).
- Site Checker takes "an eternity" on 5,000 pages and reports nothing (t403).
- Nav submenu reordering previews correctly but does not change on incremental upload (t721); dropdown children run off the right edge (t858); "there was an error generating the navbar" appears as the Google search result text (t495).

### 4h. Round-tripping and hosting hygiene (5 topics)
- **Download a live site back into the editor.** Users remember this working; the answer is that HTML and scripts cannot be converted back into design elements (t465, t425).
- **Publish clean URLs** without the `.html` suffix (t1219).
- Delete a page **on the server**, not just locally, with site-map and manifest kept consistent (t1179).
- Target a specific PHP version — hosts are forcing 8.2 (t396).
- HTTPS/SSL as a first-class concern: visitors are being warned the site is unsafe (t252, t366, t428).

---

## 5. MOVIEeditor — from the MoviePlus forum (46 topics)

| Want / problem | Evidence | Note |
| --- | --- | --- |
| **Codecs must ship free and built-in.** H.264, AAC, MP4, MTS, MOV and AVI are all gated behind a feature-unlock server that no longer exists. Users with valid licences cannot import footage from their own phones. | t154, t374, t464, t660, t666, t738, t429, t532 | **The single biggest MoviePlus finding.** t429 catalogues exactly which exports survive out of the box (MOV, WMV, WMA, WAV) and which do not (MP4, MPG, AVI). Ship an ffmpeg-backed pipeline and never gate a format. **Done — JAN-685, and proved end to end; see the note at the foot of this file.** |
| **Type a duration** to extend a still/photo clip instead of dragging for minutes | t416 | *"there has got to be a quicker way"* |
| **Keyframe colour** — cycle a still through the spectrum. The chroma control line is locked where opacity is not; Windows Movie Maker could do this. | t1019 | |
| **Deleting a title preset from the gallery crashes the project** — a bug Serif acknowledged and shipped anyway. | t388 | Known-unfixed; must not be reproduced. |
| **Re-link video and audio** after unlinking (found eventually, by chance) | t618 | Discoverability. |
| **Collect/consolidate project media** into one folder for transfer, with relink-on-move | t611 | Current symptom is the "can't locate xyz.mp4" dialog. |
| **Memory fault on final render** of a 30-minute project, even after pre-rendering and splitting it in half | t853 | Long-render robustness / chunked export. |
| **Timeline desync** — after moving clips between tracks the playhead jumps to ~35 min and the audio comes from the wrong point | t346 | Serious correctness bug. |
| **DVD/VCD authoring with a menu designer**, and no false "no writing device present" | t525, t782 | Discs still matter to this audience. |
| **Save/restore workspace layout, and undo "restore defaults"** | t843 | User lost a years-old layout to one misclick. |
| **Gallery contents randomly missing and returning** between sessions | t782 | |
| **De-flicker filter** for telecined 8 mm / Super 8 transfers | t1005 | |
| **Face tracking + pixelation (redaction)** for CCTV subject-access requests | t665 | Asked for; no tool in the suite. Also a plausible PAINTcanvas/MOVIEeditor shared feature. |
| **Text-to-speech** | t169 | Users leave for Clipchamp to get it. |
| **Stabilisation is loved but crashes under heavy use** — users copy the project mid-edit as a precaution | t42 | *"it's the only real complaint I have about the program."* |

---

## 6. DIGITALartist — from the DaisyTrail / CraftArtist forum (18 topics)

An actively grieving, underserved audience: there is a live *"Campaign to bring back
CraftArtist and Digikits"* (t1013). Nothing on the market replaced it.

| Want / problem | Evidence | Note |
| --- | --- | --- |
| **Drop a transparent PNG into the punch well and it becomes a vector shape**, then boolean punch / punch-through into an image **without converting the target to curves** | t93 | The user calls it *"Pure Magic"* and explicitly wants it in a modern app. A genuine differentiator — Affinity Designer cannot do it this way. |
| **Digikit (`.pack`) import and keyword search across kits** — one user has 269 kits; the search returns nothing for most keywords | t1026, t405, t467, t991 | Also: a community project to build a digikit archive is already under way. |
| **Reposition and fine-tune a picture inside a frame** — double-clicking selects the frame, never the image | t557 | Same class as PAGEdesigner's picture-frame handling. |
| **Build your own frames** from transparent PNGs | t561 | A user offered to write the tutorial. |
| **Stability** — crashes on adding text, crashes entering photo lab, hangs on the splash screen, and crashes ~5 minutes in unless Wi-Fi is disabled | t789, t83, t877, t204, t886, t949 | Two users independently traced the crash to the network: one found it stops entirely with Wi-Fi off (t877), another that CA will not open while connected (t204), and a third observed that the DaisyTrail links in the app's panel now resolve to Affinity's site (t877). Their conclusion — a dead online check crashing a paid offline app — is X-1 again. |
| **Clip-art sourcing** — whimsical, commercially licensable embellishments | t991 | Content, not code, but it is what the audience asks for. |

---

## 7. Fonts forum (19 topics) — typography requirements

Mostly link-sharing, but three usable requirements:

- **Variable font support** and **colour fonts** (`COLR`/`CPAL`) — both discussed as things users now expect (t668, t678, t262).
- **OpenType many-to-many substitution and localisation** — a worked feature proposal, 15 posts (t748).
- **Font style linking is broken**: Tahoma Italic renders wrong glyphs in PagePlus X8 and X9 while Bold Italic is fine, and the same font is correct in Word and Notepad (t417). A font-matching defect to test against.
- A user-visible **font browser/viewer** inside the app is wanted; people are buying MainType for it (t137, t248, t955).

---

## Suggested priority

Ranked by *(users affected) × (nothing else solves it)*, not by effort.

1. **Footnotes/endnotes + story editor** in PAGEdesigner (§1a) — the stated reason long-form users will not migrate off PagePlus.
2. **WEBcreator responsive output** (§4a) and **modern SFTP/FTPS publishing** (§4b) — together they are ~18 topics and they are why WebPlus is dying in public.
3. **MOVIEeditor free codecs** (§5) — removes the single largest barrier for that app's users at the cost of an ffmpeg dependency we almost certainly already have.
4. **Legacy format import** (X-2) — the acquisition lever.
5. **No activation, ever** (X-1) — free, and it is the promise this entire audience is listening for.
6. **Defaults that persist** (X-3) — small, suite-wide, and it closes a complaint logged in every single app.
7. **PAGEdesigner book facility**: multi-file book, shared TOC and index, mirrored margins, complex signature pagination and creep (§1a) — owns the parish-magazine and self-publishing audience outright.
8. **CraftArtist's PNG-to-vector punch** in DIGITALartist (§6) — a differentiator nobody else offers, for an audience actively campaigning for it.

---

*Compiled 2026-12-15 by Staff Manager for JAN-674. Corpus and crawler are preserved
at `~/.local/share/paperclip-tools/serif-forum/` so any claim here can be re-checked
against the source post.*

---

## Decisions taken — Jan, JAN-674, 2026-12-15

Jan was asked three questions off this register and answered all three. His answers
overruled two of my three recommendations; both are recorded as he gave them.

| question | my recommendation | **Jan's answer** |
| --- | --- | --- |
| when the register becomes cards | open the top 3 now | **open the top 3 now** |
| legacy file import in scope? | read-only, one format at a time | **yes — full read/write round-trip** |
| raise DIGITALartist? | keep it where it is | **raise it — the PNG-to-vector punch first** |

### The cards that exist as a result

| card | register | status |
| --- | --- | --- |
| **JAN-683** | §1a — PAGEdesigner footnotes, endnotes, Story Editor | `todo`, high |
| **JAN-684** | §4a — WEBcreator responsive output | `todo`, high |
| **JAN-678** | §4b — WEBcreator SFTP publish (the transport half of priority 2) | `todo`, high |
| **JAN-685** | §5 — MOVIEeditor free codecs | `todo`, high |
| **JAN-686** | §6 — DIGITALartist / DRAW punch, *raised by Jan* | `todo`, high |
| **JAN-687** | §X-2 — legacy format round-trip, **scope approved, work held** | `backlog` |

Everything else in this register is deliberately unconverted. "Hold the rest" was Jan's
instruction; ~150 cards would bury JAN-220.

### Corrections found while shaping those cards

The register is evidence about *Serif's* apps. Four of its priority rows turned out to be
partly or wholly answered in **ours** already, which changes the work from *build* to
*measure and prove*. Measured 2026-12-15:

- **§5 free codecs — largely already won.** `apps/movie/movie.py` is ffmpeg-backed
  (58 references, `libx264`, `aac`, 9 × `ffprobe`) and imports mp4/mov/avi/mkv/webm/wmv/
  m4v/mpg/mpeg/flv/3gp with **no gate, unlock or licence check anywhere**. One real gap
  remains and it is the camcorder complaint exactly: `VIDEO_EXT` (`:2093`) has no `.mts`,
  `.m2ts` or `.ts`, so an AVCHD folder shows as empty.
- **§4a responsive — the machinery exists and is opt-in.** `site['responsive']`
  (`webcreator.py:7328`, set at `:10494`/`:17713`), a mobile override pass at `:7323`, a
  per-object flag at `:6708`, and a real collapsing burger nav at `:5330`. What has never
  been done is *measuring what a responsive publish actually produces*.
- **§14.5 Story Editor — specified, zero lines.** PAGEdesigner's `spec/ui-spec.json` §14.5
  carries the whole window (phase P3, Edit ▸ Edit Story) and `app/src/` contains no
  implementation. The same class of finding as Smart Sizing (JAN-621). Footnotes, by
  contrast, are absent from both spec and source.
- **§X-2 legacy import — the read side is ~8,000 lines old.**
  `assets/serif-reader/serif/` already reads `.ppp`/`.ppb`/`.ppx` (1,420 lines),
  `.wpp` (857 + 1,147 of web objects), `.spp` (922), `.mvp` (831), the OLE2 container
  (747) and `.smf` metafiles (328); `identify.py:325` already *recognises* `.dpp`/`.dpa`
  without parsing them. So "full round-trip" is a smaller ask than it sounded: the gaps
  are `.dpp`, CraftArtist `.pack`, and the write direction.

---

## §5 row 1, closed and measured — JAN-685, 2026-12-15

The correction above was right: the pipeline was already ffmpeg-backed and ungated. What
was missing was the camcorder half and the proof. Both are now done.

**The promise, now stated where users read it** — on the app page, in the feature
register and in the manual's *Bringing in Media* chapter:

> **Every format works out of the box — no key, no unlock, no activation, ever.**

**What changed in the app** (`apps/movie/movie.py`):

- `.mts`, `.m2ts` and `.ts` added — AVCHD, what every Sony/Panasonic/Canon camcorder
  writes. They decoded before; the Import dialog simply never listed them, so a folder
  of `.MTS` files looked empty.
- The three file-dialog filters are now **derived** from the extension tuples rather
  than hand-typed beside them. They had already drifted: `.flv`, `.3gp`, `.tif`,
  `.tiff` and `.wma` all opened by path and were invisible in Import media.
- **AVI and MPG export presets added.** t429 names MP4, MPG and AVI as exactly the
  exports the original could not do, and only MP4 was offered here.
- A second, accurate seek when the cheap one grabs no frame. MPEG-TS carries no index,
  so ffmpeg's pre-input `-ss` seeks by byte estimate and lands past the last keyframe —
  measured on a 6 s AVCHD sample, **no frame at all from 5.5 s onward**, which is a
  black preview whenever you scrub near the end of camcorder footage.

**Proof.** All eight formats were driven through the real window offscreen — import,
onto the timeline, four scrub positions, export, and the result decoded in full. Every
one passed; the table is on JAN-685. `apps/movie/test_formats.py` (16 tests) holds the
extension set, the dialog filters, the export presets and the absence of any licence,
unlock, activation or network call in `movie.py`.

**One thing deliberately not done:** t429 says WMV and WMA *export* survived in the
original. They are importable here and there is no WMV export preset. Out of scope for
this card, which named MP4/MPG/AVI; worth a line in the register rather than a silent gap.
