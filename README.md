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
| **[just a... SOCIALscheduler](apps/socialscheduler)** | Plan, queue and send **social media posts** to Mastodon and Bluesky (and to Facebook Pages, Instagram, Threads, LinkedIn, Pinterest and X with your own developer app). It has a month/week calendar you drag posts around on, a queue with time slots, drafts, repeating posts, and a history with Retry. Posts go out while the window is closed via a user-level timer, and logins stay in your keyring. PAGEdesigner's **Publish** menu sends pages straight to it. Needs `pyside6`. |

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

### Which branch you are installing, and which one you already have

An installer here replaces the whole application, not just the change the
branch you are on made to it. So installing from a checkout that `main` has
moved past takes other people's landed work off your machine — and says
nothing about it. That happened on 5 December: four of the seven applications
were quietly returned to another branch twenty minutes after the first install,
with no error anywhere.

So an installer now **refuses** to run from a tree that is not a descendant of
`main`, names the commits that would be lost, and offers the two ways out —
land the branch, or install it deliberately:

```bash
bash apps/webcreator/install.sh --force    # a one-off, and recorded as one
```

Every install writes `.installed-from` beside its payload, naming the commit,
the branch and the worktree it came from, so **which** of several checkouts is
on the machine is a question with an answer. `--where` prints it, and `--check`
reports it against the checkout you are standing in — telling a routine upgrade
("3 commits behind") apart from the symptom above ("DIVERGED").

`tools/install-source-guard.sh` is all of it, and the reasoning;
`tools/test-install-guard.sh` is the suite, which also keeps the copies in
graphicartist and pagedesigner byte-for-byte identical to this one.

## Colours

The apps follow your desktop's light and dark on their own, the way a browser
follows the system through `prefers-color-scheme`. There is nothing to turn on.

On a desktop that publishes the setting — Windows, macOS, GNOME, KDE — that is
all it is. On a Material You session (caelestia, matugen) they go further and
read the scheme itself out of `~/.local/state/caelestia/scheme.json`, so the
windows wear the colours your wallpaper generated rather than a generic dark.
Regenerate the scheme and open windows repaint where they stand, no restart.

To make an app disagree with the desktop, **View ▸ Appearance** — the `?` menu
in the launcher — offers *Follow desktop*, *Light* and *Dark*. The choice is
shared by the whole suite and remembered. `JUSTA_THEME=auto|light|dark` does the
same for a single launch, and `JUSTA_SCHEME_FILE` points the resolver at a
scheme file of your choosing:

```bash
JUSTA_SCHEME_FILE=tools/fixtures/scheme-light.json apps/draw/draw.py
```

`tools/check-theme.py` is what keeps this true: no colour literals in chrome,
and the resolver has to come out dark on a dark scheme and light on a light one.

There is one deliberate exception, and it is a document rather than chrome. The
two apps whose document is a picture — PAINTcanvas and MOVIEeditor — hold their
canvas desk at a fixed dark grey in both schemes, because the desk is the
surround a picture's colours are judged against and a surround the desktop moves
shows you the same photograph two different ways. Jan asked for it on 18 December
2026, of both apps in the same sentence (JAN-757, JAN-747); on MOVIEeditor it was
also the louder bug, since "away from the document" from a black film sent the
light-mode desk to pure #ffffff. The tone is argued once per app, at
`CANVAS_DESK` in `apps/paint/paint.py` and `apps/movie/movie.py`;
`tools/check-canvas-desk.py` is the guard that it stays put, and `check-theme.py`
excuses that one literal by name with the reason.

MOVIEeditor's *timeline* desk still follows the desktop, which is not an
oversight: it is judged against the track rows beside it rather than against a
frame of footage. That exception is named, with its reason, in the guard's
`KEEPS`.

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
│   ├── check-theme.py        the desktop theme kit, and the guard on it
│   ├── check-guide-viewer.py  the one guide window — Close, Print, Full
│   │                          Screen — and the guard that opens every
│   │                          guide and works its toolbar
│   ├── guide_shortcuts.py     the shortcut section in every guide, read
│   │                          off the app's own actions at build time
│   ├── check-right-drag-pan.py  right-drag moves the page: the kit, and the
│   │                            real gestures that prove each canvas still
│   │                            answers a right-*click*
│   ├── check-layout-memory.py   every app opens where you left it: moves a
│   │                            dock, quits, and reopens in a fresh process
│   │                            (--closed also closes a panel and collapses a
│   │                            side, the half the restore used to undo)
│   ├── check-canvas-desk.py     the one surface that does NOT follow the
│   │                            desktop: a picture is judged against the desk
│   │                            it sits on, so PAINTcanvas and MOVIEeditor
│   │                            hold that grey still in both schemes
│   │                            (JAN-757, JAN-747)
│   ├── check-tool-rail.py       every tool on the left rail is on the screen:
│   │                            walks PAGE's and WEB's rails at four window
│   │                            heights and fails on Qt's overflow chevron
│   ├── fixtures/             one dark scheme and one light, for that guard
│   └── test-install-destinations.sh   their tests
└── docs/                    the site at janszafranski.github.io
```

`assets/` is why a clone of this repository is ~140 MB. The fonts and the
template pack are committed on purpose: installing the apps on a new machine
should bring back everything they are made of, not just their code. Every
installer puts the typefaces in the session's font directory and runs
`fc-cache`, so the whole machine gets them; PAGEdesigner's also copies the
template pack beside the app. See [`assets/README.md`](assets/README.md).
