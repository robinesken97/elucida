# openNMR in Elucida

Plot and look of the NMR evaluation come from openNMR (https://github.com/jonathandip/openNMR), version 0.1.1,
commit `87a4d05da8f15ff3897ed79af6a4f058362a4019`, folder `apps/desktop`, dual licensed MIT or Apache-2.0
(`LICENSE-MIT`, `LICENSE-APACHE`). Not affiliated with openNMR.

What Elucida does differently:

- `src/elucida/` is ours: `Shell.svelte` replaces `App.svelte` (files, projects, export and undo belong to Elucida),
  `bridge.ts` replaces the Rust core. Every number is calculated by `elucida/tabs/nmr_web.py` and the modules behind it.
- `src/Plot.svelte` and `src/tools.ts`: texts in German and English, decimal point in all number fields, zoom with Ctrl,
  reference values from Elucida, no automatic names for impurities, confirmed signals marked, no baseline through points.
- `src/App.svelte`, `src/preview/` and the parts only they use are kept to follow changes upstream; they are not built.

Build: `python tools/build_nmr.py` (Node 22 or newer) writes `assets/opennmr`.
