#!/usr/bin/env python3
"""Structured, per-app feature catalogues for the full feature-list pages.

Each entry maps an app key (matching APPS_META / HUB_META in build-site.py) to an
ordered dict of category -> list of plain-text feature strings. These are sourced
from the apps' real menus/tools/panels and the gap-analysis/spec documents — every
item is meant to correspond to a feature that actually exists in the app. HTML
entities (&amp; etc.) are allowed in the strings; build-site.py emits them raw.

Keep this honest: if a feature is removed from an app, remove it here too.

`FEATURES` is the **Python** build of each app — the build every app page's
install block installs. Where a C++/Qt rebuild has taken an app's plain menu
name over from that build, the rebuild's own catalogue is `NATIVE_FEATURES` at
the foot of this file and the feature page lists both; the comment there says
why both and not one.
"""

FEATURES = {
    "webcreator": {
        "Pages & layout": [
            "Free-form drag-and-drop page layout",
            "Master pages for shared headers, menus and footers",
            "Index / sitemap page auto-generated from the page tree",
            "Rulers, grid, snap-to-grid and crosshair guides",
            "Page properties with per-page master assignment",
            "Move repeated objects to a master page",
            "Bottom-anchored (footer) objects that keep their distance from the page edge",
            "89 WebPlus-style design templates with mobile-width variants",
            "Startup Assistant for new sites and template picking",
            "Colour-scheme picker (138 schemes) that recolours a template's roles",
        ],
        "Objects & tools": [
            "Pointer, Hand and Zoom tools",
            "Rectangle, Ellipse and Line tools (lines with arrowheads)",
            "20 QuickShapes (star, arrow, heart, speech bubble, cloud, chevron, etc.)",
            "Panel container object that wraps child objects in a div",
            "Tables with editable cells",
            "Navigation bars that auto-list pages with drop-down submenus",
            "Buttons with hyperlinks",
            "Contact forms and pop-up forms (Netlify / Formspree / email)",
            "Search box (Google / Bing / DuckDuckGo site search)",
            "Share buttons and HTML-fragment object",
            "Accordion (FAQs), Feature Tabs, Text Rotator, Skills Chart",
            "News Feed, News Ticker, Slider / Carousel, Portfolio Grid",
            "Before / After comparison, Page Flip, 360&deg; viewer, Image Zoom",
            "Lightbox image, Lightbox gallery and Photo Gallery",
            "PayPal Buy Now / Add to Cart / Donate, Stripe Payment Links, Square",
            "Product options, postage, handling charge, quantity, digital goods",
            "Visitor / hit counter and Back-to-Top button",
            "Hyperlinks, object anchors and in-page link targets",
            "Rollover and pop-up (two-state hover) graphics",
            "Scroll-into-view animations (fade-in, fade-up, etc.)",
            "Group / ungroup, lock / unlock, z-order arrange",
            "Align edges/centres and Space-Evenly (distribute) horizontally and vertically",
        ],
        "Text & typography": [
            "Artistic text and resizable creative text frames",
            "Bold, italic, underline; alignment and justify",
            "Bulleted and numbered lists (disc, circle, square, roman, alpha)",
            "Character studio tab (font, size, colour, tracking, baseline shift)",
            "Paragraph studio tab (line spacing, space before/after, indents)",
            "Drop caps",
            "Writing window: one frame's text in a resizable window, for long pages",
            "Grouped font chooser with bundled web fonts",
            "Spell check (F7)",
            "Import text from .txt, .html or Markdown files",
            "Contact-detail text fields pulled from Site Properties",
        ],
        "Colour, fills & effects": [
            "Solid, gradient or no fill per object",
            "Multi-stop linear and radial gradients",
            "Transparency / opacity and transparency gradients",
            "Line styles: width, solid/dashed/dotted, corner radius",
            "Drop shadow and outer glow filter effects",
            "Reflection, feather (soft edge) and bevel / emboss effects",
            "Swatches palette panel",
        ],
        "Studios & panels": [
            "Site panel (page tree and masters)",
            "Swatches, Colour, Line, Transparency and Transform panels",
            "Layers panel",
            "Fonts panel with filterable font groups",
            "Assets panel (left flyout)",
            "Character, Paragraph, Align and Styles studio tabs",
            "Task Monitor panel (broken links, missing alt text, oversized images)",
            "Adaptive studio tab labels and auto-hide panels for small screens",
        ],
        "Pictures & media": [
            "Picture frames with file or AI-generated images",
            "AI image generation (Pollinations free / OpenAI / Stability)",
            "Picture from Library",
            "Crop picture (rectangular crop with feather)",
            "In-app Cutout Studio to knock out a picture's background",
            "Picture adjustments: auto-contrast, greyscale, sepia, invert, brighten/darken, contrast, saturation, sharpen, blur",
            "YouTube, Vimeo and HTML5 video players, plus background video",
            "Audio player / playlist",
            "Interactive Google Map (no API key)",
            "Image watermarking (text or logo) applied on publish",
        ],
        "Publishing & SEO": [
            "Preview in-app as desktop, tablet or phone",
            "Preview the page or whole site in the browser",
            "Publish to a local folder (disk)",
            "Publish by FTP / FTPS",
            "Publish to Netlify (CLI) and link a Netlify site",
            "Publish to GitHub (Pages)",
            "Per-page SEO (title, description, focus keyword, social preview)",
            "Site-wide SEO and auto-generate SEO",
            "Check Links dialog",
            "Cookie-consent banner",
            "GA4 analytics and custom &lt;head&gt; code injection",
            "Site-wide custom CSS and per-object HTML id / class / CSS / attributes",
            "Password-protected pages (client-side SHA-256 gate)",
            "Embeddable @font-face font publishing",
        ],
        "Export & file formats": [
            "Export page or selection as a picture (PNG, JPEG, TIFF, BMP, WebP)",
            "Publishes plain static HTML / CSS / JS you can upload anywhere",
            "Self-contained .webc project files (assets embedded as data URIs)",
            "Open Serif WebPlus .wpp sites as editable sites, including the theme backgrounds "
            "WebPlus installed with itself and the publication only names",
            "Import an existing website folder",
        ],
    },

    "paint": {
        "Layers & masks": [
            "Raster, text, fill and adjustment layers with groups and reorder",
            "23 blend modes (normal, multiply, screen, overlay, linear-burn, vivid-light, pin-light, hue, saturation, colour, luminosity, …)",
            "Per-layer opacity and visibility; duplicate and merge-down",
            "11 non-destructive adjustment layers (Levels, Curves, Brightness/Contrast, Hue/Sat, Colour Balance, Channel Mixer, Gradient Map, Selective Colour, Black &amp; White, Threshold, Posterize)",
            "Layer masks: add white, add from selection, paintable, apply, delete, with thumbnail",
            "Fill layers: solid colour, gradient, pattern (checker)",
            "Blend Ranges (blend-if, this-layer / underlying-layer luminance)",
        ],
        "Paint & draw tools": [
            "Brush, eraser (with flood mode), line, rectangle, ellipse",
            "Flood fill and drag gradient fill",
            "Oil brush (wet natural-media paint) and smudge / palette-knife",
            "Text tool producing editable, re-rendered text layers",
            "Brush size, opacity, hardness and flow controls; Brush Tip preset panel",
            "Free Transform: scale, rotate (Shift=aspect), skew (Ctrl+edge)",
        ],
        "Retouch tools": [
            "Clone (Ctrl-click to set source)",
            "Heal / spot-heal blemish removal",
            "Red-eye removal",
            "Dodge (lighten) and Burn (darken)",
            "Sponge (local saturate / desaturate)",
            "Blur brush and Sharpen brush (paint-on, local)",
            "Smooth Skin portrait retouch dialog",
        ],
        "Selections": [
            "Rectangle and ellipse marquee",
            "Freehand lasso and polygon (click-vertex) select",
            "Magic wand (select by colour)",
            "Select All, Deselect, Invert",
            "Feather, Grow, Shrink; Crop to Selection",
            "Cutout tool and Smart Mask (scribble keep / remove, grabCut)",
        ],
        "Adjustments": [
            "Brightness/Contrast, Levels, Curves",
            "Hue/Saturation, Vibrance, Colour Balance, Colour Temperature",
            "Channel Mixer, Selective Colour, Gradient Map",
            "Threshold, Posterize, Shadow/Highlight",
            "Transfer Colour (match palette) and HSL Add/Subtract-Colour droppers",
            "Auto Contrast, Equalize, Greyscale, Invert, Sepia",
        ],
        "Filters & effects": [
            "Gaussian Blur, Unsharp Mask, Median/Despeckle",
            "Sharpen, Soften, Detail, Emboss, Find Edges, Contour",
            "Surface Blur, Add Noise, Defringe / Matting",
            "Filter Gallery (browse and stack with live preview)",
            "Photo FX: Film Look and Art Style",
            "2D layer effects: drop shadow, inner shadow, outer glow, inner glow, emboss, pillow emboss, colour fill, outline",
            "Classic effects: Bevel, Chrome, Glass, Gradient Glow, Motion Trail, Twirl, Depth of Field, Wood, Marble, Weave",
        ],
        "Studios & merges": [
            "PhotoFix Studio, Cutout Studio, Liquify (Warp) Studio",
            "Lens Correction Studio (distortion / CA / vignette / tilt)",
            "Lens Flare; Enlarge (smart upscale)",
            "Merge Photos to Panorama; Merge Photos to HDR",
            "Startup / Welcome assistant with recents and bundled guides",
        ],
        "Panels & colour": [
            "Dockable auto-hide / pinnable tabs: Colour, Tool Options, Adjustments",
            "Histogram tab (Luminosity / RGB / per-channel)",
            "Info tab reading cursor colour values and persistent samplers",
            "History (click to jump) and Navigator (thumbnail + zoom)",
            "Brush Tip presets and Character text panel (font, tracking, leading)",
            "Samples panel: category-grouped sticker stamps dropped as layers",
            "Foreground swatch with 16 preset chips and recent colours",
        ],
        "Image, export & formats": [
            "Resize, Canvas Size, Trim border, Straighten, Rotate / Flip",
            "Add Overlay, Place Texture, Add Frame / Edge from library",
            "Open from image Library; EXIF read",
            "Export to PNG, JPEG, WebP, GIF, BMP, TIFF",
            "Optimise / Reduce File Size (AVIF/WebP/JPEG/PNG, target-size or quality)",
            "Native layered project format .pcanvas",
        ],
    },

    "pagecreator": {
        "Pages & layout": [
            "Multi-page documents with native .pagc save format",
            "Multiple named master pages (A/B/C identifiers) with per-page assignment",
            "Insert Page dialog: position, master chooser, sub-page option",
            "Move Repeated Objects to Master Page",
            "Pages studio panel (tree view, master assignment, edit-on-master)",
            "Booklet / facing-page view and odd/even master assignment",
            "Page Number field with document-wide auto-numbering",
            "Table of Contents: insert and update (hyperlinked, auto-regenerated)",
            "Document Setup: A3/A4/A5/A6/Letter/Legal/custom size, orientation, margin guide",
            "Publication Intent (Print/PDF vs eBook/Web) and primary colour mode (RGB/CMYK)",
            "Rulers, grid, snap-to-grid, smart guides, crosshair, baseline grid + spacing",
            "Guides &amp; Columns dialog (column/row count, gutters, draggable ruler guides)",
            "Zoom controls (in/out, actual size, fit width, preset %), unit choice (px/cm/mm/in/pt)",
        ],
        "Text & frames": [
            "Artistic text and creative frame text tools",
            "Text frame columns (count + gutter) dialog",
            "Frame-to-frame text linking (link/unlink) with red overflow marker",
            "AutoFlow text — auto-creates continuation frames and pages on overflow",
            "AutoFit modes (none / shrink / fit / auto-frame)",
            "Text styles: Title, Heading 1-3, Body, Caption (Text Styles studio tab)",
            "Character dialog: letter spacing (tracking), word spacing, small caps",
            "Drop cap; lists &amp; bullets (disc/circle/square, decimal/alpha/roman)",
            "Bold, italic, underline; left/centre/right/justify alignment",
            "Text wrap inside frame bounds; adjustable padding",
            "Fill with placeholder (Lorem) text",
            "Check Spelling (downloadable dictionary, suggestions, add-to-dictionary)",
            "Find &amp; Replace across pages and masters (tag-safe, match-case)",
        ],
        "Objects & tools": [
            "Pointer, Hand and Zoom tools",
            "QuickShapes gallery — 24 shapes (stars, arrows, heart, speech bubble, ribbon, etc.)",
            "Rectangle, Ellipse and Line tools (line arrowheads: none/start/end/both)",
            "Picture frames; place picture from library",
            "Tables: Create Table dialog with 6 AutoFormat presets; editable cells; text-to-table",
            "Crop tools: dialog crop, square/irregular on-page crop, crop-to-shape, feather edge",
            "Non-destructive crop; convert shape to decorative picture frame; pan/zoom in frame",
            "Rotate handle; Group / Ungroup (Ctrl+G); Lock/Unlock",
            "Align (left/right/centre/top/bottom/middle, centre-on-page) studio tab",
            "Distribute — Space Evenly Across / Down",
            "Bring to Front / Forward / Back / Send to Back ordering",
            "Hyperlinks (page, web address, email, document); Ctrl+K",
            "Insert contact-details field",
        ],
        "Colour, fills & effects": [
            "Colour mixer with RGB, HSL and CMYK modes plus hex entry and spectrum bar",
            "Eyedropper to sample colour from the page",
            "Fill / Line / Text colour application modes",
            "Solid, linear and radial gradient fills; interactive Fill Tool (drag gradient path)",
            "Picture / texture fill (stretch or tile, texture library); remove picture fill",
            "Named spot colours stored with CMYK breakdown for print hand-off",
            "Swatches panel: standard palette + publication palette, add-to-palette",
            "Colour schemes: Schemes studio tab + dialog, live whole-publication re-colour",
            "Replace Colour across the whole publication",
            "Filter Effects: drop shadow, outer glow, reflection, feather, bevel/emboss",
            "Transparency: flat opacity slider, Transparency Gradient dialog, interactive Transparency Tool",
            "Line panel: width, dash style (solid/dashed/dotted), corner radius",
        ],
        "Studios & panels": [
            "Pages, Assets, Swatches, Colour, Line, Transparency, Transform, Layers, Fonts docks",
            "PagePlus X9-style tabs: Schemes, Text Styles, Paragraph, Align, Preflight",
            "Paragraph tab: alignment, line spacing, space-after, baseline snap, auto-hyphenate",
            "Preflight tab: Print/PDF or eBook target, Check and Locate issues",
            "Assets panel with reflowing thumbnail grid",
            "Pinnable auto-hide side panels (left/right) for small screens",
            "Context (attributes) toolbar, vertical tool rail, Standard and Insert toolbars",
        ],
        "Wizards, dialogs & assets": [
            "Startup Assistant: design templates, My Templates, New Publication, Open, Import",
            "Chart editor (bar / line / pie with custom data)",
            "QR Code dialog",
            "Calendar wizard (month/year, week-start) inserting an editable table",
            "Mail Merge from CSV ({{field}} tokens in text and table cells, page-per-record)",
            "Cutout Studio (background removal)",
            "PhotoLab (brightness, contrast, saturation, sharpness, warmth with live preview)",
            "Insert Asset dialog — 20 built-in assets (callouts, badges, banners, arrows, decoratives)",
            "18 print templates in 10 categories (posters, flyers, newsletters, menus, cards, etc.)",
            "Edit a selected picture in PAINTcanvas",
        ],
        "Export & output": [
            "Vector PDF export with 4 profiles: Web/screen, Print, PDF/X-1a-style, PDF/X-3-style",
            "PDF bleed, crop marks, and imposition (1-up / 2-up / 4-up / booklet saddle-stitch)",
            "eBook export (reflowable EPUB 3 with auto table of contents)",
            "Export as Picture: PNG, JPEG, WebP, TIFF, BMP (scale/DPI/px, supersampling, transparency, selection)",
            "Canva bridge: export to PowerPoint (editable text) / PDF / per-page PNG",
            "Import from Canva: PPTX, PDF, SVG and images",
            "Print / PDF Preview dialog with imposition; print to system printer (vector)",
            "Place PDF page as a graphic (rasterised, multi-page pick)",
            "Open PagePlus (.ppp) and WebPlus (.wpp) publications, with Serif's own linked theme "
            "images resolved; image import (PNG/JPG/GIF/WebP/SVG/BMP/TIFF)",
        ],
    },

    "draw": {
        "Drawing tools": [
            "Select, Node (curve-edit), Freehand, Brush (pressure), Pen (Bézier)",
            "B-Spline smooth control-curve tool; Line, Rectangle, Ellipse",
            "QuickShape, Artistic Text, Frame Text (word-wrapping box), Image",
            "Vector Flood Fill (fill an enclosed region as a new vector object)",
            "Dimension line, Connector, Perspective, Envelope (mesh warp), Knife",
            "Natural-media brush library (Pen, Pencil, Charcoal, Chalk, Crayon, Marker, Watercolour, Sponge, Spray, Airbrush, Calligraphy…)",
            "Per-tool HintLine help text in the status bar",
        ],
        "QuickShapes": [
            "21 ready-made shapes to drag onto the page",
            "Polygons: triangle, right triangle, diamond, pentagon, hexagon, octagon",
            "Stars (5- and 6-point), arrow, double arrow, chevron, cross",
            "Parallelogram, trapezoid, heart, lightning bolt, speech bubble, cloud, moon, sun, gear",
            "Adjustable handles: star waist, polygon sides, moon phase, sun rays, gear teeth",
            "Gallery panel of procedurally-drawn QuickShape clip art",
        ],
        "Node & path editing": [
            "Full node editing: add, delete and move nodes and Bézier handles",
            "Cusp, Smooth and Symmetric node types; cycle type with C",
            "Convert any shape or text to editable curves",
            "B-Spline control polygon converted to smooth Bézier nodes",
        ],
        "Transforms & distortion": [
            "Move, resize, rotate; flip horizontal/vertical; lock/unlock",
            "Z-order (front/back/forward/backward); group and ungroup",
            "Combine: Union, Subtract, Intersect, Difference",
            "Perspective (drag corners) and Envelope mesh warp with arch/bulge/pinch/wave presets",
            "Roughen; Blend between objects; Knife cutting",
            "Align (6-way) and Distribute (horizontal/vertical)",
            "Replicate — grid of copies with row/column spacing",
        ],
        "Colour, fills & effects": [
            "Fill / line colour, swap and no-fill, with recent colours",
            "11 named swatch palettes (Standard, Mid Tones, Earth, Vivid, Greyscale, Pastels, Web Safe, Skin Tones, Autumn, Ocean, Candy)",
            "Multi-stop linear and radial gradient fills; texture / pattern fills",
            "Transparency: opacity slider, transparency gradient and 12 blend modes",
            "Line width, calligraphic nib angle, dashes and hairline strokes",
            "12 preset object styles (fill/line/width/dash)",
            "Effects: drop shadow, outer glow, reflection, feathered edges, bevel/emboss",
            "Instant 3D extrude (depth, angle, bevel, light angle)",
            "Pressure profiles: Constant, Taper End/Start/Both, Bulge and Custom curve",
        ],
        # Named the way CraftArtist named it, because that is the word the people asking
        # for this are searching the menus for -- "punch" and "punch well", never "boolean
        # subtract" (JAN-686, register section 6, forum topic t93).
        "The punch well": [
            "Punch well — drop a transparent PNG on it and its shape becomes a vector punch",
            "Punch a hole through a picture or shape <em>without converting the target to "
            "curves</em> — a placed photograph stays a placed photograph",
            "Punch Through knocks the hole through every layer underneath, not just the top one",
            "Move, resize or reshape the punch shape afterwards and the hole follows it",
            "Release Punch takes the hole back out again; Undo covers every step",
            "Shape &rsaquo; Punch Shape — punch with any shape, QuickShape, curve or word of text",
            "Holes with holes: a traced ring punches a ring, not a disc",
            "Punched drawings export as SVG with a real &lt;mask&gt; and re-open with the "
            "punch still live and still movable",
            "The same punch well is in just a&hellip; DIGITALartist, where it punches "
            "through painted layers to the bare canvas",
        ],
        "Studios & panels": [
            "Right-hand studio docks: Colour, Swatches, Line, Transparency, Transform, Arrange, Styles, Layers, Text, Punch Well",
            "Brushes, Pressure, Align and Navigator studio tabs",
            "Layers: add/delete/reorder/rename/show-hide/move-to-layer",
            "Text panel: font, size, bold/italic, letter-spacing, small caps",
            "Gallery / clip-art panel; all panels pinnable and auto-hide",
        ],
        "Pictures": [
            "Insert / replace pictures (PNG, JPEG, GIF, BMP, WebP, TIFF)",
            "Cutout Studio (keep/discard/erase brushes, tolerance, Show outline, Show tinted, zoom, undo)",
            "PhotoLab adjustments; AutoTrace / Vectorise a bitmap to vector paths",
            "Send a drawing to just a… PAINTcanvas for raster touch-ups",
        ],
        "Export & formats": [
            "Saves and re-opens its own SVG losslessly (infinitely scalable)",
            "Export as Picture dialog: PNG, JPEG, TIFF, BMP, WebP",
            "Scale %, DPI or pixel width, quality, 32-bit transparency, supersampling",
            "Quick PNG export; PDF export; print",
            "Grid, snap, guides and selectable measurement units",
        ],
    },

    "movie": {
        "Timeline & editing": [
            "Multi-track timeline (video / overlay / audio tracks)",
            "Add video tracks and video+audio tracks",
            "Per-track Mute, Solo and Lock",
            "Per-track opacity and 10 blend modes",
            "Drag/move clips, edge-trim, numeric Trim dialog (In / Duration)",
            "Split at playhead",
            "Delete (leave gap) and Ripple delete (close gap)",
            "Ripple insert (push later clips) and Roll edit",
            "Timeline zoom in/out with playhead scrubbing",
            "Audio waveform rendering on the timeline",
            "Markers and chapter flags (exported as chapter metadata)",
            "Storyboard view toggle",
            "Media bin with thumbnails; pinnable auto-hide side panels",
            "Undo / redo",
            "Convert video files (standalone batch transcode)",
        ],
        "Transitions & titles": [
            "16 transitions: cut, dissolve, fade through black/white",
            "Wipes (left/right/up/down) and slides (left/right)",
            "Grainy dissolve, circle open/close, clock wipe, pixelate, smooth-left",
            "Per-clip transition type and duration",
            "In-place text/title clips with font, size, colour, background",
            "Bold, italic, outline, text box, alignment",
            "5 title-style presets (Bold White, Lower Third, Outline Pop, Subtitle, Cinematic)",
            "Title animations: fade, slide L/R, rise, typewriter, zoom, bounce, pop",
            "Separate in / out animation halves",
            "Rolling and crawling credits (scroll modes)",
        ],
        "Video effects & compositing": [
            "Preset filters: B&amp;W, sepia, vignette, soft focus, sharpen, old film, warm, cool, negative, mirror",
            "Picture-in-picture (static and animated move-to)",
            "Chroma key (green / blue screen)",
            "Reveal masks: shape, linear-gradient wipe, luma (feathered)",
            "Pseudo-3D transform: tumble / spin in X / Y / Z (perspective)",
            "2D transform (scale and position) and crop",
            "Rotate, reverse playback and freeze-frame hold",
            "Ken Burns pan/zoom",
            "CG clips: solid colour, gradient (linear/radial), QuickShapes (rect/ellipse/triangle/arrow/star) with transparent overlay",
        ],
        "Adjustments": [
            "Stackable parametric colour correction",
            "Levels (black/white points, gamma)",
            "Curves with 10 presets (vintage, cross-process, contrast, etc.)",
            "Channel mixer",
            "White balance (temperature + tint)",
            "Exposure, Shadows / Highlights",
            "Clarity, Vibrance",
            "Noise reduction, Stabilize",
            "Brightness, contrast, saturation, gamma",
        ],
        "Audio": [
            "Per-clip volume, pan, speed and fade in/out",
            "Audio buses / mixer (Master + custom buses, per-track routing, gain/pan)",
            "Live levels meter (View menu toggle)",
            "Stackable audio FX: bass, treble, high-pass, low-pass",
            "Reverb / echo, compressor, equaliser, tempo",
            "Auto-ducking (sidechain compression keyed off a narration track)",
            "Narration recording",
        ],
        "Animation & keyframes": [
            "N-point keyframe / envelope engine",
            "Keyframe opacity, PiP position and scale, Ken Burns zoom, volume",
            "Linear, hold and smooth easing",
            "Table-based keyframe editor",
        ],
        "Projects & authoring": [
            "Open Serif MoviePlus .mvp projects on the timeline &mdash; tracks, cuts, trims, "
            "cross-fades and the titles, with any clip whose file is missing shown as a named "
            "gap in its own place rather than quietly dropped",
            "Relink missing media by pointing at the disk the clips are on",
            "QuickMovie Studio theme gallery (Simple, Bold, Elegant, Slideshow, Carousel, Bedtime, Concrete)",
            "QuickMovie auto-assembles media + titles + music with transitions and Ken Burns",
            "Video groups (group tracks, group-level opacity/transform/blend)",
            "Markers and chapters editor",
            "Disc authoring: DVD-Video folder / ISO output",
            "Full-screen preview (F11)",
            "Project settings and startup Welcome screen",
            "Save frame as image",
        ],
        "Import & formats": [
            "<b>Every format works out of the box &mdash; no key, no unlock, no activation, "
            "ever.</b> MoviePlus put H.264, AAC, MP4, MTS, MOV and AVI behind a feature-unlock "
            "server that has since been switched off, which is why people holding a paid "
            "licence for it cannot import footage from their own phones. Nothing here is "
            "gated, there is no server to ask, and the app never looks for one",
            "Video: MP4, MOV, AVI, MKV, WebM, WMV, M4V, MPG, MPEG, FLV, 3GP",
            "Camcorder AVCHD: MTS, M2TS and TS &mdash; what every Sony, Panasonic and Canon "
            "camcorder writes, straight off the card",
            "Audio: MP3, WAV, AAC, M4A, OGG, FLAC, WMA",
            "Pictures: PNG, JPEG, BMP, GIF, WebP, TIFF",
        ],
        "Export & formats": [
            "MP4 / H.264 (default)",
            "WebM / VP9",
            "QuickTime MOV",
            "Matroska MKV",
            "AVI / MPEG-4 (MPEG-4 part 2 + MP3)",
            "MPEG-2 MPG (MPEG-2 video + MP2, in a program stream)",
            "YouTube 1080p preset",
            "Instagram square 1080 preset",
            "Resolution and quality presets",
            "Rendered with ffmpeg",
        ],
    },

}


