#!/usr/bin/env python3
"""WEBcreator's and PAGEcreator's responsive reflow passes still agree, arm for
arm, about every object type both applications have.

    tools/check-reflow-parity.py              # the comparison
    tools/check-reflow-parity.py --show       # print both arm tables and pass
    tools/check-reflow-parity.py --self-test  # break the pass six ways on
                                              # purpose and require the breaks
                                              # to be caught

Why this file exists
--------------------
`apps/webcreator/webcreator.py` and `apps/pagecreator/pagecreator.py` each carry
their own copy of the pass that rewrites a fixed canvas into a reflowed column
below the phone breakpoint. Sending every object's drawn height to `auto` is
right for text and for a picture, which bring their own content height, and
wrong for everything whose content is absolutely positioned or is a replaced
element -- those bring no height at all, or one nobody chose. The arms of
`_shape_of` are the list of exceptions, and the two copies had drifted far
enough by December 2026 that **one defect had to be found twice, three days
apart**: JAN-945 fixed a reflowed map that lost its proportions in WEBcreator,
and JAN-946 fixed the same map, the same way, in PAGEcreator, after it had been
missed because nobody thought to look in the second file.

JAN-947 asked the larger question that left behind -- whether the pass should be
one shared implementation at all -- and the answer recorded there is **no, it
stays two copies with a guard**:

  * the single-file property is deliberate. `install.sh` copies one `.py` per
    application, so converging means inventing a shared-module layout *and*
    changing how every application installs: a second, larger piece of work
    hiding inside a defect card.
  * only this road is enforceable in the gate as it stands. `tools/check-all.py`
    globs `tools/check-*.py` (and the install suites) and CI runs those and
    **nothing else** -- never any application's unittest suite. A shared module would be correct and
    unguarded; a guard is wrong-proof the day it is committed.
  * it would have caught the actual fault. Take the map arm back out of
    PAGEcreator's copy -- which is exactly how that file read between JAN-930
    and JAN-946 -- and this guard fails on `map` by name. That is `--self-test`
    break 2, so the claim is run rather than asserted, and it is the three days
    JAN-945 and JAN-946 cost.

What is compared, and what is not
---------------------------------
Not the text of the two functions: they are allowed to read differently, and
their comments carry different measurements of the same defect. What is compared
is what each arm **emits**, per object type, parsed out of the syntax tree:

    map -> ['aspect-ratio:{o['w']:g}/{o['h']:g};']

f-string holes are kept as the expression inside them rather than flattened to a
placeholder, so `min-height:{o['h']}px` and `min-height:{o['w']}px` are a
disagreement and not a match. A condition beyond the type test -- the contrast
chip's `not o.get('fill') and _lum(...) > 0.62` -- is carried with the
declaration for the same reason: an arm that fires only for light text is not
the same arm as one that always fires.

Only types in **both** applications' `DEF` are required to agree. WEBcreator has
39 object types and PAGEcreator 19; `slider`, `rotator` and twenty others simply
do not exist in a print application, and `chart` and `qr` do not exist in a web
one. A type one application does not have is not a gap in that application.

Three divergences this cannot read off the arms, and how it reads them anyway
-----------------------------------------------------------------------------
A parity guard that only compared arms would pass a PAGEcreator that had lost
its whole second band, so the two structural divergences JAN-947 catalogued are
each derived from something countable, and each requires its annotation only
while the divergence is real:

  * **the tablet band** -- WEBcreator reflows in two bands and calls `_shape_of`
    from both; PAGEcreator reflows in one and calls it once. Counted. Differing
    counts need the `tablet-band` annotation; equal counts require it to be
    **gone**, so whoever builds the band deletes the note that says there isn't
    one.
  * **the settable breakpoint** -- WEBcreator reads `site.get('breakpoint')`
    from Publish > Responsive, PAGEcreator hardcodes `BRK = 760`. Read. Same
    rule.
  * **a one-sided arm** -- an arm for a type the other application does not have
    needs a line saying which type and why not, which is one line today
    (`slider`) and is the question worth asking anyway: an arm added for a type
    the sibling *does* have is caught by the comparison instead.

The annotations live beside PAGEcreator's copy, in the form

    # reflow-parity: <token> -- <why>

and **a stale one is as much a fault as a missing one**. An annotation excusing
a type that now agrees, or naming a divergence that has been built, fails here
by name. That is the part that keeps the catalogue honest: a pinned divergence
with no reason left is how a guard turns into a licence.

What this guard does NOT claim
------------------------------
That either copy is right. Both applications publish a `vimeo` with no arm at
all, which is very probably the same defect as the map -- but it is the same in
both, so parity holds and this file is silent about it. A shared gap is a
different card from a divergence, and pretending otherwise would make the one
thing this guard does say unreliable.
"""

