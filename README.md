# just a... CREATORsuite

**[The site →](https://janszafranski.github.io/just-a-collection-of-apps/)**

<p align="center"><a href="https://janszafranski.github.io/just-a-collection-of-apps/webcreator.html"><img src="apps/webcreator/assets/screenshot.png" alt="just a... WEBcreator — menu bar, toolbar, tool palette, canvas and the Site tree" width="820"></a></p>

<p align="center"><em><a href="apps/webcreator">just a&hellip; WEBcreator</a>, the first of them &mdash; a site open on its home page.</em></p>

Simple applications for people who want to work using old familiar workflows
but don't want to learn a new workflow from a more powerful, but complex app like
the **ARTcraft** ones. Use familiar menus, toolbars, a page in front of
you: open it and get on with the job. No subscription, no account, no cloud, no
tutorial, just save ordinary files to ordinary folders on your own disk.

Each one is a **ground-up recreation** of an easy-to-use app, written for
Linux. Not a port, nor wrapper, nor fork: new code that borrows the shape of a
retired old app, rather than the thing itself. If you already know how to do
something in one of these  popular British apps, you should be able to do it
here without learning anything new — the same menus in the same places, the same 
words for the same jobs, the same order of operations.

The excellent ARTcraft suites do a great deal, and are perfect for familiar users
but for those of us used to apps that are no longer with us, this isn't a replacement 
for tools like those of ARTcraft... they are a re-creation of British alternatives 
many of us used and brings them back and makes them quick. These are not a 
replacement for the big suites and not trying to be. If you need what
ARTcraft can do, use ARTcraft.

## The apps

| App | What it is |
| --- | --- |
| **[just a... WEBcreator](apps/webcreator)** | A **WYSIWYG** website builder — design pages by laying them out visually: drag text, pictures, buttons and menus where you want them, share the header on a master page, preview in your browser, publish plain HTML to a folder you can upload anywhere. Starts from any of **92 templates**. Saves `.webc`. Also opens a Serif **WebPlus** `.wpp` site, read-only on your original. Needs `pyside6`. |
| **[just a... PAINTcanvas](apps/paint)** | A **layer-based** photo and image editor — paint and draw, retouch a photograph, and work in a layer stack with 23 blend modes, masks, groups, adjustment and fill layers and editable text. **Adjust** and **Photo FX** for the corrections and the filters, **Cutout Studio** and **Smart Mask** for backgrounds, **Merge to Panorama** and **Merge to HDR** for several exposures at once. Opens PNG, JPEG, BMP, GIF and WebP; saves PNG and JPEG, exports those plus WebP, GIF and BMP. **Saving flattens** — there is no layered document format yet, so a layer stack lasts the session. Needs `pyside6`, `numpy` and `pillow`. |

<p align="center"><a href="https://janszafranski.github.io/just-a-collection-of-apps/webcreator.html#templates"><img src="apps/webcreator/assets/chooser.png" alt="The Startup Assistant: the template tree, a preview, the colour scheme picker and the page tick boxes" width="820"></a></p>

<p align="center"><em>Every new site starts here: pick one of the <strong>92 templates</strong>,
pick a colour scheme, untick any pages you don't want.</em></p>

More will join it — and more are already here: **PAGEdesigner**, **GRAPHICartist**,
**DIGITALartist** and **MOVIEeditor** are in `apps/` and on
[the site](https://janszafranski.github.io/just-a-collection-of-apps/), and are
still to be written up in the table above. It is a collection, not a suite: each
app stands on its own, installs on its own, and updates itself from this
repository.

## Install

Clone, then run the app's own installer. Nothing needs root.

```bash
cd ~
git clone https://github.com/janszafranski/just-a-collection-of-apps.git
cd just-a-collection-of-apps
git pull --ff-only
bash apps/webcreator/install.sh
```

Run with `bash` (the installer doesn't need to be marked executable), and swap
`webcreator` for any other app. On Linux Mint / Ubuntu the installer now pulls
in the system pieces Qt needs (`libxcb-cursor0`, `python3-venv`, `python3-pip`)
the first time, so the app actually opens. Windows users don't clone anything —
download the app's `.exe` from the website's **Windows** button (or the
[Releases page](https://github.com/janszafranski/just-a-collection-of-apps/releases))
and double-click it.

Each app also checks this repository for a newer version of itself — **Help ▸
Check for Updates…** — and each has an `uninstall.sh` beside its installer.

Every installer also answers two questions without installing anything:

```bash
bash apps/webcreator/install.sh --where    # where it would install, and why there
bash apps/webcreator/install.sh --check    # is what's installed current, and in the right place
```

`--where` is worth knowing about because the destinations are resolved from
your **desktop session**, not from the shell the installer happens to run in. A
session that puts `XDG_CONFIG_HOME` or `XDG_DATA_HOME` somewhere other than the
default is honoured, and an installer run from a sandbox whose `$HOME` is a
temporary directory installs into your real home rather than installing
perfectly into the sandbox and reporting success.

## Layout

```
just-a-collection-of-apps/
├── apps/
│   └── webcreator/          the app, its installer, its data
├── assets/                  the resources the apps are made of — see its README
│   ├── fonts/                817 typefaces, 575 families
│   └── pageplus-templates/   698 PagePlus X8 publications and their previews
├── tools/                   the site builder, and the installers' shared parts
│   ├── xdg-session-paths.sh  where the session reads from; why it is not $HOME
│   ├── install-common.sh     the destinations, --where and --check
│   └── test-install-destinations.sh   their tests
└── docs/                    the site at janszafranski.github.io
```

`assets/` is why a clone of this repository is ~140 MB. The fonts and the
template pack are committed on purpose: installing the apps on a new machine
should bring back everything they are made of, not just their code. Every
installer puts the typefaces in the session's font directory and runs
`fc-cache`, so the whole machine gets them; PAGEdesigner's also copies the
template pack beside the app. See [`assets/README.md`](assets/README.md).