# ---------------------------------------------------------------------------
# The native rebuilds — a second catalogue for the same app key.
#
# An app key appears here once a C++/Qt rebuild of it has taken the plain menu
# name over from the Python build, which is `native=dict(replaces=True)` in
# build-site.py's APPS_META. The feature page then lists *both* builds.
#
# Both, and not just the rebuild, because both are installed and either one can
# be the one in the menu: `install.sh --replace` hands the name to the rebuild
# and `install.sh --restore` hands it straight back, and the page this list is
# linked from still carries the Python build's own install block. A page that
# listed only the rebuild would be describing a different application from the
# one the page above it installs, on every machine that ran `--restore` — the
# same fault as the one this entry was written to fix, in a new place.
#
# The *launcher* does answer it per machine, by reading which .desktop file is
# hidden (`native_slot`, PAGE_PY / PAGE_QT in collectionofapps.py). The site
# cannot: it is one set of HTML files served to everybody. So it says both and
# labels which is which.
#
# A key with no entry here renders exactly the page it rendered before, which
# is how adding PAGEdesigner's rebuild leaves the other four feature pages
# byte-identical. There are two entries now: `"draw"` joined on 2026-12-13, the
# day GRAPHICartist's installer took the plain menu name over
# (`./install.sh --replace-draw`, gated by tools/check-rename-gate.mjs in that
# repository, which reads OPEN at 12 of 12). Until that day its page had one
# build in the menu and nothing to disambiguate, which is why it was absent --
# not because the rebuild was early. It stopped being early on 2026-12-12.
#
# The prerequisite that held `"draw"` up was not the rename. `not_carried`
# below is sourced from the rebuild's own docs/PYTHON-GAP-AUDIT.md, and an
# entry written without one is a list of what somebody remembered, which is the
# failure this whole catalogue is built against. GRAPHICartist had no such
# document, so the sweep it rests on was done against the tree instead and is
# written down in full where the next person can re-run it: `draw.py`'s whole
# menu tree, 76 items, matched literally against `origin/main` of the rebuild
# and then discounted by hand for X8-vocabulary differences (27 had no literal
# match, 23 of which were wording -- `Open SVG…` is `File ▸ Import ▸ SVG`,
# `Make Cusp` is X8's `Sharp` node type, `PhotoLab` is the Photo Filters
# studio). JAN-556 owes that audit as a committed document in the rebuild's own
# docs/, which is where it belongs and where it can be kept current; the four
# items the sweep found are below either way, because leaving them out until
# the paperwork catches up is exactly the silent loss both documents exist to
# prevent.
#
# Keep this honest the way FEATURES is kept honest, with one addition that
# matters more here: every line below is a line ticked in the rebuild's own
# docs/FEATURE-PARITY.md, where a tick means a test drives the behaviour in the
# running window. Do not promote a line from that document's section M (what is
# owed) or from its spec, docs/UI-SPEC.md — a specification is what the rebuild
# is built against, not evidence that it is built.
#
#   note          the sentences under the rebuild's heading
#   cats          category -> list of features, same shape as FEATURES
#   not_carried   (what, why) pairs: what the Python build above does and this
#                 one does not, with the reason. Sourced from the rebuild's
#                 docs/PYTHON-GAP-AUDIT.md, which exists to make sure nothing is
#                 lost silently at the swap. An item with no reason settled yet
#                 says so rather than being left out.
#   python_note   the sentences under the Python build's heading
# ---------------------------------------------------------------------------
NATIVE_FEATURES = {
    "pagecreator": dict(
        note="This is the one in your applications menu. It is a native C++/Qt "
             "application written against Serif PagePlus X9&rsquo;s own menu tree, and it "
             "opens the <code>.pagc</code> publications the Python build saved &mdash; the "
             "same extension, from the same dialog, nothing to convert.",
        python_note="Still installed and still runs. The rebuild hides this build&rsquo;s "
                    "menu entry; it does not remove the app, <code>pagecreator</code> still "
                    "starts from a terminal, and <code>./install.sh --restore</code> hands "
                    "the plain menu name back. Nothing has been removed from it &mdash; this "
                    "is the list it has always had.",
        cats={
            "Pages & layout": [
                "Multi-page publications in the same <code>.pagc</code> format &mdash; reads "
                "versions 1 to 4 and writes 4, so every publication saved in the Python build "
                "opens here",
                "Publication Setup: paper size, orientation, margins, bleed, facing pages and spreads",
                "Auto-imposition setups &mdash; business cards and labels, booklets and "
                "greetings cards, banners and posters &mdash; honoured at print time",
                "Multiple named master pages, more than one per page, assigned to one page or "
                "to many at once; swap out or add an additional master across several pages in "
                "one operation",
                "Master-page objects editable only on the master; Move Repeated Objects to Master Page",
                "Page Manager: add, remove, duplicate and rearrange pages; drag to reorder in "
                "the Pages panel; Page Properties names a page",
                "Layers per page: create, drag to reorder, lock, hide, move objects between "
                "layers, each object listed under its layer; Flatten Layers and Flatten All",
                "Resize Publication: the same design on another size of page, refitted rather "
                "than stretched, as a copy or in place",
                "Page numbering: fields, page count, sections, restart numbering, formats; "
                "headers and footers",
                "Table of contents and index, generated and updated in place",
                "Layout Guides: ruler guides, sticky guides, dynamic guides, dot grid, row and "
                "column guides &mdash; and a Guide tool that treats guides as objects, so "
                "several can be moved, copied to another page, distributed or deleted at once",
                "Snap to grid, guides, margins and other objects, with a snapping tolerance",
                "Booklet / imposed preview of the page order; facing pages; go-to-page",
                "Multi-page view &mdash; 1&nbsp;&times;&nbsp;2, 2&nbsp;&times;&nbsp;2, "
                "2&nbsp;&times;&nbsp;3, 3&nbsp;&times;&nbsp;3 and a custom grid",
                "Measurement units and publication scale per publication (px, cm, mm, in, pt)",
                "Baseline grid, and lock-to-baseline",
                "BookPlus: separate publications as chapters, with shared styles and palettes, "
                "numbering across the book and a book-wide contents list and index",
            ],
            "Text & frames": [
                "Frame text, artistic text that scales as artwork, and text on a path",
                "Multi-column frames with gutter and column balancing",
                "The story kept as a model separate from the frames showing it: link and unlink "
                "frames, reflow on edit, overflow indicator",
                "AutoFlow &mdash; fill a chain of frames in one operation",
                "Auto-flowing frames that create and remove frames and pages as the text grows "
                "or shrinks, word-processor style",
                "AutoFit: shrink on overflow, scale to fit",
                "Paragraph and character text styles with based-on chains and update-from-selection",
                "Character control: font, size, weight, colour, case, tracking, GPOS kerning, "
                "baseline shift, scale &mdash; and OpenType features",
                "Paragraph control: alignment, indents, space before and after, line spacing, "
                "keeps, widow and orphan control, hyphenation",
                "X9&rsquo;s spacing options: suppress spacing between paragraphs of the same "
                "style, and combine space-after with space-before between adjacent paragraphs",
                "Bullets and Numbering: nine levels, Arabic, I/i and A/a formats, start-at, "
                "prefix and suffix",
                "Text wrap around objects, with the crop outline and the wrap outline kept "
                "separate and the wrap outline editable",
                "Anchored objects: pictures, shapes, tables, artistic text and nested frames "
                "anchored into the text",
                "Format Painter, copying object formatting and text formatting",
                "Convert frame text to a table by detected delimiter",
                "Insert cross-references, user details, variables, special characters, date and time",
                "Spell check and hyphenation through Hunspell dictionaries, cross-language; "
                "spell as you type; auto-correct",
                "Find and Replace across the publication, with Find Next",
                "Font substitution when a publication names a font that is not installed",
                "Fill with placeholder text (F5)",
                "Artistic text drawn to the height of the box, or typed at a click; a "
                "right-click Properties sheet for font, size, fill and letter outline",
                "Text Effects in one click &mdash; Echo, Hollow, Splice, Neon, Glitch and "
                "Background Box &mdash; and a Curve slider that bends a line up to a full circle",
            ],
            "Objects & tools": [
                "Nineteen slots on the tool rail, eight of them flyouts, and a context toolbar "
                "of its own for every tool and selection state",
                "Pointer, Rotate (with a custom centre of rotation), Pan, Zoom and the Guide tool",
                "A turn knob above every selection, with a soft snap on the quarter turns and "
                "Shift for 15&deg; steps",
                "A right-click menu on every object and on the empty page",
                "Pencil (freehand with curve fitting), Pen (B&eacute;zier) and Straight Line",
                "Smart Shapes &mdash; 24 parametric shapes with slider handles, the same set in "
                "the same order as the Python build&rsquo;s QuickShapes",
                "Node and curve editing: sharp, smooth and symmetric nodes; add, delete, join, "
                "break, close",
                "Convert to curves, combine curves, join outlines, crop to shape",
                "Mesh Warp envelopes: perspective, slant and bulge",
                "Move, resize with and without proportion lock, rotate, shear, flip",
                "Align and distribute, to each other and to the page; Tidy Up snaps a loose "
                "row, column or grid into line",
                "Order: front, forward, backward, back; group and ungroup, with enter-group editing",
                "Lock Object, Lock Position and Unlock All; duplicate and replicate (step and repeat)",
                "Undo and redo across every operation, with a named undo history",
                "Hyperlink tool, and a panel listing every hyperlink in the publication &mdash; "
                "a page, a web address, an email or a file, with a Browse&hellip; that stores "
                "the path",
                "Connectors for organisation charts and family trees, with the links kept as "
                "the shapes move",
                "Live values reported on the object as you resize, rotate, modify a shape or "
                "insert a table row or column",
            ],
            "Pictures": [
                "Picture frames in fourteen shapes: drop a picture in and pan, zoom or scale it "
                "inside the frame; or place a picture directly",
                "AutoFlow pictures into a sequence of frames",
                "Import PNG, JPEG, TIFF, BMP, GIF, WebP, SVG, PDF, Photoshop, JPEG XR and "
                "camera RAW",
                "Embed or link a placed picture; relink, update, and the embedded / linked report",
                "Place a GRAPHICartist <code>.jai</code> drawing as a linked vector picture, "
                "updating without re-importing",
                "Crop by Shift-dragging a selected picture&rsquo;s handles; square crop, "
                "irregular crop, crop to shape and crop to selection, with the crop outline "
                "kept separate from the wrap outline",
                "Pixel selections on a picture &mdash; Lasso, Polygonal Lasso, Rectangle and "
                "Ellipse Select, Magic Wand &mdash; with feather, modify, grow and similar; "
                "fill, delete, filter, move or turn just the selected pixels",
                "Brush, pixel Pencil and Eraser on a picture&rsquo;s own pixels, and an "
                "Eyedropper that reads them",
                "Picture grids and collages, filled by dragging pictures in from a file manager",
                "Cutout: brush to keep or discard, uniform-background removal, feather and matte",
                "Photo Filters: non-destructive brightness, contrast, levels, curves, "
                "hue/saturation with colourise, white balance and red-eye, plus creative effects, brush-based masking to filter part "
                "of a picture, and savable favourite combinations",
                "Retouching: straighten, crop, red-eye, spot repair",
                "A picture from a description, through the one provider that needs no account",
                "QR codes: text, URL, email, telephone, SMS, VCard and VEvent",
                "Export any object or selection as a picture",
            ],
            "Colour, fills & effects": [
                "Colour Selector with RGB, CMYK, HSL, greyscale and registration models, "
                "per-channel values, hex entry and a &plusmn;100&nbsp;% tint",
                "Pick from Screen, in the Colour Selector and on the Colour panel &mdash; "
                "through the session&rsquo;s desktop portal on Wayland, where one program cannot "
                "read another&rsquo;s pixels",
                "Spot colours, and a publication palette that collects every colour used",
                "Click with the Fill tool to fill what is under the pointer &mdash; a letter, an "
                "outline, the inside of a shape, a patch of a picture or the page",
                "Brand Kit: your colours, fonts and logos, there in every publication",
                "Replace Colour across the publication",
                "Colour Schemes: preset schemes applied in one click, customised, or made new",
                "Gradient fills &mdash; linear, radial, conical, ellipse, square and plasma "
                "&mdash; with on-canvas handles and a gradient editor",
                "Bitmap fills, including from your own pictures",
                "Transparency: solid, gradient and bitmap, with the same on-canvas handles",
                "Line properties: width, dash, cap, join and line endings &mdash; arrowheads, "
                "diamonds, quills",
                "2D filter effects: shadow, glow, bevel, emboss, blur, reflection, outline, "
                "feather &mdash; non-destructive, the object still editable underneath",
                "3D filter effects: lighting and surface, several coloured light sources, "
                "pattern and function surface contours, 3D transparency and reflection maps",
                "Instant 3D: bevel and lathe profiles on shapes and artistic text, with "
                "directional lighting",
                "Object Styles panel: presets, customised, and your own saved",
                "Photo-based borders on text frames, tables and pictures; savable custom borders",
                "Colour management: ICC profiles for display and for output",
            ],
            "Tables, charts & merge": [
                "Tables: preset formats and savable custom AutoFormats, insert and delete rows "
                "and columns, merge and split cells, cell borders and fills",
                "Table context toolbar: sort data, format cells, and spreadsheet functions and "
                "calculations in the cells",
                "Charts from table data, with axis and legend control, updating live from the "
                "table, and the Chart Data and Charts panels behind them",
                "Calendars: month-to-view, table-based, year update, public holidays",
                "Event Manager: events stored as iCalendar files, colour-coded event types "
                "switchable per publication, import any <code>.ics</code>, export events",
                "Mail and Photo Merge from CSV, HTML tables, database files and ODBC; merge to "
                "print or to separate publications; labels and letters",
                "QR code fields in a mail merge",
            ],
            "Studios & panels": [
                "Twenty-one Studio panels in a tabbed dock that collapses, detaches and "
                "re-docks, remembered per workspace layout",
                "Pages, Layers, Transform, Align, Colour, Swatches, Styles, Text Styles, Fonts, "
                "Character, Paragraph, Preflight, Schemes, Line, Transparency, Chart Data, "
                "Charts and Images &mdash; every one of the Python build&rsquo;s twelve, and six more",
                "Assets, Gallery and How To as rail overlays, the last with a Do It that runs "
                "the command it is describing",
                "Resource Manager: every picture and every font the publication uses, with the "
                "three font states that matter at the printer &mdash; bundled with the app, "
                "installed on this machine only, or missing",
                "Context toolbar that swaps contents per tool and per selection, across all "
                "thirty-five states",
                "Status bar: cursor position in ruler units, page navigation, zoom, snapping "
                "toggles and a preflight dot",
                "Hint bar: one-line contextual help for the hovered control or the active tool",
                "Saved workspace layouts; restore last session on launch; High-DPI crispness at "
                "100, 125, 150 and 200&nbsp;%",
            ],
            "Templates & the way in": [
                "Startup Assistant: Open with recent history, New Publication from a page "
                "setup, Templates, Learn, News, and a keyword search across publication names, "
                "page sizes and template names",
                "Jan&rsquo;s 698 PagePlus X8 Premium templates, each with its preview and each "
                "opened at its own page size",
                "My Templates &mdash; a folder of your own, and Save as Template puts a "
                "publication in it",
                "Design templates browsable by family and kind, with a preview",
                "Theme layouts: pick a theme, then publication types and layout options within "
                "it, use several layouts as new pages, and fill the picture placeholders with "
                "your own pictures",
                "Asset Browser: pictures, graphics, backgrounds, picture frames and styles, by "
                "pack and searchable, dragged onto the page",
                "Gallery: ready-made logos, flashes and picture frames, and your own designs added",
                "Object defaults set from a selected object; autosave and crash recovery; "
                "several publications open at once with a Window menu",
                "Options dialog: units, autosave interval, colour management &mdash; and your "
                "Python PAGEdesigner preferences carried across once, after a backup, on first run",
                "64 bundled typefaces installed to the session font directory",
                "Help: User Guide and Quick Start Guide, Check for Updates, Options, About and "
                "Buy Me a Coffee; and Launch Another just a&hellip; App, which lists every "
                "sibling whether it is installed or not",
            ],
            "Export & output": [
                "Preflight check &mdash; overflowing text, missing or low-resolution pictures, "
                "objects off the page or in the bleed, RGB in a CMYK job, missing fonts, "
                "overprint &mdash; each one clickable through to the object",
                "Interactive Print / PDF Preview: imposition, tiling, scaling, fit-to-page, "
                "thumbnails, mail-merge record stepping, and print or PDF from inside the preview",
                "Printing: printer, page range, copies, collation, scale, tile, print selection, "
                "separations, crop and registration marks, bleed",
                "Publish PDF, written by the application&rsquo;s own PDF writer, with PDF/X-1, "
                "PDF/X-1a, PDF/X-3, PDF/X-4 and PDF/X-5 profiles",
                "PDF bookmarks from the contents list or outline; PDF slideshow; PDF forms "
                "&mdash; fields, submit, collect data",
                "eBook publishing: EPUB, and the Kindle route",
                "EPS export, with compatibility, colour and overprint settings",
                "Export as a picture: PNG, JPEG, TIFF, GIF, BMP, WebP and SVG &mdash; selection, "
                "page, whole publication or a custom area, with DPI and transparency control",
                "Collect for output: the linked pictures and the fonts gathered beside the "
                "publication; and share by email",
                "Open a Serif PagePlus <code>.ppp</code> publication &mdash; read-only on the "
                "original, imported onto a new unsaved publication",
                "Place or import a PDF as publication content, with pass-through for a placed PDF",
                "Import word-processor text: RTF, DOCX, ODT and plain text",
                "Import from Canva and export for Canva: PowerPoint, PDF and images",
            ],
        },
        not_carried=[
            ("Websites &mdash; navigation bars, forms, search boxes, share buttons, HTML "
             "fragments, photo galleries, SEO and publish-to-HTML",
             "the Python build is WEBcreator&rsquo;s codebase with its web half hidden, and 24 "
             "of its dialogs cannot be opened in its print build either. "
             "<a href=\"webcreator.html\">just a&hellip; WEBcreator</a> owns this and is better "
             "at it."),
            ("Opening Serif WebPlus <code>.wpp</code> sites",
             "the same answer: a web publication belongs in WEBcreator, which opens them."),
            ("Insert &rsaquo; contact details field",
             "part of the same inheritance: it filled itself in from Site Properties, which a "
             "print publication has no equivalent of."),
            ("A choice of AI picture provider, and the two API-key fields",
             "a picture from a description is here, through the one provider that needs no "
             "account. The other two were left out on purpose, so that the application has no "
             "credential field anywhere in it and nothing to keep secret on disk."),
            ("Edit in PAINTcanvas, sending the selected picture out to another editor and "
             "picking the saved result back up on the page",
             "<b>built, on a branch.</b> The rebuild has Edit in Cutout&hellip; and Edit in "
             "Photo Filters&hellip; of its own, but an editor of your choosing is not the same "
             "thing as a built-in one, so the round trip was written: Edit &rsaquo; Edit in "
             "PAINTcanvas&hellip; and a picture-bar button, with the editor named by the same "
             "<code>imagePainterCmd</code> setting this build uses. It is not in the installed "
             "build yet &mdash; the position Create with AI and My Templates were in before "
             "they landed. Two differences when it does: a picture that comes back is one named "
             "undo entry, which here it is not; and an embedded picture comes back embedded, "
             "where this build always exports a copy, so the round trip cannot leave a "
             "self-contained publication linking into <code>/tmp</code>."),
            ("The guides opening in a window of the application&rsquo;s own",
             "the User Guide and the Quick Start Guide open in whichever PDF reader you already "
             "use, which also keeps a ~150&nbsp;MB browser engine out of a page-layout "
             "application. If neither the installed copy nor the online one can be found it "
             "names every path it looked in."),
            ("A per-page height, and a per-page background colour",
             "a print publication&rsquo;s pages are all the publication&rsquo;s size, which is "
             "what a signature, an imposition and a trim mark each assume; PagePlus has no "
             "per-page size either. A background here is an object you draw, so it can take a "
             "gradient and a filter effect that a colour field cannot."),
            ("<b>Add a File&hellip;</b> on a hyperlink putting the file itself inside the "
             "publication",
             "the rebuild&rsquo;s <b>Browse&hellip;</b> offers the same fifteen file types and "
             "stores the path, not the file&rsquo;s bytes."),
        ],
    ),
    "draw": dict(
        # One sentence here is deliberately not PAGEdesigner's. That entry can
        # say "the same extension, nothing to convert" because both builds save
        # `.pagc`; these two do not. The Python build's working format is SVG
        # and the rebuild's is `.jai`, with SVG on the way in (File ▸ Import ▸
        # SVG) and on the way out (Export as Picture ▸ SVG), so the drawings
        # open and the sentence that says so has to say which door they come
        # through. Claiming the PAGEdesigner wording here would be the one thing
        # a reader with a folder of .svg files would act on and find false.
        note="This is the one in your applications menu. It is a native C++/Qt "
             "application written against Serif DrawPlus X8&rsquo;s own menu tree. The "
             "drawings the Python build saved open here through <b>File &rsaquo; Import "
             "&rsaquo; SVG</b>, and this build saves its own <code>.jai</code> format and "
             "exports SVG again from <b>Export as Picture</b> &mdash; so nothing is "
             "stranded, but the two builds do not share a working file.",
        python_note="Still installed and still runs. The rebuild hides this build&rsquo;s "
                    "menu entry; it does not remove the app, <code>draw</code> still starts "
                    "from a terminal, and <code>./install.sh --restore-draw</code> in the "
                    "rebuild&rsquo;s checkout hands the plain menu name back. Nothing has "
                    "been removed from it &mdash; this is the list it has always had.",
        cats={
            "The window": [
                "File, Edit, View, Insert, Format, Tools, Arrange, Window and Help menus "
                "&mdash; X8&rsquo;s own menu tree, with <b>Buy Me a Coffee &#9749;</b> last "
                "in Help behind its own separator, where it sits in every other app here",
                "Standard toolbar: new, open, save, export, print, publish PDF, cut, copy, "
                "paste, undo, redo, order, rotate, group, Options and the Export Overlay",
                "A context toolbar under it that swaps contents completely per active tool "
                "and per selection type &mdash; the backbone of the interface",
                "Vertical Drawing toolbar down the left edge with flyout groups, which "
                "floats off as a narrow palette and re-docks",
                "Right-hand Studio dock: tabbed, collapsible, detachable, re-dockable, with "
                "a 26px folded rail and panels that float over the drawing area",
                "Status bar: active tool, live cursor readout in ruler units, selection, "
                "active layer, page navigation, Grid / Guides / Snap toggles and a "
                "logarithmic zoom slider with Fit Page",
                "Hint bar &mdash; one line of contextual help for the hovered control or the "
                "active tool",
                "Startup screen: new, open recent, templates and learning links",
                "Restore the last session on launch",
                "Saved workspace layouts &mdash; group composition, tab order, collapsed "
                "state, floating geometry and the toolbars, restored where you left them; "
                "four read-only built-ins plus Save Current&hellip; and Manage&hellip;",
                "Measurement units and a drawing scale per document, with every dimension "
                "label read through the scale",
                "Rulers, guides, dynamic guides, a grid, snapping and a pasteboard around "
                "the page; Guides Manager from either ruler&rsquo;s context menu",
                "High-DPI crispness at 100, 125, 150 and 200%",
                "Full keyboard shortcut parity, with a Shortcuts dialog",
            ],
            "Drawing tools": [
                "Pointer: select, move, scale, and smart proportional multi-object sizing",
                "Node tool: sharp, smooth and symmetric nodes; add, delete, join, break and "
                "close a curve",
                "Rotate, with a custom centre of rotation, and shear",
                "Pan and Zoom",
                "Pencil &mdash; freehand with curve fitting and a Smoothness control",
                "Pen &mdash; B&eacute;zier, click or drag segments, in Smooth, Smart or Line "
                "mode",
                "B-Spline &mdash; polygon-framework curves, convertible to B&eacute;zier",
                "Straight Line",
                "Smart Shapes flyout (the QuickShapes) &mdash; parametric shapes with slider "
                "handles, Arc and Triangle included",
                "Shape Builder &mdash; combine and subtract regions by painting over them",
                "Flood tool &mdash; colour the area enclosed by intersecting curves, and the "
                "result is a real closed shape",
                "Fill tool, dragging the gradient handles on the canvas",
                "Transparency tool &mdash; the same gradient types applied to opacity",
                "Brush &mdash; natural-media and photo-quality spray brushes",
                "Paint / Freeform Paint",
                "Erase, Knife (cut objects) and Crop (crop to shape / clip)",
                "Blend, and Shadow with on-canvas drop-shadow handles",
                "Replicate &mdash; rows and columns of copies with live spacing, "
                "re-editable afterwards &mdash; and Clone Selection",
                "Colour Picker, sampling colour from anywhere on screen",
                "Artistic Text and Frame Text",
            ],
            "Dimensions and connectors": [
                "Nine connection points on every object &mdash; four edge midpoints, four "
                "corners and the centre &mdash; measured off the box the object occupies on "
                "the page, so a shape inside a rotated group has its points where it looks "
                "like it has them",
                "Dimensions and connectors that <b>stay attached</b>: each end holds an "
                "object and a port rather than a pair of coordinates, and the geometry is "
                "rebuilt after every edit inside the same undo entry, so one gesture is "
                "still one undo",
                "Dimension lines: Auto, Horizontal, Vertical, Slanted and Angular, with live "
                "labels that go through the drawing scale &mdash; Auto is re-read every "
                "refresh, so rotating what it measures carries the line with it",
                "Connectors: straight, right-angled and curved routing, rounding objects, "
                "with the links kept as the shapes move",
                "Both kinds draw, hit-test, print and export through the same path as every "
                "other object, and snap to a connection point like any other snap target",
            ],
            "Lines, curves and shapes": [
                "Select one, several, inside groups, or by type",
                "Draw lines, curves and closed shapes; close a curve with or without a new "
                "segment",
                "Convert a shape to editable curves",
                "Join, break, reverse, average and align nodes",
                "Boolean operations: add, subtract, intersect and exclude",
                "Contours",
                "Hairline strokes and pressure-profiled strokes",
                "A gallery of ready-made objects &mdash; drag one onto the page, and add "
                "your own to it",
            ],
            "Fills, colour and transparency": [
                "Fill types: solid, linear, radial, conical, three- and four-colour "
                "gradients, bitmap, plasma and vector pattern",
                "A vector pattern library &mdash; brick, tile, dot, screen, line, hatch "
                "&mdash; with scale, spacing, rotation and recolour, plus custom patterns "
                "made from shapes you have drawn",
                "Line properties: weight, dash pattern, caps, joins, mitre, arrowheads, "
                "calligraphic and line brush",
                "Opacity per object and per fill stop, and transparency gradients",
                "Colour panel models: HSL wheel, HSL box, HSL sliders, RGB sliders, RGB hex, "
                "CMYK sliders and tinting",
                "Swatch panel: the document palette, standard palettes, themed palettes and "
                "custom swatches",
                "Brushes panel: natural-media and photo-quality spray brushes, by category, "
                "with My Brushes",
                "Graphic styles panel, applied and detached, with a Bevel &amp; Emboss "
                "control",
            ],
            "Objects, layers and pages": [
                "Copy, paste, cut, delete, paste in place and paste format",
                "Resize with and without proportion, with the option to scale line weights "
                "and effects",
                "Rotate, shear and flip; proportional multi-object transform",
                "Group, ungroup and enter-group editing",
                "Align and distribute panel",
                "Z-order: bring to front, send to back, forward, backward",
                "Layers panel: add, reorder, lock, hide, rename, and move objects between "
                "layers; Edit All Layers",
                "Multi-page documents &mdash; add, delete and reorder pages &mdash; and "
                "master pages",
                "Arrange panel, and a Transform panel with numeric X, Y, W, H, rotation and "
                "shear",
            ],
            "Text": [
                "Artistic text and frame text, edited in place on the canvas",
                "Character and paragraph controls, with a font list that previews each face",
                "Fit text to a path",
                "Flow text inside a shape, link frames, and an overflow indicator",
                "Text as curves, and text carrying fills, strokes, effects and contours",
            ],
            "Pictures": [
                "Import pictures, linked or embedded",
                "Cutout",
                "Photo Filters &mdash; a non-destructive filter stack including Vibrance, "
                "Split Tone, Tilt Shift, Clarity, a vignette with position and size, "
                "gradient-mask blending and a clone brush",
                "AutoTrace &mdash; a bitmap to editable vectors, with B/W, Logo and Photo "
                "presets",
                "Pressure panel, graphics-tablet pressure and tilt, and simulated pressure",
            ],
            "Effects and styles": [
                "2D filter effects: drop shadow (contoured and variable-intensity), inner "
                "shadow, glow, bevel, emboss, blur, feather (with cutoff and directional or "
                "gradient feather), outline, colour fill, reflection with ripple, and Trail",
                "3D filter effects: lighting, bevel profiles, texture and pattern depth",
                "Effects are a live, re-editable, reorderable stack per object",
                "Graphic styles: eight categories, the gallery, Add Style from Selection, "
                "Detach Style, Format &rsaquo; Graphic Style, and a Style Manager with "
                "Re-apply",
                "Blends between two objects, with step count and ramp",
                "Stencils panel",
                "Instant 3D-style on-canvas manipulation, and perspective and "
                "envelope/mesh warp &mdash; Format &rsaquo; Warp, with Envelope, Arch, Arch "
                "Down, Bulge, Pinch, Flag and Fisheye presets",
            ],
            "Animation and presentation": [
                "Stopframe mode: Frames panel, onion skinning, frame duration, duplicate and "
                "insert frames",
                "Keyframe mode: Storyboard panel, a timeline, per-object keyframes, tweening, "
                "and an Easing panel with editable curves",
                "Presentation Camera: slide-by-slide pan and zoom, transitions, progressive "
                "and layer-by-layer reveals, and preset slide layouts",
                "Export an animation as GIF, video, an image sequence or a sprite sheet",
            ],
            "Print, publish and export": [
                "Interactive print / PDF preview with imposition",
                "Print: scale, tile, fit and separations basics",
                "Export PNG, JPG, TIFF, GIF, BMP, SVG, native EPS and PDF",
                "Export the selection, the page, the whole drawing or a custom area, with "
                "DPI and transparency options",
                "An Export Overlay you aim on the page &mdash; dragged by its middle, "
                "resized by any of eight handles, snapped like any other box, one gesture to "
                "one undo entry &mdash; with its own context row, and a Print Overlay beside "
                "it for <b>Print &rsaquo; Range &rsaquo; Overlay Area</b>",
                "Import SVG, PDF, EPS and the common raster formats",
                "A native <code>.jai</code> document format with a forward-compatible schema",
            ],
            "The things easy to forget": [
                "Undo and redo across <b>every</b> operation, panel edits and tool drags "
                "included",
                "Autosave and crash recovery",
                "60fps pan and zoom on a 5,000-object drawing",
                "Preferences dialog: units, snapping, autosave, tablet, performance and "
                "accessibility",
                "Accessibility: a scalable interface, full keyboard operation of the panels, "
                "and high-contrast-safe icons",
            ],
        },
        # Four items, from the sweep described in the comment above this dict
        # rather than from a document that does not exist yet (JAN-556 owes it).
        # Three of the four are a capability with no way into it and the fourth
        # is a command with no single equivalent; the twenty-three vocabulary
        # differences the sweep turned up are not here, because a renamed menu
        # item is not a loss and listing it as one would bury these.
        not_carried=[
            ("<b>File &rsaquo; Edit in PAINTcanvas&hellip;</b> and the same item on the "
             "Picture menu &mdash; sending the selected picture out to another editor and "
             "picking the saved result back up on the page",
             "<b>deferred, deliberately, with no dead menu item left behind.</b> The "
             "rebuild has Cutout and the Photo Filters studio of its own, and the round "
             "trip was the one item of the seventy-six this sweep checked that is a "
             "capability rather than a rename. The reason it was not carried is written "
             "down in the rebuild&rsquo;s own history rather than guessed at here; it is "
             "the position Edit in PAINTcanvas is in on PAGEdesigner too, one step "
             "further on."),
            ("<b>View &rsaquo; Grid Spacing&hellip;</b>",
             "the grid itself is here &mdash; View &rsaquo; Grid draws it, Snap to Grid "
             "snaps to it, and the drawing carries a spacing and a number of divisions in "
             "its own file &mdash; but nothing in the interface changes them. A drawing "
             "opens on the spacing it was saved with, or on 5&nbsp;mm if it names none. "
             "This is a dialog that is owed, not a decision: the document field, the "
             "painter and the snapping all read it already."),
            ("<b>Detach Text from Path</b>",
             "<b>Fit Text to Path</b> is here and its inverse is not, so text put on a "
             "curve comes off again by undoing rather than by a menu item. Reopen the "
             "drawing and the undo is gone with the session."),
            ("<b>View &rsaquo; Clear Guides</b>, emptying the page of guides in one go",
             "the guides are all here and so is managing them &mdash; the Guides Manager "
             "adds, repositions and deletes, and a guide dragged off the page is deleted "
             "by the gesture X8 uses &mdash; but deleting the lot is one row at a time. "
             "A convenience, listed because the rule for this list is that nothing goes "
             "missing quietly, not because it is the same size as the three above."),
        ],
    ),
}