import argparse
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

#: The two copies, in the order they are reported. WEBcreator first: it is the
#: one the pass was written in, and the one PAGEcreator's arms are measured
#: against when a difference has to be described as a gain or a loss.
APPS = ('webcreator', 'pagecreator')

#: The function both copies put the per-type overrides in. Named the same in
#: both since JAN-947, which is most of what makes this guard short.
FUNC = '_shape_of'

#: `# reflow-parity: slider -- PAGEcreator has no slider object type. ...`
ANNOTATION = re.compile(r'#\s*reflow-parity:\s*([a-z][a-z0-9-]*)\s*--\s*(.*)$')

#: A reason shorter than this is not a reason. Low enough to be no obstacle to
#: anyone writing a real one, high enough that "-- n/a" does not pass.
MIN_REASON = 24

#: Divergences derived from something countable rather than from the arms, and
#: the token each one's annotation must carry. Exempt from the staleness rule
#: only in the sense that their own check decides when they are stale.
STRUCTURAL = ('tablet-band', 'breakpoint')


def source(app: str) -> str:
    return (ROOT / 'apps' / app / f'{app}.py').read_text(encoding='utf-8')


def def_types(tree: ast.Module, app: str) -> set[str]:
    """The object types an application has, read off its module-level `DEF`."""
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == 'DEF' for t in node.targets):
            if not isinstance(node.value, ast.Dict):
                raise SystemExit(f'{app}: DEF is no longer a dict literal; '
                                 f'this guard reads the type list off it')
            return {k.value for k in node.value.keys
                    if isinstance(k, ast.Constant) and isinstance(k.value, str)}
    raise SystemExit(f'{app}: no module-level DEF found')


