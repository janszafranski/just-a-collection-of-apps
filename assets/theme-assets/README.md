# theme-assets/ — the pictures Serif installed with itself

A Serif publication stores a picture one of two ways. One of Jan's own is
**embedded**: the bytes are part of the ZIP and the document is self-contained.
One of Serif's own — a theme background, a social-media icon, a placeholder —
is **linked**: the document records `Embedded="0"` and an absolute Windows path
into the install directory, and nothing else. The pixels were never in the file.

`ITLtd2015.wpp` is the case that made this matter. Its home page is six
background bands, all six linked, so it opened as a white page with his text
floating on it — while Serif's own thumbnail, inside that very file, shows it
striped. That was JAN-88, and it was blocked on media nobody had.

Jan's own WebPlus X8 install media turned up on his Seagate drive (JAN-107), and
the loose `Images/` tree on it *is* the directory those paths point at.

## What is here

**14 files, 292 KB.** Not a selection by judgement: it is the complete set of
install-tree paths named by *any* document in `~/serif-archive/documents`, found
by scanning all 35 SerifXML containers for `FileName="C:\Program Files\Serif\…"`.

| file | what it is | used by |
| --- | --- | --- |
| `MR10005`–`MR10008`, `MR10010` (`.smf`) | five coloured background bands | `ITLtd2015.wpp` |
| `MR10009.jpg` | a 1×54 gradient strip | `ITLtd2015.wpp` |
| `Alleberry_*.png` | five social-media icons | `ITLtd2015.wpp` |
| `Placeholder_1`–`3.jpg` | Serif's own picture placeholders | several |

Nothing was executed to get them. Each `ESDPK-*.exe` on the media is a PE with a
solid 7z appended, and `7z x` reads it: no Wine, no installer run, no network,
no activation.

## The layout is the lookup

One directory per installed product, named `<product>-<version>` in lower case,
holding that product's own tree verbatim:

```
theme-assets/webplus-x8/Images/MR10005.smf
```

so `C:\Program Files\Serif\WebPlus\X8\Images\MR10005.smf` resolves by rule
rather than by a hand-written table. `serif.themeassets` is the join; the apps
point it here with `SERIF_THEME_ASSETS` (`wpp_theme_assets()` in
`webcreator.py` and `pagecreator.py`).

The anchor is `Program Files`, deliberately, and not the `Serif` component
alone: `C:\Users\Jan\Documents\Serif\WebPlus\Art\Beka.jpg` is Jan's own
painting, in his own documents folder, and reading it as install media would
send the import looking for his art inside a copy of Serif's.

## `.smf` is not a picture

Five of the fourteen are Serif Metafiles: a SerifXML container holding a flat
display list of drawing records, not pixels and not any format a browser opens.
`serif.metafile` draws one as SVG, and the fill is usually a *scheme* colour —
the file carries an index and a baked value, and the ink is whatever that index
means in the publication the graphic is used in — so the hosting document's
scheme goes in with it. `MR10005` carries `SchemeIndex="6"`, and entry 6 of
`ITLtd2015.wpp`'s scheme is `#50484b`, which is the band you see.

## What stays in the archive

`proof/` (the before-and-after renders), `INDEX.tsv` (every file on the media,
including the 437 MB of Serif stock photography that was deliberately *not*
kept), `CAB-ENTRIES.tsv` and `MEDIA-SHA256.txt`. That is bookkeeping about where
these came from, not something an app opens; it lives in
`~/serif-archive/theme-assets/`.
