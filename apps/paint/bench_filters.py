#!/usr/bin/env python3
"""A benchmark for PAINTcanvas's filter engine, and the thing section J's
*new filter engine* box had none of.

    cd ~/src/just-a-collection-of-apps/apps/paint
    python3 bench_filters.py                 # the default 6 Mpx pass, human-readable
    python3 bench_filters.py --mpx 24        # a big-photo pass
    python3 bench_filters.py --json          # machine-readable, for a CI floor

**What it can and cannot settle.** X8's own new-features list (guide pp. 3-5)
claims "a new filter engine", which is a *comparative performance* claim: the
engine is faster than the one in X7. That comparison cannot be made here and
will not be made later, because making it needs a PhotoPlus binary to run
against, and the clean-room rule this app is built under (the published guide
is the spec; no Serif binaries) forbids one. So this file deliberately does not
pretend to decide the claim. What it measures is the half that is ours:

* **what our filter engine actually does**, in megapixels per second, per
  filter, on one synthetic image, so the register can carry a number instead of
  an adjective; and
* **a floor**, so the number cannot quietly rot. ``test_parity.py``'s
  ``test_filter_engine_benchmark_meets_the_interactive_floor`` runs the small
  preset and fails if the engine drops below it.

**Why these filters.** Every entry below is a module-level ``flt_*`` from
``paint.py`` -- the same callables the Filter menu, the Filter Gallery and the
filter *layers* of guide p. 48 all run. Benchmarking a private copy would
measure a thing the app does not use.

**Why a floor and not a target.** A wall-clock assertion inside a unit suite is
a flaky assertion if it is tight, so the floor is set about an order of
magnitude under what this machine measures. It is there to catch an engine that
has become unusable (an accidental per-pixel Python loop, a dropped NumPy fast
path), not to grade the hardware it ran on.
"""
import argparse
import json
import sys
import time

sys.path.insert(0, __file__.rsplit('/', 1)[0])

import paint as P                                                    # noqa: E402

#: name -> the callable under test, taking a Pillow RGBA image and returning one.
#: Parameters are mid-range: a radius of 1 benchmarks the call overhead, and a
#: radius of 50 benchmarks one pathological case, so neither says what the app
#: feels like in use.
BENCH_FILTERS = {
    'gaussian_blur': lambda: P.flt_gaussian(6.0),
    'unsharp_mask':  lambda: P.flt_unsharp(3.0),
    'median':        lambda: P.flt_median(5),
    'surface_blur':  lambda: P.flt_surface_blur(6, 20),
    'add_noise':     lambda: P.flt_add_noise(12, True, seed=1),
    'sharpen':       lambda: P.flt_sharpen,
    'soften':        lambda: P.flt_soften,
    'emboss':        lambda: P.flt_emboss,
    'find_edges':    lambda: P.flt_edges,
    'contour':       lambda: P.flt_contour,
}

#: Megapixels per second, below which a filter is not usable interactively on a
#: photograph and something has regressed. One floor for every filter, set from
#: the slowest of them (median, which is a genuine rank filter) and then divided
#: by ten -- see the module docstring on why it is deliberately slack.
INTERACTIVE_FLOOR_MPX_S = 0.5


def bench_image(mpx):
    """A synthetic RGBA test image of about `mpx` megapixels, 4:3, with real
    structure in it: flat fields, a hard edge and fine detail. A flat fill would
    let a filter that short-circuits on constant input look fast, and noise alone
    would punish the edge-preserving ones for the wrong reason."""
    import numpy as np
    side = int((mpx * 1e6 * 4 / 3) ** 0.5)
    w, h = side, int(side * 3 / 4)
    yy, xx = np.mgrid[0:h, 0:w]
    rgb = np.dstack([
        np.where(xx < w // 2, 40, 215).astype(np.uint8),              # a hard edge
        (128 + 96 * np.sin(xx / 9.0)).astype(np.uint8),                # fine detail
        np.full((h, w), 90, np.uint8),                                 # a flat field
    ])
    arr = np.dstack([rgb, np.full((h, w), 255, np.uint8)])
    return P.Image.fromarray(arr, 'RGBA')


def run_bench(mpx=6.0, repeats=1, only=None):
    """Time each filter over a `mpx`-megapixel image, `repeats` passes each, and
    return ``{'mpx': float, 'px': int, 'filters': {name: {...}}}``. Each filter's
    entry holds its best wall-clock `seconds` and the `mpx_s` that implies; the
    best of N, not the mean, because a slower pass only ever means the machine was
    doing something else too."""
    src = bench_image(mpx)
    px = src.width * src.height
    out = {'mpx': px / 1e6, 'px': px, 'width': src.width, 'height': src.height,
           'cv2': bool(P.HAS_CV2), 'filters': {}}
    for name, make in BENCH_FILTERS.items():
        if only and name not in only:
            continue
        fn = make()
        best = None
        for _ in range(max(1, repeats)):
            t0 = time.perf_counter()
            fn(src)
            dt = time.perf_counter() - t0
            best = dt if best is None else min(best, dt)
        out['filters'][name] = {'seconds': best, 'mpx_s': (px / 1e6) / best}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--mpx', type=float, default=6.0,
                    help='test image size in megapixels (default 6, a 3:2-ish photo)')
    ap.add_argument('--repeats', type=int, default=1, help='passes per filter; best wins')
    ap.add_argument('--json', action='store_true', help='machine-readable output')
    a = ap.parse_args(argv)
    r = run_bench(a.mpx, a.repeats)
    if a.json:
        print(json.dumps(r, indent=2))
        return 0
    print(f'PAINTcanvas {P.VERSION} filter engine — {r["width"]}x{r["height"]} '
          f'({r["mpx"]:.1f} Mpx), OpenCV {"yes" if r["cv2"] else "no"}')
    print(f'{"filter":<16}{"seconds":>10}{"Mpx/s":>10}')
    for name, m in sorted(r['filters'].items(), key=lambda kv: -kv[1]['mpx_s']):
        print(f'{name:<16}{m["seconds"]:>10.3f}{m["mpx_s"]:>10.1f}')
    slow = min(r['filters'].items(), key=lambda kv: kv[1]['mpx_s'])
    print(f'\nslowest: {slow[0]} at {slow[1]["mpx_s"]:.1f} Mpx/s '
          f'(floor {INTERACTIVE_FLOOR_MPX_S} Mpx/s)')
    print('This measures OUR engine. X8\'s "new filter engine" is a claim against '
          'X7, and\nneeds a PhotoPlus binary to settle — which the clean room forbids.')
    return 0 if slow[1]['mpx_s'] >= INTERACTIVE_FLOOR_MPX_S else 1


if __name__ == '__main__':
    sys.exit(main())
