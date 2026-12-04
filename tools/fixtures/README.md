# Two desktop schemes, so "it follows the desktop" is a check and not a screenshot

`tools/check-theme.py --live` resolves each app's desktop theme kit against
these, with `JUSTA_SCHEME_FILE` pointing at one and then the other. One has to
come out dark and the other light, from the same code, with no scheme name
mentioned anywhere in it. That is the regression JAN-206 was: every app resolved
to Fusion's `#efefef` grey while Jan's session was black, and nothing failed.

They are the real format, not a reduced one — `colours` keyed in camelCase with
the `#` left off, which is how caelestia writes
`~/.local/state/caelestia/scheme.json`.

| file | what it is |
|---|---|
| `scheme-dark.json` | Jan's live scheme on 3 December 2026, verbatim: catppuccin mocha, 110 roles, `background #000000`, `onBackground #e5e1e7`, `primary #c2c1ff`. |
| `scheme-light.json` | a light Material You scheme generated from the same wallpaper (`matugen --mode light --type scheme-tonal-spot`), 50 roles: `background #fff8f5`, `onBackground #221a14`, `primary #88511d`. |

The light one is deliberately a different *shape* as well as a different
polarity: 50 roles rather than 110, so the resolver's fallback chains through
`THEME_ROLES` are exercised by a file that genuinely does not carry everything.

They are also how a light scheme gets tried on without touching Jan's desktop
settings, which JAN-206 asked for explicitly:

    JUSTA_SCHEME_FILE=tools/fixtures/scheme-light.json apps/draw/draw.py

Change the live scheme while an app is running and the open window repaints;
`JUSTA_SCHEME_FILE` is watched the same way the real path is.
