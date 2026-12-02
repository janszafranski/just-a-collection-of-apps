#!/usr/bin/env python3
"""Build apps/pagecreator/pageplus-templates.json — the metadata catalogue for
Jan's own PagePlus X8 Premium Template Pack.

It reads the catalogue that `serif-archive/tools/ppptemplates.py` generates from
the .ppp files themselves and reshapes it the way PAGEdesigner wants it, which
is the shape WEBcreator's `serif-templates.json` already has: rows that name
their colour schemes, and one `schemes` table holding each scheme's colours
once instead of 698 times.

What comes out is metadata only — names, page sizes, page counts and scheme
colours. The .ppp files and their preview JPEGs are Jan's own licensed Serif
content: they stay in the archive, out of this repo and out of every build. The
app finds them at run time and leaves the PagePlus section out when they are
not there.

    tools/pageplus-catalogue.py                 # write the catalogue
    tools/pageplus-catalogue.py --dry-run       # just say what it would write
"""

import argparse, collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
OUT = os.path.join(REPO, 'apps', 'pagecreator', 'pageplus-templates.json')

#: Where the archive usually is. These are the same places the app itself looks
#: (PAGEPLUS_ARCHIVE_DIRS in pagecreator.py), so one of them working here means
#: the app will find it too.
ARCHIVE_DIRS = ('~/serif-archive/pageplus-templates',
                '~/Documents/Development/serif-archive/pageplus-templates',
                '~/.local/share/pagedesigner/pageplus-templates')

NOTE = ('Metadata only: names, page sizes, page counts and scheme colours, read out of '
        "Jan's own licensed PagePlus X8 Premium .ppp files. The .ppp files and their "
        'preview JPEGs are not redistributable and are not in this repo or any build — '
        'PAGEdesigner reads them from the archive on disk and leaves the PagePlus '
        'section out when the archive is not there.')

#: Row fields carried through unchanged. `scheme` is not among them: its colours
#: move into the `schemes` table and the row keeps a name instead.
CARRY = ('key', 'name', 'family', 'pack', 'kind', 'ppp', 'preview', 'paper',
         'w_px', 'h_px', 'w_mm', 'h_mm', 'spreads', 'masters', 'stories')


def group_of(row):
    """The level between the pack and the file, or '' when there isn't one.

    Serif filed the greeting cards by occasion — Happy Birthday/Dad,
    Holidays/Christmas — and the business packs flat. 186 of the 698 have one,
    and it is also what tells apart the two Community Center templates that
    have a US English twin in a US1033 folder beside them.
    """
    parts = (row.get('ppp') or '').split('/')
    return '/'.join(parts[2:-1])


def find_archive(hint=None):
    for root in ([hint] if hint else []) + [os.path.expanduser(p) for p in ARCHIVE_DIRS]:
        if root and os.path.isfile(os.path.join(root, 'pageplus-templates.json')):
            return os.path.realpath(root)
    return None


def scheme_names(rows):
    """{(pack, colour tuple): scheme name}, named after the pack it belongs to.

    Most packs dress every one of their templates in one scheme, so the pack's
    name is the scheme's name. Nineteen of the 54 use two or three, and those
    get numbered the way Serif numbered WebPlus's — Anaconda 01, Anaconda 02.

    Keyed by pack as well as by colour because packs do share colour lists —
    Alpine and one of Integrate's two are the same eleven colours — and each
    should still be offered under the name of the pack it came from.
    """
    by_pack = collections.OrderedDict()
    for row in rows:
        cols = tuple(row.get('scheme') or ())
        if cols:
            by_pack.setdefault(row.get('pack') or 'Templates', []).append(cols)
    names = {}
    for pack, seen in by_pack.items():
        uniq = list(dict.fromkeys(seen))              # first appearance wins
        for i, cols in enumerate(uniq):
            names[(pack, cols)] = pack if len(uniq) == 1 else f'{pack} {i + 1:02d}'
    return names


def build(archive):
    with open(os.path.join(archive, 'pageplus-templates.json'), encoding='utf-8') as fh:
        src = json.load(fh)
    rows = src.get('templates') or []
    if not rows:
        raise SystemExit(f'{archive}/pageplus-templates.json holds no templates.')
    # Sorted into the order the chooser browses in, so each family, pack and group
    # is one contiguous run and the scheme numbering below is reproducible.
    rows = sorted(rows, key=lambda r: (r.get('family') or '', r.get('pack') or '',
                                       group_of(r), r.get('name') or ''))
    names = scheme_names(rows)
    schemes, out = {}, []
    for row in rows:
        cols = tuple(row.get('scheme') or ())
        name = names.get((row.get('pack') or 'Templates', cols))
        if name:
            schemes[name] = list(cols)
        keep = {k: row[k] for k in CARRY if k in row}
        keep['group'] = group_of(row)
        keep['schemes'] = [name] if name else []
        out.append(keep)
    return {
        'catalogue': src.get('catalogue') or 'PagePlus X8 Premium Template Pack',
        'generated_by': 'tools/pageplus-catalogue.py (from serif-archive/tools/ppptemplates.py)',
        'note': NOTE,
        # Every scheme in the pack, offered to every template after its own, so a
        # business card can be dressed in another pack's colours.
        'generic_schemes': sorted(schemes),
        'schemes': {k: schemes[k] for k in sorted(schemes)},
        'templates': out,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--archive', help='the pageplus-templates folder (default: wherever it is)')
    ap.add_argument('--out', default=OUT)
    ap.add_argument('--dry-run', action='store_true', help='report, write nothing')
    args = ap.parse_args(argv)

    archive = find_archive(args.archive)
    if not archive:
        raise SystemExit('No PagePlus template archive found. Looked in: '
                         + ', '.join(ARCHIVE_DIRS))
    cat = build(archive)
    rows = cat['templates']
    fams = collections.Counter(r.get('family') for r in rows)
    print(f'{archive}\n{len(rows)} templates, {len(cat["schemes"])} colour schemes')
    for fam, n in fams.most_common():
        packs = len({r.get('pack') for r in rows if r.get('family') == fam})
        print(f'  {fam}: {n} in {packs} packs')
    missing = [r for r in rows if not r.get('schemes')]
    if missing:
        print(f'  !! {len(missing)} with no colour scheme', file=sys.stderr)

    # A scheme of nothing but black and white is the signature of a colour class
    # the upstream reader does not understand, not a design: PagePlus schemes are
    # the template's palette, and no pack ships a colourless one. This caught
    # `CCMYKColour` being dropped on the floor — 80 colours missing across 28
    # schemes, leaving Accountant as a black and six whites and dressing 381 of
    # the 698 templates in a palette they do not have. The reader lives in
    # serif-archive/tools/ppptemplates.py, outside this repository and outside
    # version control, so the guard belongs here where a regression is visible.
    def colourless(cols):
        return cols and all(c.lower() in ('#ffffff', '#000000') for c in cols)

    flat = [k for k, v in cat['schemes'].items() if colourless(v)]
    if flat:
        print(f'  !! {len(flat)} scheme(s) have no colour in them, only black and '
              f'white — the reader is probably skipping a colour class: '
              f'{", ".join(sorted(flat)[:5])}', file=sys.stderr)
        return 1
    blob = json.dumps(cat, indent=1, ensure_ascii=False) + '\n'
    if args.dry_run:
        print(f'would write {len(blob):,} bytes to {args.out}')
        return 0
    with open(args.out, 'w', encoding='utf-8') as fh:
        fh.write(blob)
    print(f'wrote {len(blob):,} bytes to {args.out}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