def declaration(node: ast.expr) -> str:
    """One emitted CSS string, with its f-string holes kept as the expression
    inside them: `aspect-ratio:{o['w']:g}/{o['h']:g};`.

    Kept rather than flattened so that two arms emitting the same property off
    different measurements read as the disagreement they are.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = []
        for part in node.values:
            if isinstance(part, ast.Constant):
                out.append(str(part.value))
            elif isinstance(part, ast.FormattedValue):
                spec = ''
                if isinstance(part.format_spec, ast.JoinedStr):
                    spec = ':' + ''.join(p.value for p in part.format_spec.values
                                         if isinstance(p, ast.Constant))
                out.append('{' + ast.unparse(part.value) + spec + '}')
        return ''.join(out)
    raise ValueError(ast.unparse(node))


def arm_types(test: ast.expr) -> tuple[set[str], str]:
    """The object types an arm's condition selects, and whatever else it
    requires of the object, as text.

    Three shapes appear and no others are accepted -- an arm this cannot read is
    reported rather than skipped, because a parity guard that quietly passes
    over the condition it did not understand is worse than no guard:

        t == 'map'                              -> {'map'},    ''
        t in ('gallery', 'slider')              -> both,       ''
        t in (...) and not o.get('fill') and .. -> the tuple,   the rest
    """
    rest = []
    if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
        first, *others = test.values
        rest = [ast.unparse(o) for o in others]
        test = first
    if (isinstance(test, ast.Compare) and isinstance(test.left, ast.Name)
            and test.left.id == 't' and len(test.ops) == 1):
        op, (comp,) = test.ops[0], test.comparators
        if isinstance(op, ast.Eq) and isinstance(comp, ast.Constant):
            return {comp.value}, ' and '.join(rest)
        if isinstance(op, ast.In) and isinstance(comp, (ast.Tuple, ast.List, ast.Set)):
            return ({e.value for e in comp.elts if isinstance(e, ast.Constant)},
                    ' and '.join(rest))
    raise ValueError(ast.unparse(test))


def arms(tree: ast.Module, app: str) -> dict[str, list[str]]:
    """`{object type: [declaration it is given, ...]}`, in emission order.

    A declaration carries its extra condition appended as ` IF <condition>`, so
    the contrast chip -- which fires only for light text on no fill -- cannot
    compare equal to an unconditional one.
    """
    fns = [n for n in ast.walk(tree)
           if isinstance(n, ast.FunctionDef) and n.name == FUNC]
    if len(fns) != 1:
        raise SystemExit(f'{app}: expected exactly one def {FUNC}, found {len(fns)}')

    out: dict[str, list[str]] = {}
    for stmt in fns[0].body:
        if not isinstance(stmt, ast.If):
            continue                      # the docstring, `r = ''`, the final return
        try:
            types, extra = arm_types(stmt.test)
        except ValueError as exc:
            raise SystemExit(f'{app}:{stmt.lineno}: this guard cannot read the arm '
                             f'condition `{exc}`. Teach `arm_types` the shape or '
                             f'write the arm the way the others are written -- it '
                             f'must not be passed over silently.')
        for body in stmt.body:
            if isinstance(body, ast.Return):
                value = body.value
            elif isinstance(body, ast.AugAssign) and isinstance(body.op, ast.Add):
                value = body.value
            else:
                continue                  # a comment-only or bookkeeping statement
            try:
                decl = declaration(value)
            except ValueError as exc:
                raise SystemExit(f'{app}:{body.lineno}: this guard cannot read the '
                                 f'emitted declaration `{exc}`')
            if extra:
                decl += f'  IF {extra}'
            for t in types:
                out.setdefault(t, []).append(decl)
    return out


def bands(tree: ast.Module) -> int:
    """How many reflow bands a copy emits, counted as calls to `_shape_of`.

    WEBcreator's mobile band and tablet band each call it once; PAGEcreator has
    only the mobile band. A count rather than a search for `@media`, because the
    bands are built by string arithmetic and the arms are what identifies one.
    """
    return sum(1 for n in ast.walk(tree)
               if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
               and n.func.id == FUNC)


def settable_breakpoint(src: str) -> bool:
    """Whether the breakpoint is the author's or this file's."""
    return "site.get('breakpoint')" in src


def annotations(src: str) -> dict[str, tuple[int, str]]:
    """`{token: (line number, reason)}` for every `# reflow-parity:` line."""
    out = {}
    for n, line in enumerate(src.splitlines(), 1):
        m = ANNOTATION.search(line)
        if m:
            out[m.group(1)] = (n, m.group(2).strip())
    return out


def check(sources: dict[str, str]) -> list[str]:
    """Every fault, as lines to print. Empty is the passing case."""
    trees = {a: ast.parse(s) for a, s in sources.items()}
    types = {a: def_types(trees[a], a) for a in APPS}
    table = {a: arms(trees[a], a) for a in APPS}
    web, page = APPS

    notes = {}
    for a in APPS:
        for token, (line, reason) in annotations(sources[a]).items():
            notes[token] = (a, line, reason)
    used, faults = set(), []

    for token, (a, line, reason) in sorted(notes.items()):
        if len(reason) < MIN_REASON:
            faults.append(f'apps/{a}/{a}.py:{line}: the `{token}` annotation gives no '
                          f'reason ({len(reason)} characters). Say what the divergence '
                          f'is for, or drop the annotation and converge the arm.')

    # --- the comparison itself: every type both applications have ------------
    shared = types[web] & types[page]
    for t in sorted(shared):
        a, b = table[web].get(t, []), table[page].get(t, [])
        if a == b:
            continue
        if t in notes:
            used.add(t)
            continue
        if not b:
            faults.append(f'`{t}`: WEBcreator reflows it and PAGEcreator does not, and '
                          f'both applications have the type.')
        elif not a:
            faults.append(f'`{t}`: PAGEcreator reflows it and WEBcreator does not, and '
                          f'both applications have the type.')
        else:
            faults.append(f'`{t}`: the two reflow it differently.')
        faults.append(f'    webcreator:  {a or "(no arm)"}')
        faults.append(f'    pagecreator: {b or "(no arm)"}')
        faults.append(f'    Either make them agree, or say why not beside PAGEcreator\'s '
                      f'copy: `# reflow-parity: {t} -- <why>`')

    # --- an arm for a type the other application does not have ---------------
    for a, other in ((web, page), (page, web)):
        for t in sorted(set(table[a]) - types[other]):
            if t in notes:
                used.add(t)
                continue
            faults.append(f'`{t}`: {a} gives it a reflow arm and {other} has no `{t}` '
                          f'object type at all. True today, and not self-evident in a '
                          f'year: `# reflow-parity: {t} -- <why {other} needs none>`')

    # --- the two structural divergences, each from something countable -------
    counted = (('tablet-band', bands(trees[web]), bands(trees[page]),
                'reflow bands (calls to _shape_of)'),
               ('breakpoint', settable_breakpoint(sources[web]),
                settable_breakpoint(sources[page]),
                "a settable breakpoint (site.get('breakpoint'))"))
    for token, w, p, what in counted:
        if w == p and token in notes:
            a, line, _ = notes[token]
            faults.append(f'apps/{a}/{a}.py:{line}: the `{token}` annotation is stale -- '
                          f'both applications now have {w} {what}. Delete the '
                          f'annotation: the divergence it excuses has gone.')
        elif w != p and token not in notes:
            faults.append(f'`{token}`: webcreator has {w} {what} and pagecreator has {p}. '
                          f'Say why beside PAGEcreator\'s copy: '
                          f'`# reflow-parity: {token} -- <why>`')
        elif w != p:
            used.add(token)

    # --- an annotation that has outlived its divergence ----------------------
    for token in sorted(set(notes) - used):
        a, line, _ = notes[token]
        if token in STRUCTURAL:
            continue                      # already judged by its own check above
        reason = ('the two agree about it' if token in shared
                  else f'neither application gives `{token}` a reflow arm')
        faults.append(f'apps/{a}/{a}.py:{line}: the `{token}` annotation is stale -- '
                      f'{reason}. Delete it: a pinned divergence with no reason left '
                      f'is how a guard turns into a licence.')

    return faults


def show(sources: dict[str, str]) -> None:
    trees = {a: ast.parse(s) for a, s in sources.items()}
    types = {a: def_types(trees[a], a) for a in APPS}
    table = {a: arms(trees[a], a) for a in APPS}
    web, page = APPS
    print(f'{"type":10} {"in both":8} webcreator / pagecreator')
    for t in sorted(set(table[web]) | set(table[page])):
        both = 'yes' if t in types[web] & types[page] else 'no'
        print(f'{t:10} {both:8} {table[web].get(t, [])}')
        print(f'{"":19} {table[page].get(t, [])}')
    for a in APPS:
        for token, (line, reason) in sorted(annotations(sources[a]).items()):
            print(f'annotation  {token:12} apps/{a}/{a}.py:{line}  {reason[:70]}')


#: Each break is (name, what to do to a source, what the fault line must say).
#: One per class of drift this guard exists to catch, so a check deleted from
#: `check` fails the self-test by name.
def breaks():
    page = 'pagecreator'
    web = 'webcreator'
    return (
        # The whole arm, comments and all: deleting the one declaration would
        # leave an `if` with a comment-only body, which is a syntax error rather
        # than the drift this is meant to stand in for.
        ('the button/nav floor dropped from PAGEcreator', page,
         lambda s: re.sub(r"^            if t in \('button', 'nav'\):\n"
                          r"(?:                #.*\n)*"
                          r"                r \+= f'min-height:\{o\[\"h\"\]:g\}px;'\n",
                          '', s, count=1, flags=re.M),
         '`button`'),
        # The defect this guard exists for, put back: PAGEcreator's copy as it
        # read between JAN-930 and JAN-946, with no map arm. Here so that the
        # claim at the top of this file -- that it would have caught the fault
        # the day it landed -- is proved by running it and not by asserting it.
        ('the JAN-946 state: PAGEcreator with no map arm', page,
         lambda s: re.sub(r"^            if t == 'map':\n"
                          r"(?:                #.*\n)*"
                          r"                return f'aspect-ratio:\{o\[\"w\"\]:g\}/\{o\[\"h\"\]:g\};'\n",
                          '', s, count=1, flags=re.M),
         '`map`'),
        ('a type reflowed to the wrong measurement', page,
         lambda s: s.replace("            if t == 'gallery':\n"
                             "                return f'aspect-ratio:{o[\"w\"]:g}/{o[\"h\"]:g};'",
                             "            if t == 'gallery':\n"
                             "                return f'aspect-ratio:{o[\"h\"]:g}/{o[\"w\"]:g};'", 1),
         '`gallery`'),
        ('an arm added to WEBcreator alone', web,
         lambda s: s.replace("            if t == 'youtube':\n"
                             "                return 'aspect-ratio:16/9;'",
                             "            if t == 'youtube':\n"
                             "                return 'aspect-ratio:16/9;'\n"
                             "            if t == 'table':\n"
                             "                return 'overflow-x:auto;'", 1),
         '`table`'),
        ('the slider annotation deleted', page,
         lambda s: re.sub(r'^\s*# reflow-parity: slider --.*\n(?:\s*#   .*\n)*', '',
                          s, count=1, flags=re.M),
         '`slider`'),
        ('the tablet-band annotation deleted', page,
         lambda s: re.sub(r'^\s*# reflow-parity: tablet-band --.*\n(?:\s*#   .*\n)*', '',
                          s, count=1, flags=re.M),
         '`tablet-band`'),
        ('an annotation pinning a divergence that is not there', page,
         lambda s: s.replace('        # reflow-parity: slider --',
                             '        # reflow-parity: youtube -- no longer true of anything\n'
                             '        # reflow-parity: slider --', 1),
         'stale'),
        ('an arm condition this guard cannot read', page,
         lambda s: s.replace("            if t == 'shape':",
                             "            if t.startswith('sha'):", 1),
         'cannot read the arm condition'),
    )


def self_test() -> int:
    clean = {a: source(a) for a in APPS}
    faults = check(clean)
    if faults:
        print('self-test: the two copies are already out of step, so a break proves '
              'nothing:', file=sys.stderr)
        for f in faults:
            print(f'  {f}', file=sys.stderr)
        return 1
    trees = {a: ast.parse(s) for a, s in clean.items()}
    shared = def_types(trees[APPS[0]], APPS[0]) & def_types(trees[APPS[1]], APPS[1])
    print(f'self-test: clean -- {len(shared)} shared object types, every arm in step')

    ok = True
    for name, app, break_it, wanted in breaks():
        broken = dict(clean)
        broken[app] = break_it(clean[app])
        if broken[app] == clean[app]:
            print(f'self-test: the anchor for "{name}" has moved; re-point it at '
                  f'apps/{app}/{app}.py as it reads now', file=sys.stderr)
            ok = False
            continue
        try:
            faults = check(broken)
        except SystemExit as exc:
            faults = [str(exc)]
        if any(wanted in f for f in faults):
            print(f'self-test: caught -- {name}')
        else:
            print(f'self-test: FAILED to catch {name}', file=sys.stderr)
            for f in faults or ['(nothing at all)']:
                print(f'    saw: {f}', file=sys.stderr)
            ok = False

    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--show', action='store_true',
                    help='print both arm tables and the annotations, then pass')
    ap.add_argument('--self-test', action='store_true',
                    help='break the pass on purpose and require the breaks to be caught')
    args = ap.parse_args()

    if args.self_test:
        return self_test()

    sources = {a: source(a) for a in APPS}
    if args.show:
        show(sources)
        return 0

    faults = check(sources)
    if faults:
        print(f'{len([f for f in faults if not f.startswith("    ")])} fault(s) between '
              f'the two responsive reflow passes:', file=sys.stderr)
        for f in faults:
            print(f'  {f}' if not f.startswith('    ') else f, file=sys.stderr)
        return 1

    trees = {a: ast.parse(s) for a, s in sources.items()}
    types = {a: def_types(trees[a], a) for a in APPS}
    table = {a: arms(trees[a], a) for a in APPS}
    shared = types[APPS[0]] & types[APPS[1]]
    agreed = sorted(t for t in shared if table[APPS[0]].get(t) == table[APPS[1]].get(t)
                    and table[APPS[0]].get(t))
    notes = sum(len(annotations(s)) for s in sources.values())
    print(f'reflow-parity: OK -- {len(shared)} object types in both applications, '
          f'{len(agreed)} of them reflowed and every one reflowed the same way '
          f'({", ".join(agreed)}), {notes} annotated divergence(s), none stale')
    return 0


if __name__ == '__main__':
    sys.exit(main())
