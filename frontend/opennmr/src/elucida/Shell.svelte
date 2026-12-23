<script lang="ts">
  /** The evaluation of one's own 1D spectra: openNMR's plot and look, Elucida's state. Nothing is worked out or kept
   *  here but what is being pointed at; every change is a command, and the answer is the whole state again. */
  import { onMount, tick } from 'svelte';
  import {
    Activity,
    ArrowRight,
    Brackets,
    Check,
    ChevronDown,
    ClipboardCopy,
    Crosshair,
    Eraser,
    FolderPlus,
    Maximize2,
    Minus,
    MousePointer2,
    MousePointerClick,
    PanelLeft,
    PanelRight,
    PenLine,
    Plus,
    ScanLine,
    Sigma,
    SlidersHorizontal,
    Tag,
    Target,
    Trash2,
    UnfoldVertical,
    WandSparkles,
    ZoomIn,
  } from '@lucide/svelte';
  import { classOf } from '../analysis';
  import { isEditable, isMac, windowOpen } from '../keys';
  import Menu, { type MenuItem } from '../Menu.svelte';
  import MoleculeView from '../MoleculeView.svelte';
  import { CLASSES, splittingsOf } from '../multiplets';
  import Plot from '../Plot.svelte';
  import Plot2D from '../Plot2D.svelte';
  import { ACS_1996 } from '../structure';
  import { AXIS_LABEL, pressZoom, toolHint, type Tool } from '../tools';
  import { DEFAULT_STACK_ANGLE, PALETTE, type Adjustment, type Moved } from '../traces';
  import type { Axis } from '../view';
  import { host, invoke } from './bridge';
  import Look from './Look.svelte';
  import { setTexts, t } from './i18n.svelte';
  import type { Boot, Plane, Side, Signal, State, Traces } from './state';

  type Stage = 'proc' | 'multiplets' | 'peaks' | 'integrals';
  const NOTICE_MS = 7000;
  const command = isMac ? '⌘' : 'Ctrl+';
  /** A broad singlet is a class of its own in a report, though it splits like any other. */
  const KINDS = [CLASSES[0], 'br s', ...CLASSES.slice(1)];
  const splits = (kind: string) => splittingsOf(kind.replace(/^br /, ''));

  let S = $state.raw<State>();
  let dark = $state(false);
  let pages = $state<[string, string][]>([]);
  let failed = $state('');
  let notice = $state('');
  let noticeTimer: ReturnType<typeof setTimeout> | undefined;

  let stage = $state<Stage>('proc');
  let mode = $state<Tool>('pointer');
  let zoomAxis = $state<Axis>('x');
  let panAxis = $state<Axis>('xy');
  let crosshair = $state(false);
  let noiseFactor = $state(10);
  let listOpen = $state(true);
  let panelOpen = $state(true);
  let showLabels = $state(true);
  let showIntegrals = $state(true);
  let showMultiplets = $state(true);
  let showSimulation = $state(true);
  let readout = $state('');
  let shifts = $state<Record<number, Partial<Record<Moved, number>>>>({});
  let display = $state<Record<number, Adjustment>>({});
  let plot = $state<ReturnType<typeof Plot>>();

  /** The signal being worked on. */
  let picked = $state<string>();
  let armed = $state<number[]>([]);
  let hoverSignal = $state<number>();
  let hoverAtom = $state<number>();
  /** What is being typed for the picked signal, until it can be tried on the spectrum. */
  let draft = $state<{ uid: string; kind: string; js: string }>();

  const doc = $derived(S?.doc ?? undefined);
  const plane = $derived<Plane | undefined>(S?.plane ?? undefined);
  /** What stands at the edges of a 2D: one's own 1D spectra where there are any. */
  const beside = $derived.by<[Side | 'own' | undefined, Side | 'own' | undefined]>(() => {
    const el = plane?.el;
    if (!el || el.traces === 'off') return [undefined, undefined];
    return [el.sides[0] ?? 'own', el.sides[1] ?? 'own'];
  });
  const TRACES: Traces[] = ['1d', 'proj', 'off'];
  /** The part of the 2D on screen, which the search and the figure can take over. */
  let planeView: [[number, number], [number, number]] | undefined;
  let hoverCross = $state<number>();
  let markCross = $state<number>();
  const signals = $derived(doc?.el.signals ?? []);
  /** What the plot gets: the pattern of splitting and J lies only over the signal being worked on. */
  const shown = $derived(
    doc && {
      ...doc,
      marks: doc.marks?.map((m) => ({ ...m, name: m.name && chem(m.name) })),
      analysis: {
        ...doc.analysis,
        multiplets: doc.analysis.multiplets.map((m) => ({ ...m, shape: stage === 'multiplets' && m.uid === picked })),
      },
    },
  );
  const at = $derived(signals.findIndex((s) => s.uid === picked));
  const signal = $derived<Signal | undefined>(signals[at]);
  const threshold = $derived((doc?.noise ?? 0) * noiseFactor);
  const kind = $derived(draft && draft.uid === signal?.uid ? draft.kind : (signal?.kind ?? ''));
  const js = $derived(draft && draft.uid === signal?.uid ? draft.js : (signal?.js ?? ''));
  /** Couplings the class asks for and does not have yet. */
  const missing = $derived(
    draft && draft.uid === signal?.uid ? (splits(kind)?.length ?? 0) - countJ(js) : 0,
  );
  const settled = (s: Signal) => s.status === 'confirmed' || s.status === 'taken';
  const stages = $derived<[Stage, string, boolean][]>([
    ['proc', t('nmrw_stage_proc'), !!doc && doc.el.phase.ok && doc.el.ref.ok],
    ...((doc?.el.proton === false
      ? [['peaks', t('nmrw_stage_peaks'), !!doc?.el.peaks_ok]]
      : []) as [Stage, string, boolean][]),
    ['multiplets', t('nmrw_stage_mult'), signals.length > 0 && signals.every(settled)],
    ['integrals', t('nmrw_stage_int'), false],
    ...((doc?.el.proton === false
      ? []
      : [['peaks', t('nmrw_stage_peaks'), false]]) as [Stage, string, boolean][]),
  ]);
  const own = $derived((S?.rows ?? []).filter((r) => r.own));
  const others = $derived((S?.rows ?? []).filter((r) => !r.own));
  const assigned = $derived(
    Object.fromEntries(signals.flatMap((s) => s.atoms.map((a) => [a, s.pos]))),
  );
  const marked = $derived.by(() => {
    const atom = hoverAtom;
    if (atom === undefined) return stage === 'multiplets' && at >= 0 ? at : undefined;
    const i = signals.findIndex((s) => s.atoms.includes(atom));
    return i < 0 ? undefined : i;
  });
  const armedH = $derived(armed.reduce((n, i) => n + (S?.molecule?.atoms[i]?.h ?? 0), 0));
  const pickedH = $derived(
    (signal?.atoms ?? []).reduce((n, i) => n + (S?.molecule?.atoms[i]?.h ?? 0), 0),
  );
  /** The next thing to do, said once, at the foot, next to what it leads to. */
  const next = $derived.by<[Stage | 'use', string] | undefined>(() => {
    if (!doc) return;
    if (!doc.el.phase.ok) return ['proc', t('nmrw_next_phase')];
    if (!doc.el.ref.ok) return ['proc', t('nmrw_next_ref')];
    if (!signals.length && doc.el.proton) return ['multiplets', t('nmrw_next_find')];
    if (!doc.el.scaled && doc.el.integrals && signals.length)
      return ['multiplets', t('nmrw_next_scale', { el: doc.el.symbol })];
    if (!doc.el.proton && doc.analysis.peaks.length && !doc.el.peaks_ok)
      return ['peaks', t('nmrw_next_peaks')];
    if (S?.line?.open) return ['multiplets', t('nmrw_next_confirm', { n: S.line.open })];
    // Its switch stands with the list of spectra on the figure page, nowhere else.
    if (pages.length && S?.line?.html && !S.line.use) return ['use', t('nmrw_next_use')];
    return;
  });

  /** CDCl3 as it is written: digits after a letter lowered. */
  const chem = (text: string) =>
    text.replace(/(?<=[A-Za-z)])\d+/g, (d) => [...d].map((c) => '₀₁₂₃₄₅₆₇₈₉'[+c]).join(''));
  /** Height of peak `i` in percent of the highest peak in the list. */
  const share = (i: number) => {
    const all = doc?.peakIntensities ?? [];
    const top = Math.max(...all.map((v) => Math.abs(v ?? 0)));
    const part = (100 * Math.abs(all[i] ?? 0)) / top;
    return !(part > 0) ? '–' : part < 1 ? '< 1' : part.toFixed(0);
  };
  const raised = (nucleus: string) =>
    nucleus.replace(/^\d+/, (d) => [...d].map((c) => '⁰¹²³⁴⁵⁶⁷⁸⁹'[+c]).join(''));
  const minus = (text: string) => text.replace(/(?<=[\s(]|^)-(?=\d)/g, '−');

  function countJ(text: string) {
    return text.split(/[;,\s]+/).filter((x) => Number(x) > 0).length;
  }

  function say(text: string) {
    notice = text;
    clearTimeout(noticeTimer);
    noticeTimer = setTimeout(() => (notice = ''), NOTICE_MS);
  }

  /** Sends a command; what goes wrong is said, never swallowed. */
  async function run(cmd: string, args: Record<string, unknown> = {}) {
    try {
      failed = '';
      return await invoke(cmd, args);
    } catch (e) {
      failed = e instanceof Error ? e.message : String(e);
    }
  }

  function look(b: Boot) {
    const root = document.documentElement;
    setTexts(b.texts);
    dark = b.dark;
    pages = b.pages ?? [];
    root.lang = b.lang;
    root.dataset.theme = b.dark ? 'dark' : 'light';
    for (const [name, value] of Object.entries(b.colors)) root.style.setProperty(name, value);
  }

  function take(state: State) {
    const before = S?.doc?.el.uid ?? S?.plane?.el.uid;
    const now = state.doc?.el.uid ?? state.plane?.el.uid;
    S = state;
    if (state.told) say(state.told);
    if (now !== before) {
      hoverCross = markCross = undefined;
      picked = undefined;
      armed = [];
      shifts = {};
      display = {};
      mode = 'pointer';
      zoomAxis = state.plane ? 'xy' : 'x';
      stage = state.doc && state.doc.el.phase.ok && state.doc.el.ref.ok ? 'multiplets' : 'proc';
      const first = state.doc?.nucleus === '1H' ? [12.5, -0.5] : state.doc?.el.range;
      if (first) void tick().then(() => plot?.showRange(first[0], first[1], 0, true));
    }
    if (picked && !state.doc?.el.signals.some((s) => s.uid === picked)) picked = undefined;
    if (draft && !state.doc?.el.signals.some((s) => s.uid === draft?.uid)) draft = undefined;
  }

  function choose(s: Signal | undefined, show = false) {
    picked = s?.uid;
    draft = undefined;
    if (!s) return;
    stage = 'multiplets';
    if (show) plot?.showRange(s.hi, s.lo);
  }

  /** To where the next step is taken: the stage, and there the first signal still open. */
  function go(where: Stage | 'use') {
    if (where === 'use') return void run('figure', { page: 'spectra' });
    stage = where;
    panelOpen = true;
    if (where === 'multiplets' && !signal) choose(signals.find((s) => !settled(s)), true);
  }

  /** The next signal after the picked one that still wants a decision. */
  const following = () =>
    [...signals.slice(at + 1), ...signals.slice(0, at)].find((s) => !settled(s));

  async function confirm() {
    if (!signal || settled(signal) || missing > 0) return;
    const open = following();
    await run('confirm', { uid: signal.uid });
    if (open && !failed) choose(open, true);
  }

  async function drop() {
    if (!signal) return;
    const open = following();
    await run('remove', { kind: 'multiplet', index: at });
    if (open && !failed) choose(open, true);
  }

  /** Class and couplings go to the spectrum together, once the class has all of its couplings. */
  function tryPattern(change: { kind?: string; js?: string }) {
    if (!signal) return;
    draft = { uid: signal.uid, kind, js, ...change };
    const wanted = splits(draft.kind)?.length;
    if (wanted !== undefined && countJ(draft.js) < wanted) return;
    const { uid } = draft;
    const send = { uid, kind: draft.kind, js: wanted === 0 ? '' : draft.js };
    void run('fit', send).then(() => {
      if (!notice) draft = undefined;
    });
  }

  function pickAtom(atom: number) {
    const mol = S?.molecule;
    if (!mol) return;
    const group = classOf(mol, atom);
    if (stage === 'multiplets' && signal) void run('atoms', { uid: signal.uid, atoms: group });
    else armed = armed.includes(atom) ? [] : group;
  }

  function assignArmed(index: number) {
    const s = signals[index];
    if (!s || !armed.length) return;
    void run('atoms', { uid: s.uid, atoms: armed });
    armed = [];
  }

  /** Keeps the row of the picked signal in sight. */
  function seen(row: HTMLElement, on: boolean) {
    // After the card below has taken its room.
    const show = (is: boolean) => is && setTimeout(() => row.scrollIntoView({ block: 'nearest' }), 40);
    show(on);
    return { update: show };
  }

  /** What a drag or a click does, typed in: for whoever works without a mouse, and for a range that must be exact. */
  let typedFrom = $state('');
  let typedTo = $state('');
  const ppmOf = (text: string) => (text.trim() ? Number(text.trim().replace(',', '.').replace('−', '-')) : NaN);
  function takeTyped(one: boolean) {
    const from = ppmOf(typedFrom);
    const to = one ? from : ppmOf(typedTo);
    if (!Number.isFinite(from) || !Number.isFinite(to) || (!one && from === to)) {
      failed = t('nmrw_typed_bad');
      return;
    }
    failed = '';
    // Ten hertz either side: the line meant, not its neighbour.
    const near = 10 / (doc?.frequencyMhz || 500);
    if (mode === 'reference') plot?.nameLine(from, near);
    else if (mode === 'peakByPeak')
      void run('peak', { ppm: from, exact: false, radius: Math.round(near / Math.abs(doc?.deltaPpm || 1)) });
    else {
      void run('range', { tool: mode, from, to, threshold });
      if (mode !== 'integrate') mode = 'pointer';
    }
    typedFrom = typedTo = '';
  }

  const press = (key: string, init: KeyboardEventInit = {}) =>
    window.dispatchEvent(new KeyboardEvent('keydown', { key, ...init }));

  /** The height again, with room for the names just written. */
  const fit = () => setTimeout(() => plot?.fitHeight(), 60);

  const addItems = $derived<MenuItem[]>([
    { label: t('nmrw_add_topspin'), run: () => run('add', { kind: 'topspin' }) },
    { label: t('nmrw_add_mnova'), run: () => run('add', { kind: 'mnova' }) },
  ]);

  // The panel follows the tool in hand.
  $effect(() => {
    if (mode === 'integrate') stage = 'integrals';
    else if (mode === 'multiplet') stage = 'multiplets';
    else if (mode === 'peaks' || mode === 'peakByPeak') stage = 'peaks';
    else if (mode === 'reference') stage = 'proc';
  });

  onMount(() => {
    void host
      .then(async (h) => {
        h.boot.connect((raw) => look(JSON.parse(raw) as Boot));
        h.state.connect((raw) => take(JSON.parse(raw) as State));
        look(await invoke<Boot>('boot'));
        take(await invoke<State>('state'));
      })
      .catch((e) => (failed = String(e)));
    const onkey = (e: KeyboardEvent) => {
      if (isEditable(e.target) || windowOpen()) return;
      const cmd = e.ctrlKey || e.metaKey;
      const key = e.key.toLowerCase();
      if (cmd && key === 'z') void run(e.shiftKey ? 'redo' : 'undo');
      else if (cmd && key === 'y') void run('redo');
      else if (e.key === 'Escape' && armed.length) armed = [];
      else if (
        e.key === 'Enter' &&
        mode === 'pointer' &&
        stage === 'multiplets' &&
        !(e.target instanceof HTMLButtonElement) &&
        !document.querySelector('.tool-bar')
      )
        void confirm();
      else return;
      e.preventDefault();
    };
    window.addEventListener('keydown', onkey, true);
    return () => window.removeEventListener('keydown', onkey, true);
  });
</script>

{#snippet typed()}
  {#if mode === 'multiplet' || mode === 'peaks' || mode === 'integrate' || mode === 'reference' || mode === 'peakByPeak'}
    {@const one = mode === 'reference' || mode === 'peakByPeak'}
    <form
      class="typed"
      onsubmit={(e) => {
        e.preventDefault();
        takeTyped(one);
      }}
    >
      <label for="t-from">{t(one ? 'nmrw_typed_at' : 'nmrw_pl_from')}</label>
      <input id="t-from" inputmode="decimal" title={t(one ? 'nmrw_typed_at_tip' : 'nmrw_typed_tip')} bind:value={typedFrom} />
      {#if !one}
        <label for="t-to">{t('nmrw_pl_to')}</label>
        <input id="t-to" inputmode="decimal" title={t('nmrw_typed_tip')} bind:value={typedTo} />
      {/if}
      <span>ppm</span>
      <button class="icon" type="submit" title={t('nmrw_typed_ok')} aria-label={t('nmrw_typed_ok')}><Check size={16} /></button>
    </form>
  {/if}
{/snippet}

{#snippet places(own: number)}
  <div class="grid pad">
    <label for="f-digits" title={t('nmrx_digits_tip')}>{t('nmrx_digits')}</label>
    <select
      id="f-digits"
      title={t('nmrx_digits_tip')}
      value={own}
      onchange={(e) => run('digits', { n: Number(e.currentTarget.value) })}
    >
      <option value={-1}>{t('auto')}</option>
      {#each [0, 1, 2, 3] as n (n)}<option value={n}>{n}</option>{/each}
    </select>
  </div>
{/snippet}

{#snippet use(on: boolean, released: boolean, why: string)}
  <label class="use" title={why || t('nmrw_use_tip')}>
    <input type="checkbox" checked={on} onchange={(e) => run('use', { on: e.currentTarget.checked })} />
    <span
      >{t('nmrw_use')}<small class:ok={released}>{released ? t('nmrw_released') : on ? why : ''}</small></span
    >
  </label>
{/snippet}

{#snippet done(ok: boolean)}
  <span class="done" class:ok aria-hidden="true">{#if ok}<Check size={12} strokeWidth={3} />{/if}</span>
{/snippet}

{#snippet viewTools(fitTip: string)}
  <button
    class="ghost tool"
    aria-pressed={mode === 'pointer'}
    title={`${t('nmrw_select_tip')} (Esc)`}
    onclick={() => (mode = 'pointer')}><MousePointer2 size={16} /> {t('nmrw_select')}</button
  >
  <button
    class="ghost tool"
    aria-pressed={mode === 'zoom'}
    title={`${t('nmrw_zoom_tip')} (Z)`}
    onclick={() => ([mode, zoomAxis] = pressZoom(mode, zoomAxis, plane ? 'xy' : 'x'))}
    ><ZoomIn size={16} /> {t('nmrw_zoom')} {AXIS_LABEL[zoomAxis]}</button
  >
  <button
    class="icon"
    title={`${t('nmrw_full')} (F)`}
    aria-label={t('nmrw_full')}
    onclick={() => press('f')}><Maximize2 size={16} /></button
  >
  <button
    class="icon"
    title={`${fitTip} (H)`}
    aria-label={fitTip}
    onclick={() => press('h')}><UnfoldVertical size={16} /></button
  >
  <button
    class="icon"
    aria-pressed={crosshair}
    title={`${t('nmrw_cross')} (C)`}
    aria-label={t('nmrw_cross')}
    onclick={() => (crosshair = !crosshair)}><Crosshair size={16} /></button
  >
{/snippet}

<div class="app">
  <header class="toolbar" class:tall={pages.length > 0}>
    <div class="tablist" role="tablist" aria-label={t('nmrw_stages')}>
      {#each plane ? [] : stages as [id, name, ok] (id)}
        <button role="tab" aria-selected={stage === id} onclick={() => (stage = id)}
          >{name}{#if ok}{@render done(true)}{/if}</button
        >
      {/each}
      {#if plane}
        <strong class="what"
          >{raised(plane.nuclei[0])}/{raised(plane.nuclei[1])} {plane.el.kind}</strong
        >
      {/if}
    </div>
    <span class="spacer"></span>
    {#if !pages.length}
      <button class="ghost" title={t('nmrw_figure_tip')} onclick={() => run('figure')}
        >{t('nmrw_figure')} <ArrowRight size={16} /></button
      >
      <span class="separator"></span>
    {/if}
    <button
      class="icon"
      aria-pressed={listOpen}
      title={t('nmrw_list_toggle')}
      aria-label={t('nmrw_list_toggle')}
      onclick={() => (listOpen = !listOpen)}><PanelLeft size={17} /></button
    >
    <button
      class="icon"
      aria-pressed={panelOpen}
      title={t('nmrw_panel_toggle')}
      aria-label={t('nmrw_panel_toggle')}
      onclick={() => (panelOpen = !panelOpen)}><PanelRight size={17} /></button
    >
    {#if pages.length}
      <div class="pages" role="group" aria-label={pages.map((p) => p[1]).join(' / ')}>
        {#each pages as [page, name], i (page)}
          <button aria-pressed={i === 0} onclick={() => i && run('figure', { page })}
            ><span data-name={name}>{name}</span></button
          >
        {/each}
      </div>
    {/if}
  </header>

  {#if failed}
    <div class="errors" role="alert">
      <span>{failed}</span>
      <button class="ghost" onclick={() => (failed = '')}>{t('nmrw_ok')}</button>
    </div>
  {/if}

  {#if doc}
    {@const el = doc.el}
    <div class="ribbon" role="tabpanel">
      {#if stage === 'proc'}
        <button
          class="ghost"
          title={t('nmrw_phase_auto_tip')}
          disabled={!el.phase.auto || el.phase.busy}
          onclick={() => run('suggest_phase')}
          ><WandSparkles size={16} /> {t(el.phase.busy ? 'nmrw_phase_busy' : 'nmrw_phase_auto')}</button
        >
        <button
          class="ghost"
          title={t('nmrw_phase_hand_tip')}
          disabled={!el.phase.can}
          onclick={() => press('P', { shiftKey: true })}
          ><SlidersHorizontal size={16} /> {t('nmrw_phase_hand')}</button
        >
        <span class="separator"></span>
        <button
          class="ghost tool"
          aria-pressed={mode === 'reference'}
          title={t('nmrw_ref_click_tip')}
          onclick={() => (mode = mode === 'reference' ? 'pointer' : 'reference')}
          ><Target size={16} /> {t('nmrw_ref_click')}</button
        >
      {:else if stage === 'multiplets'}
        {#if el.can_suggest}
          <button
            class={signals.length ? 'ghost' : 'primary'}
            title={t('nmrw_mult_auto_tip')}
            onclick={() => run('suggest', { kind: 'multiplets' }).then(fit)}
            ><WandSparkles size={16} /> {t('nmrw_mult_auto')}</button
          >
        {/if}
        <button
          class="ghost tool"
          aria-pressed={mode === 'multiplet'}
          title={t('nmrw_mult_mark_tip')}
          onclick={() => (mode = mode === 'multiplet' ? 'pointer' : 'multiplet')}
          ><Brackets size={16} /> {t('nmrw_mult_mark')}</button
        >
        <button
          class="ghost"
          disabled={!signals.length}
          title={t('nmrw_mult_clear_tip')}
          onclick={() => run('clear', { kind: 'multiplet' })}
          ><Eraser size={16} /> {t('nmrw_clear')}</button
        >
      {:else if stage === 'peaks'}
        <button
          class={doc.analysis.peaks.length ? 'ghost' : 'primary'}
          title={t(el.proton ? 'nmrw_peaks_auto_tip_h' : doc.nucleus === '13C' ? 'nmrw_peaks_auto_tip' : 'nmrw_peaks_auto_tip_x')}
          onclick={() => run('suggest', { kind: 'peaks' }).then(fit)}
          ><WandSparkles size={16} /> {t('nmrw_peaks_auto')}</button
        >
        <button
          class="ghost tool"
          aria-pressed={mode === 'peaks'}
          title={t('nmrw_peaks_range_tip')}
          onclick={() => (mode = mode === 'peaks' ? 'pointer' : 'peaks')}
          ><ScanLine size={16} /> {t('nmrw_peaks_range')}</button
        >
        <button
          class="ghost tool"
          aria-pressed={mode === 'peakByPeak'}
          title={`${t('nmrw_peaks_one_tip')} (${command}K)`}
          onclick={() => (mode = mode === 'peakByPeak' ? 'pointer' : 'peakByPeak')}
          ><MousePointerClick size={16} /> {t('nmrw_peaks_one')}</button
        >
        <button
          class="ghost"
          disabled={!doc.analysis.peaks.length}
          title={t('nmrw_peaks_clear_tip')}
          onclick={() => run('clear', { kind: 'peak' })}
          ><Eraser size={16} /> {t('nmrw_clear')}</button
        >
      {:else}
        <button
          class="ghost tool"
          aria-pressed={mode === 'integrate'}
          title={t('nmrw_int_mark_tip')}
          onclick={() => (mode = mode === 'integrate' ? 'pointer' : 'integrate')}
          ><Sigma size={16} /> {t('nmrw_int_mark')}</button
        >
      {/if}
      {@render typed()}
      <span class="spacer"></span>
      {@render viewTools(t('nmrw_fit'))}
    </div>
  {:else if plane}
    <div class="ribbon">
      <button
        class={plane.peaks.length ? 'ghost' : 'primary'}
        title={t('nmrw_2d_find_tip')}
        onclick={() => planeView && run('cross_suggest', { view: planeView })}
        ><WandSparkles size={16} /> {t('nmrw_2d_find')}</button
      >
      <button
        class="ghost tool"
        aria-pressed={mode === 'peakByPeak'}
        title={`${t('nmrw_2d_one_tip')} (${command}K)`}
        onclick={() => (mode = mode === 'peakByPeak' ? 'pointer' : 'peakByPeak')}
        ><MousePointerClick size={16} /> {t('nmrw_peaks_one')}</button
      >
      <button
        class="ghost"
        disabled={!plane.peaks.length}
        title={t('nmrw_2d_clear_tip')}
        onclick={() => run('cross_clear')}><Eraser size={16} /> {t('nmrw_clear')}</button
      >
      <span class="separator"></span>
      <span class="label" title={t('nmrw_2d_level_tip')}>{t('nmrw_2d_level')}</span>
      <button
        class="icon"
        title={`${t('nmrw_2d_less')} (−)`}
        aria-label={t('nmrw_2d_less')}
        onclick={() => press('-')}><Minus size={16} /></button
      >
      <button
        class="icon"
        title={`${t('nmrw_2d_more')} (+)`}
        aria-label={t('nmrw_2d_more')}
        onclick={() => press('+')}><Plus size={16} /></button
      >
      <span class="spacer"></span>
      {@render viewTools(t('nmrw_2d_fit'))}
    </div>
  {/if}

  <div class="body">
    {#if listOpen && S}
      <aside class="list">
        <header class="head">
          <h2>{t('nmrw_spectra')}</h2>
          <Menu items={addItems} title={t('nmrw_add_tip')} label={t('nmrw_add')}>
            <FolderPlus size={16} /> <ChevronDown size={13} />
          </Menu>
        </header>
        <div class="rows">
          {#each own as r (r.uid)}
            <button
              class="row"
              class:both={r.nucleus.includes('/')}
              class:current={r.current}
              aria-current={r.current ? 'true' : undefined}
              title={r.name}
              onclick={() => run('select', { uid: r.uid })}
            >
              <strong>{r.nucleus}</strong>
              <span class="where"><span>{r.name}</span><small>{chem(r.solvent)}</small></span>
              {#if r.si}<span class="chip" class:ok={r.ready}>SI</span>{/if}
            </button>
          {/each}
          {#if others.length}
            <h3>{t('nmrw_others')}</h3>
            {#each others as r (r.uid)}
              <button class="row" title={r.name} onclick={() => run('select', { uid: r.uid })}>
                <strong>{r.nucleus}</strong>
                <span class="where"><span>{r.name}</span><small>{r.kind}</small></span>
              </button>
            {/each}
          {/if}
        </div>
        <section class="structure" aria-label={t('nmrw_structure')}>
          {#if S.molecule}
            <MoleculeView
              molecule={S.molecule}
              style={ACS_1996}
              mine={stage === 'multiplets' ? (signal?.atoms ?? []) : []}
              linked={hoverSignal === undefined ? [] : (signals[hoverSignal]?.atoms ?? [])}
              {assigned}
              {armed}
              onpick={doc?.el.proton ? pickAtom : undefined}
              onhover={(atom) => (hoverAtom = atom)}
            />
            {#if doc?.el.proton}
              <p>
                {armed.length
                  ? t('nmrw_armed', { n: armedH })
                  : signal && stage === 'multiplets'
                    ? t('nmrw_assign_hint', { pos: signal.pos })
                    : t('nmrw_assign_first')}
              </p>
            {/if}
          {:else}
            <p>{t(S.drawn ? 'nmrw_structure_image' : 'nmrw_structure_none')}</p>
            <button class="ghost" onclick={() => run('draw_structure')}
              ><PenLine size={15} /> {t('nmrw_structure_draw')}</button
            >
          {/if}
        </section>
      </aside>
    {/if}

    <div class="plots">
      {#if doc}
        <div class="draw-strip">
          <span class="title"
            >{raised(doc.nucleus)} · {Math.round(
              doc.frequencyMhz,
            )} MHz · {chem(doc.solvent ?? '')}</span
          >
          <span class="spacer"></span>
          <span class="readout">{readout}</span>
          <button
            class="ghost"
            aria-pressed={showMultiplets}
            title={t('nmrw_show_mult')}
            onclick={() => (showMultiplets = !showMultiplets)}
            ><Brackets size={14} /> {t('nmrw_stage_mult')}</button
          >
          <button
            class="ghost"
            aria-pressed={showIntegrals}
            title={t('nmrw_show_int')}
            onclick={() => (showIntegrals = !showIntegrals)}
            ><Sigma size={14} /> {t('nmrw_stage_int')}</button
          >
          <button
            class="ghost"
            aria-pressed={showLabels}
            title={t('nmrw_show_peaks')}
            onclick={() => (showLabels = !showLabels)}
            ><Tag size={14} /> {t('nmrw_stage_peaks')}</button
          >
          <button
            class="ghost"
            aria-pressed={showSimulation}
            title={t('nmrw_show_sim_tip')}
            onclick={() => (showSimulation = !showSimulation)}
            ><Activity size={14} /> {t('nmrw_show_sim')}</button
          >
          <Look look={doc.el.look} own={doc.el.look_own} {run} />
        </div>
        <div class="tool-lane">
          {#if notice || (mode !== 'pointer' && toolHint(mode, true))}
            <div class="tool-hint" role="status">
              <span>{notice || toolHint(mode, true)}</span>
              {#if !notice}
                <button class="ghost" onclick={() => (mode = 'pointer')}>{t('nmrw_done')}</button>
              {/if}
            </div>
          {/if}
        </div>
        <main>
          <Plot
            bind:this={plot}
            docs={[shown ?? doc]}
            active={shown ?? doc}
            stack="overlay"
            palette={dark ? PALETTE.dark : PALETTE.light}
            colorOverrides={{ [doc.id]: doc.el.look.shown.curve }}
            look={{
              peaks: doc.el.look.shown.labels,
              brackets: doc.el.look.shown.integrals,
              integrals: doc.el.look.shown.values,
              solvent: doc.el.look.shown.solvent,
              axis: doc.el.look.shown.axis,
            }}
            multipletLabel="kind"
            names={{}}
            {threshold}
            axisTitle={`δ ${raised(doc.nucleus)} (ppm)`}
            baselineAt={0.12}
            onerror={(message) => (failed = message)}
            onphase={(phase) => void run('phase', { phase })}
            onrange={(tool, from, to) => {
              void run('range', { tool, from, to, threshold });
              if (tool !== 'integrate') mode = 'pointer';
            }}
            onpickpoint={(ppm, exact, radius) => void run('peak', { ppm, exact, radius })}
            onpickvalue={() => undefined}
            onopenmultiplet={(index) => choose(signals[index])}
            onhovermultiplet={(index) => (hoverSignal = index)}
            onassign={assignArmed}
            {marked}
            armed={armed.length > 0}
            {shifts}
            onshift={(id, what, dy) => (shifts = { ...shifts, [id]: { ...shifts[id], [what]: dy } })}
            onmove={(what, index, from, to) => void run('move', { kind: what, index, from, to })}
            {display}
            onmovetrace={() => undefined}
            onscaletrace={() => undefined}
            onthreshold={(factor) => (noiseFactor = factor)}
            showAll={false}
            {showLabels}
            snap
            showCurves={showIntegrals && stage === 'integrals'}
            {showMultiplets}
            {showIntegrals}
            {showSimulation}
            decimals={doc.el.digits}
            angle={DEFAULT_STACK_ANGLE}
            autoScale={false}
            adjusting={false}
            clipped={false}
            onactivate={() => undefined}
            onreference={(from, to) => {
              void run('reference', { from, to });
              mode = 'pointer';
            }}
            onremove={(what, index) => void run('remove', { kind: what, index })}
            onlabelpeak={() => undefined}
            onreadout={(text) => (readout = text)}
            bind:mode
            bind:zoomAxis
            bind:panAxis
            bind:crosshair
          />
        </main>
        {#if S?.line}
          {@const line = S.line}
          <footer class="line">
            <div class="text">
              {#if line.html}
                <!-- eslint-disable-next-line svelte/no-at-html-tags -- written by Elucida, markup escaped there -->
                <p class="si">{@html line.html}</p>
              {:else}
                <p class="hint">{t('nmrw_line_empty')}</p>
              {/if}
              {#each line.errs as e (e)}<p class="warn">{e}</p>{/each}
              {#if next}
                {@const [where, what] = next}
                <button class="next" onclick={() => go(where)}><ArrowRight size={14} /> {what}</button>
              {/if}
            </div>
            <button
              class="icon"
              title={t('nmrw_copy')}
              aria-label={t('nmrw_copy')}
              disabled={!line.html}
              onclick={() => run('copy')}><ClipboardCopy size={17} /></button
            >
            {#if !pages.length}{@render use(line.use, line.released, line.why)}{/if}
          </footer>
        {/if}
      {:else if plane}
        {@const el = plane.el}
        <div class="draw-strip">
          <span class="title"
            >{plane.frequenciesMhz.map((f) => Math.round(f)).join('/')} MHz{plane.solvent
              ? ` · ${chem(plane.solvent)}`
              : ''}</span
          >
          <span class="spacer"></span>
          <span class="readout">{readout}</span>
          <button
            class="ghost"
            aria-pressed={showLabels}
            title={t('nmrw_2d_show_cross')}
            onclick={() => (showLabels = !showLabels)}><Tag size={14} /> {t('nmrw_2d_cross')}</button
          >
          <Look
            look={el.look}
            own={el.look_own}
            names={plane.signed
              ? ['positive', 'negative', 'curve', 'labels']
              : ['positive', 'curve', 'labels']}
            {run}
          />
        </div>
        <div class="tool-lane">
          {#if notice}
            <div class="tool-hint" role="status"><span>{notice}</span></div>
          {/if}
        </div>
        <main>
          <div class="plane">
            <Plot2D
              doc={plane}
              projections={beside}
              tops={[el.sides[0]?.top, el.sides[1]?.top]}
              palette={[el.look.shown.positive, el.look.shown.negative]}
              ink={{
                axis: el.look.shown.axis,
                trace: el.look.shown.curve,
                labels: el.look.shown.labels,
                open: dark ? '#e0a030' : '#a8620a',
              }}
              range={el.range}
              level={el.level}
              digits={el.digits}
              decimals={2}
              confirmed={el.peaks_ok}
              showPeaks={showLabels}
              marked={markCross}
              onlevel={(level) => void run('plane_level', { level })}
              onview={(view) => (planeView = view)}
              onerror={(message) => (failed = message)}
              onreadout={(text) => (readout = text)}
              onpickpeak={(at, radius) => void run('cross_add', { at, radius })}
              onremovepeak={(index) => void run('cross_remove', { index })}
              onhoverpeak={(index) => (hoverCross = index)}
              bind:mode
              bind:zoomAxis
              bind:panAxis
              bind:crosshair
            />
          </div>
        </main>
        <footer class="line">
          <div class="text two-rows">
            <!-- eslint-disable-next-line svelte/no-at-html-tags -- written by Elucida, markup escaped there -->
            <p class="si">{@html el.caption}</p>
            <!-- Below the plot: above it lies the spectrum of F2. -->
            {#if mode !== 'pointer'}
              <p class="hint now" role="status">
                {mode === 'peakByPeak' ? t('nmrw_2d_hint') : toolHint(mode, true)}
                <button class="ghost" onclick={() => (mode = 'pointer')}>{t('nmrw_done')}</button>
              </p>
            {:else if plane.peaks.length && !el.peaks_ok}
              <button class="next" onclick={() => (panelOpen = true)}
                ><ArrowRight size={14} /> {t('nmrw_2d_next')}</button
              >
            {/if}
          </div>
          {#if !pages.length}{@render use(el.use, el.released, el.why)}{/if}
        </footer>
      {:else if S}
        <div class="placeholder">
          <h2>{S.error ?? t('nmrw_no_spectrum')}</h2>
          <button class="primary" onclick={() => run('add', { kind: 'topspin' })}
            >{t('nmrw_add_topspin')}</button
          >
        </div>
      {/if}
    </div>

    {#if doc && panelOpen}
      {@const el = doc.el}
      <aside class="side">
        {#if stage === 'proc'}
          <section class="card">
            <h3>{t('nmrw_phase')} {@render done(el.phase.ok)}</h3>
            <p>{minus(el.phase.text)}</p>
            {#if !el.phase.ok}
              <button class="primary wide" onclick={() => run('confirm_phase')}
                ><Check size={16} /> {t('nmrw_phase_ok')}</button
              >
            {/if}
          </section>
          <section class="card">
            <h3>{t('nmrw_ref')} {@render done(el.ref.ok)}</h3>
            <p>{minus(el.ref.text)}</p>
            {#if el.ref.note}<p class="hint">{el.ref.note}</p>{/if}
            {#if !el.ref.ok}
              <button
                class={['wide', el.phase.ok && 'primary']}
                disabled={!el.ref.can}
                onclick={() => run('confirm_ref')}><Check size={16} /> {t('nmrw_ref_ok')}</button
              >
            {/if}
            {#if el.ref.scales.length}
              <select
                class="wide"
                aria-label={t('nmr_xi15')}
                title={t('nmr_xi15_tip')}
                value={el.ref.scale}
                onchange={(e) => run('ref_scale', { key: e.currentTarget.value })}
              >
                {#each [['', `${t('nmr_xi15')}: ${t('nmr_xi15_open')}`], ...el.ref.scales] as [key, name] (key)}<option value={key}
                    >{chem(name)}</option
                  >{/each}
              </select>
            {/if}
            {#if el.ref.unified}
              <button
                class="wide"
                disabled={!el.ref.can_unified}
                title={el.ref.why || t('nmrw_ref_xi_tip')}
                onclick={() => run('unified_ref')}
                >{t('nmrw_ref_xi')}</button
              >
            {/if}
          </section>
          <section class="card">
            <h3>{t('nmrw_baseline')}</h3>
            <select
              class="wide"
              aria-label={t('nmrw_baseline')}
              value={el.baseline.key}
              onchange={(e) => run('baseline', { key: e.currentTarget.value })}
            >
              {#each el.baseline.items as [key, name] (key)}<option value={key}>{name}</option>{/each}
            </select>
            {#if el.baseline.key === 'background'}<p class="hint">{t('nmrw_bl_background_note')}</p>{/if}
            {#if el.baseline.note}<p class="hint">{el.baseline.note}</p>{/if}
          </section>
          {#if el.window}
            {@const w = el.window}
            <section class="card">
              <h3>{t('nmrw_window')}</h3>
              <div class="grid">
                <label for="f-lb" title={t('nmr_def_lb_tip')}>{t('nmr_def_lb')}</label>
                <input
                  id="f-lb"
                  inputmode="decimal"
                  title={t('nmr_def_lb_tip')}
                  value={`${w.lb} Hz`}
                  onchange={(e) => {
                    const lb = parseFloat(e.currentTarget.value.replace(',', '.'));
                    if (lb >= 0) void run('window', { lb });
                    e.currentTarget.value = `${lb >= 0 ? lb : w.lb} Hz`;
                  }}
                />
                <label for="f-si" title={t('nmr_def_si_tip')}>{t('nmr_def_si')}</label>
                <select
                  id="f-si"
                  title={t('nmr_def_si_tip')}
                  value={w.si}
                  onchange={(e) => run('window', { si: Number(e.currentTarget.value) })}
                >
                  {#each w.sizes as n (n)}<option value={n}
                      >{n === w.std ? t('nmr_def_si_std', { n }) : n}</option
                    >{/each}
                </select>
              </div>
              <p class="hint">{w.note}</p>
              {#if w.own}
                <button class="wide" title={t('nmr_def_reset_tip')} onclick={() => run('window', { reset: true })}
                  >{t('nmr_def_reset')}</button
                >
              {/if}
            </section>
          {/if}
        {:else if stage === 'multiplets'}
          {#if signals.length}
            <div class="scroll">
            {@render places(el.digits_own)}
            <div class="table" role="table" aria-label={t('nmrw_stage_mult')}>
              <div class="tr th" role="row">
                <span role="columnheader">δ (ppm)</span><span role="columnheader">{t('nmrw_col_kind')}</span><span
                  role="columnheader"><i>J</i> (Hz)</span
                ><span role="columnheader" class="num">{el.integrals ? el.symbol : ''}</span
                ><span role="columnheader"><span class="sr-only">{t('nmrw_col_state')}</span></span>
              </div>
              {#each signals as s, i (s.uid)}
                <!-- The whole row answers the mouse, the button in it the keyboard. -->
                <!-- svelte-ignore a11y_click_events_have_key_events, a11y_interactive_supports_focus -->
                <div
                  class="tr"
                  role="row"
                  class:current={s.uid === picked}
                  class:lit={i === hoverSignal || i === marked}
                  use:seen={s.uid === picked}
                  title={`${s.state}${s.why ? ': ' + s.why : ''}`}
                  onclick={() => choose(s, true)}
                >
                  <span role="cell"><button class="cell" aria-pressed={s.uid === picked}>{s.pos}</button></span>
                  <span role="cell">{s.kind}</span><span role="cell">{s.js}</span>
                  <span role="cell" class="num"
                    >{!el.integrals ? '' : s.nh ? s.nh : s.area !== null ? `(${s.area.toFixed(2)})` : ''}</span
                  >
                  <span role="cell" class="mark {s.status}"
                    >{#if settled(s)}<Check size={13} strokeWidth={3} />{:else if s.status !== 'suggested'}!{/if}<span
                      class="sr-only">{s.state}</span
                    ></span
                  >
                </div>
              {/each}
            </div>
            {#if el.note}<p class="hint pad">{el.note}</p>{/if}
            </div>
            {#if signal}
              {@const s = signal}
              <section class="card detail">
                <h3>{s.pos} ppm <span class="state {s.status}">{s.state}</span></h3>
                {#if s.why}<p class="warn">{t('nmrw_check_why', { why: s.why })}</p>{/if}
                {#key s.uid}<div class="grid">
                  <label for="f-kind">{t('nmrw_kind')}</label>
                  <select
                    id="f-kind"
                    value={kind}
                    onchange={(e) => tryPattern({ kind: e.currentTarget.value })}
                  >
                    {#if !KINDS.includes(kind)}<option value={kind}>{kind}</option>{/if}
                    {#each KINDS as c (c)}<option value={c}>{c}</option>{/each}
                  </select>
                  {#if (splits(kind)?.length ?? 1) > 0}
                    <label for="f-j"><i>J</i> (Hz)</label>
                    <input
                      id="f-j"
                      class:todo={missing > 0}
                      inputmode="decimal"
                      placeholder={t('nmrw_j_ph')}
                      value={js}
                      onchange={(e) => tryPattern({ js: e.currentTarget.value })}
                    />
                  {/if}
                  {#if el.integrals}
                    <label for="f-n">{t('nmrw_nuclei', { el: el.symbol })}</label>
                    <input
                      id="f-n"
                      inputmode="decimal"
                      placeholder={s.nh !== null ? t('nmrw_from_int', { n: s.nh }) : t('nmrw_type')}
                      value={s.nh_own ?? ''}
                      class:todo={!el.scaled}
                      title={t(el.scaled ? 'nmrw_nuclei_tip' : 'nmrw_scale_tip', { el: el.symbol })}
                      onchange={(e) => {
                        const n = Number(e.currentTarget.value.replace(',', '.')) || null;
                        e.currentTarget.value = n && el.scaled ? String(n) : '';
                        if (el.scaled) void run('nuclei', { uid: s.uid, n });
                        else if (n) void run('scale', { index: at, n });
                      }}
                    />
                  {/if}
                  <label for="f-a">{t('nmrw_assign')}</label>
                  <input
                    id="f-a"
                    placeholder={t('nmrw_assign_ph')}
                    value={s.assign}
                    onchange={(e) => run('assign', { uid: s.uid, text: e.currentTarget.value })}
                  />
                </div>{/key}
                {#if missing > 0}<p class="hint">{t('nmrw_j_missing', { n: missing })}</p>{/if}
                {#if s.atoms.length && s.nh !== null && pickedH !== s.nh}
                  <p class="warn">{t('nmrw_h_differ', { a: pickedH, b: s.nh })}</p>
                {/if}
                {#if s.notes}<p class="hint">{s.notes}</p>{/if}
                {#if s.unmeasured}
                  <div class="pair">
                    <button onclick={() => run('drop_j', { uid: s.uid })}>{t('nmrw_j_drop')}</button>
                    <button onclick={() => run('take_j', { uid: s.uid })}>{t('nmrw_j_take')}</button>
                  </div>
                {/if}
                {#if el.scaled && s.nh}
                  <button
                    class="ghost link"
                    title={t('nmrw_scale_tip', { el: el.symbol })}
                    onclick={() => run('scale', { index: at, n: s.nh })}
                    >{t('nmrw_scale_here', { n: s.nh, el: el.symbol })}</button
                  >
                {/if}
                {#if s.nh === 0}<p class="hint">{t('nmrw_zero', { el: el.symbol })}</p>{/if}
                <div class="actions">
                  {#if s.nh === 0 && !settled(s)}
                    <button class="primary" onclick={() => void drop()}
                      ><Trash2 size={16} /> {t('nmrw_drop')}</button
                    >
                    <button disabled={missing > 0} onclick={() => void confirm()}
                      >{t('nmrw_confirm_anyway')}</button
                    >
                  {:else}
                    {#if !settled(s)}
                      <button
                        class="primary"
                        title={`${t('nmrw_confirm_tip')} (Enter)`}
                        disabled={missing > 0}
                        onclick={() => void confirm()}><Check size={16} /> {t('nmrw_confirm')}</button
                      >
                    {/if}
                    <button
                      class="icon"
                      title={t('nmrw_delete')}
                      aria-label={t('nmrw_delete')}
                      onclick={() => void drop()}><Trash2 size={16} /></button
                    >
                  {/if}
                </div>
              </section>
            {/if}
          {:else}
            <div class="empty">
              <p>{el.no_suggest || t('nmrw_mult_none')}</p>
            </div>
          {/if}
        {:else if stage === 'peaks'}
          {#if doc.analysis.peaks.length}
            {@render places(el.digits_own)}
            <div class="table peaks" role="table" aria-label={t('nmrw_stage_peaks')}>
              <div class="tr th" role="row">
                <span class="num">δ (ppm)</span><span class="num" title={t('nmrw_col_height_tip')}
                  >{t('nmrw_col_height')}</span
                >
              </div>
              {#each doc.analysis.peaks as ppm, i (ppm)}
                <div class="tr" role="row">
                  <span class="num">{minus(ppm.toFixed(el.digits))}</span>
                  <span class="num">{share(i)}</span>
                  <button
                    class="icon"
                    title={t('nmrw_peak_delete')}
                    aria-label={t('nmrw_peak_delete')}
                    onclick={() => run('remove', { kind: 'peak', index: i })}><Trash2 size={14} /></button
                  >
                </div>
              {/each}
            </div>
            {#if !el.proton && !el.peaks_ok}
              <button class="primary wide pad" onclick={() => run('confirm_peaks')}
                ><Check size={16} /> {t('nmrw_peaks_ok')}</button
              >
            {/if}
            {#if el.note}<p class="hint pad">{el.note}</p>{/if}
          {:else}
            <div class="empty"><p>{el.note || t('nmrw_peaks_none')}</p></div>
          {/if}
        {:else if doc.analysis.integrals.length}
          <div class="table ints" role="table" aria-label={t('nmrw_stage_int')}>
            <div class="tr th" role="row">
              <span>{t('nmrw_col_range')}</span><span class="num"
                >{t(el.scaled ? 'nmrw_col_nuclei' : 'nmrw_col_rel')}</span
              ><span></span>
            </div>
            {#each doc.analysis.integrals as [hi, lo], i (`${hi}:${lo}:${i}`)}
              <div class="tr" role="row">
                <span>{minus(hi.toFixed(2))} – {minus(lo.toFixed(2))}</span>
                <span class="num"
                  ><input
                    aria-label={t('nmrw_scale')}
                    title={t('nmrw_scale_tip', { el: el.symbol })}
                    inputmode="decimal"
                    value={doc.integralValues[i]?.toFixed(2) ?? ''}
                    onchange={(e) => {
                      const n = Number(e.currentTarget.value.replace(',', '.'));
                      if (n > 0) void run('scale', { index: i, n });
                    }}
                  /></span
                >
                {#if i >= signals.length}
                  <button
                    class="icon"
                    title={t('nmrw_int_delete')}
                    aria-label={t('nmrw_int_delete')}
                    onclick={() => run('remove', { kind: 'integral', index: i })}><Trash2 size={14} /></button
                  >
                {:else}
                  <span class="mark {signals[i].status}">{signals[i].kind}</span>
                {/if}
              </div>
            {/each}
          </div>
          {#each el.facts as fact (fact)}<p class="warn pad">{fact}</p>{/each}
          <p class="hint pad">{t('nmrw_int_hint')}</p>
        {:else}
          <div class="empty"><p>{t('nmrw_int_none')}</p></div>
        {/if}
      </aside>
    {:else if plane && panelOpen}
      {@const el = plane.el}
      <aside class="side">
        <section class="card">
          <h3>{t('nmrw_2d_axes')} {@render done(el.axes.every((a) => a.ok))}</h3>
          {#each el.axes as a, i (i)}
            <p class:warn={!a.ok && !el.nominal}>{minus(a.text)}</p>
          {/each}
          {#if el.axes.some((a) => !a.ok)}
            <label class="check" title={t('nmrw_2d_nominal_tip')}>
              <input
                type="checkbox"
                checked={el.nominal}
                onchange={(e) => run('plane_nominal', { on: e.currentTarget.checked })}
              />
              {t('nmrw_2d_nominal')}
            </label>
          {/if}
        </section>
        <section class="card">
          <h3>{t('nmrw_2d_look')}</h3>
          <div class="grid">
            <label for="f-traces">{t('nmrw_2d_traces')}</label>
            <select
              id="f-traces"
              title={t('nmrw_2d_traces_tip')}
              value={el.traces}
              onchange={(e) => run('plane_traces', { show: e.currentTarget.value })}
            >
              {#each TRACES as x (x)}<option value={x}>{t(`nmrw_2d_tr_${x}`)}</option>{/each}
            </select>
            {#each el.range as r, i (i)}
              <span>{i === 0 ? t('nmrw_2d_range') : ''}</span>
              <span class="two"
                >{raised(plane.nuclei[i])}
                {r.map((v) => v.toFixed(1).replace('-', '−')).join(' – ')} ppm</span
              >
            {/each}
          </div>
          <div class="pair">
            <button
              title={t('nmrw_2d_range_tip')}
              onclick={() => planeView && run('plane_range', { view: planeView })}
              >{t('nmrw_2d_range_take')}</button
            >
            <button disabled={!el.range_own} onclick={() => run('plane_range')}
              >{t('nmrw_2d_range_auto')}</button
            >
          </div>
        </section>
        {#if plane.peaks.length}
          <div class="table cross" role="table" aria-label={t('nmrw_2d_cross')}>
            <div class="tr th" role="row">
              {#each plane.nuclei as n, i (i)}<span class="num">δ {raised(n)}</span>{/each}
            </div>
            {#each plane.peaks as { at: [f2, f1] }, i (`${f2}:${f1}`)}
              <div
                class="tr"
                class:lit={i === hoverCross}
                role="row"
                tabindex="-1"
                onpointerenter={() => (markCross = i)}
                onpointerleave={() => (markCross = undefined)}
              >
                <span class="num">{f2.toFixed(el.digits[0]).replace('-', '−')}</span>
                <span class="num">{f1.toFixed(el.digits[1]).replace('-', '−')}</span>
                <button
                  class="icon"
                  title={t('nmrw_2d_delete')}
                  aria-label={t('nmrw_2d_delete')}
                  onclick={() => run('cross_remove', { index: i })}><Trash2 size={14} /></button
                >
              </div>
            {/each}
          </div>
          {#if !el.peaks_ok}
            <button class="primary wide pad" onclick={() => run('cross_confirm')}
              ><Check size={16} /> {t('nmrw_2d_ok')}</button
            >
          {/if}
        {:else}
          <p class="hint pad">{t('nmrw_2d_none')}</p>
        {/if}
        <p class="hint pad">{el.notes.join(' ')}</p>
      </aside>
    {/if}
  </div>
</div>

<style>
  .app {
    display: flex;
    flex-direction: column;
    height: 100%;
  }

  .spacer {
    flex: 1;
  }

  .separator {
    width: 1px;
    height: 18px;
    margin: 0 4px;
    background: var(--border);
  }

  .toolbar {
    display: flex;
    gap: var(--space-2);
    align-items: stretch;
    min-height: 44px;
    padding: 0 var(--space-4);
    border-bottom: 1px solid var(--border);
    background: var(--panel);
  }

  .toolbar > :not(.tablist, .spacer) {
    align-self: center;
  }

  .toolbar.tall {
    min-height: 64px;
    padding-right: 15px;
  }

  /* The same switch as in the app's other view (P.Segment), at the same place. */
  .pages {
    display: grid;
    grid-auto-columns: 1fr;
    grid-auto-flow: column;
    box-sizing: border-box;
    height: 36px;
    margin-left: var(--space-3);
    padding: 2px;
    border: 1px solid var(--border);
    border-radius: 10px;
    background: var(--seg);
  }

  .pages button {
    height: 30px;
    padding: 0 14px;
    font-size: 12px;
    border: 1px solid transparent;
    border-radius: 7px;
    background: none;
    color: var(--muted);
    font-weight: 500;
  }

  .pages button:hover {
    color: var(--fg);
  }

  .pages button[aria-pressed='true'] {
    border-color: var(--seg-edge);
    background: var(--seg-on);
    color: var(--fg);
    font-weight: 600;
  }

  /* Every name takes the width it has when bold: the switch is as wide on each view. */
  .pages span {
    display: inline-grid;
  }

  .pages span::after {
    height: 0;
    overflow: hidden;
    visibility: hidden;
    font-weight: 600;
    content: attr(data-name);
  }

  .tablist {
    display: flex;
    gap: var(--space-2);
  }

  .tablist button {
    padding: 0 var(--space-5);
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    background: none;
    color: var(--muted);
    font-weight: 500;
  }

  .tablist button:hover {
    color: var(--fg);
  }

  .tablist button[aria-selected='true'] {
    border-bottom-color: var(--live);
    color: var(--fg);
  }

  .what {
    align-self: center;
    padding: 0 var(--space-5);
    font-weight: 600;
  }

  .label {
    color: var(--muted);
  }

  .plane {
    flex: 1;
    min-height: 0;
    padding: var(--space-3) 0 0 var(--space-4);
    background: var(--bg);
  }

  .check {
    display: flex;
    gap: var(--space-3);
    align-items: center;
  }

  .two {
    font-variant-numeric: tabular-nums;
  }

  .done {
    display: inline-flex;
    align-items: center;
    color: var(--ok);
  }

  .errors {
    display: flex;
    gap: var(--space-4);
    align-items: center;
    justify-content: space-between;
    padding: var(--space-3) var(--space-5);
    background: var(--error-bg);
    color: var(--error-fg);
    user-select: text;
  }

  .ribbon {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    align-items: center;
    min-height: 42px;
    padding: var(--space-2) var(--space-4);
    border-bottom: 1px solid var(--border);
    background: var(--bg);
  }

  .body {
    display: flex;
    flex: 1;
    min-height: 0;
  }

  .list,
  .side {
    display: flex;
    flex: none;
    flex-direction: column;
    background: color-mix(in srgb, var(--panel) 55%, var(--bg));
  }

  .list {
    width: 224px;
    border-right: 1px solid var(--border);
  }

  .side {
    width: 336px;
    overflow: hidden auto;
    border-left: 1px solid var(--border);
  }

  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: var(--space-3) var(--space-3) var(--space-3) var(--space-5);
  }

  .head h2,
  .rows h3 {
    margin: 0;
    color: var(--muted);
    font-size: var(--text-label);
    font-weight: 600;
  }

  .rows {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: 2px;
    min-height: 0;
    padding: 0 var(--space-3);
    overflow-y: auto;
  }

  .rows h3 {
    padding: var(--space-5) var(--space-3) var(--space-2);
  }

  .row {
    display: grid;
    grid-template-columns: 34px 1fr auto;
    gap: var(--space-3);
    justify-content: start;
    min-height: 44px;
    padding: var(--space-2) var(--space-4);
    border-color: transparent;
    background: none;
    text-align: left;
  }

  .row.both {
    grid-template-columns: 58px 1fr auto;
  }

  .row.current,
  .row.current:hover {
    background: var(--live-soft);
  }

  .row strong {
    font-weight: 600;
  }

  .where {
    display: flex;
    flex-direction: column;
    min-width: 0;
  }

  .where span {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  small {
    color: var(--muted);
    font-size: var(--text-caption);
  }

  .chip {
    padding: 0 var(--space-3);
    border-radius: var(--radius-control);
    background: color-mix(in srgb, var(--warn) 15%, transparent);
    color: var(--warn);
    font-size: var(--text-caption);
    font-weight: 600;
  }

  .chip.ok {
    background: color-mix(in srgb, var(--ok) 15%, transparent);
    color: var(--ok);
  }

  .structure {
    display: flex;
    flex-direction: column;
    gap: var(--space-3);
    align-items: center;
    max-height: 42%;
    margin: var(--space-4);
    padding: var(--space-4);
    border: 1px solid var(--border);
    border-radius: var(--radius-overlay);
    background: var(--bg);
  }

  .structure p {
    margin: 0;
    color: var(--muted);
    font-size: var(--text-caption);
    text-align: center;
  }

  .plots {
    --draw-strip: 36px;
    position: relative;
    display: flex;
    flex: 1;
    flex-direction: column;
    min-width: 0;
  }

  .draw-strip {
    display: flex;
    gap: var(--space-2);
    align-items: center;
    min-height: var(--draw-strip);
    padding: 0 var(--space-4);
    background: var(--bg);
    white-space: nowrap;
  }

  .draw-strip .title {
    font-weight: 600;
  }

  .draw-strip .readout {
    overflow: hidden;
    margin-right: var(--space-4);
    color: var(--muted);
    font-size: var(--text-label);
    font-variant-numeric: tabular-nums;
    text-overflow: ellipsis;
  }

  .draw-strip button {
    min-height: 26px;
    padding: 0 var(--space-4);
    font-size: var(--text-label);
  }

  main {
    display: flex;
    flex: 1;
    flex-direction: column;
    min-height: 0;
  }

  .tool-lane {
    position: absolute;
    top: calc(var(--draw-strip) + var(--space-4));
    left: 50%;
    z-index: 3;
    max-width: 90%;
    transform: translateX(-50%);
    pointer-events: none;
  }

  .tool-hint {
    display: flex;
    gap: var(--space-4);
    align-items: center;
    width: max-content;
    max-width: 100%;
    padding: var(--space-2) var(--space-3) var(--space-2) var(--space-6);
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    background: var(--bg);
    box-shadow: var(--shadow-overlay);
    pointer-events: auto;
  }

  .tool-hint span:last-child {
    padding: var(--space-2) var(--space-5) var(--space-2) 0;
  }

  .line {
    display: flex;
    gap: var(--space-4);
    align-items: center;
    padding: var(--space-4) var(--space-5);
    border-top: 1px solid var(--border);
    background: var(--panel);
  }

  .line .text {
    flex: 1;
    min-width: 0;
    max-height: 30vh;
    overflow-y: auto;
  }

  .line p {
    margin: 0;
  }

  .line .si {
    line-height: 1.55;
    user-select: text;
  }

  /* Room for the second row at all times, so that the plot keeps its size. */
  .line .two-rows {
    min-height: 58px;
  }

  .line .now {
    display: flex;
    gap: var(--space-3);
    align-items: center;
    min-height: 26px;
  }

  .line .now button {
    height: 26px;
  }

  .line .next {
    display: flex;
    gap: var(--space-3);
    align-items: center;
    min-height: 26px;
    padding: 0;
    border: none;
    background: none;
    color: var(--link);
    font-weight: 500;
  }

  .use {
    display: flex;
    flex: none;
    gap: var(--space-4);
    align-items: center;
    padding: var(--space-3) var(--space-5);
    border: 1px solid var(--border);
    border-radius: var(--radius-control);
    background: var(--bg);
    font-weight: 600;
  }

  .use span {
    display: flex;
    flex-direction: column;
  }

  .use small {
    color: var(--warn);
    font-weight: 400;
  }

  .use small.ok {
    color: var(--ok);
  }

  .use input[type='checkbox'] {
    width: 16px;
    height: 16px;
    border-color: var(--muted);
  }

  .use input[type='checkbox']:checked::after {
    margin: 1px 0 0 4px;
    width: 4px;
    height: 8px;
  }

  .placeholder {
    display: flex;
    flex: 1;
    flex-direction: column;
    gap: var(--space-5);
    align-items: center;
    justify-content: center;
    padding: var(--space-6);
    text-align: center;
  }

  .card {
    display: flex;
    flex-direction: column;
    gap: var(--space-4);
    margin: var(--space-4) var(--space-4) 0;
    padding: var(--space-5);
    border: 1px solid var(--border);
    border-radius: var(--radius-overlay);
    background: var(--bg);
  }

  .card h3 {
    display: flex;
    gap: var(--space-3);
    align-items: center;
    margin: 0;
    font-size: var(--text-title);
    font-weight: 600;
  }

  .card p {
    margin: 0;
  }

  .wide {
    min-height: 32px;
  }

  .pad {
    margin: var(--space-4) var(--space-6);
  }

  .warn {
    color: var(--warn);
  }

  .scroll {
    flex: 1;
    min-height: 130px;
    overflow: hidden auto;
  }

  .detail {
    flex: none;
    margin-bottom: var(--space-4);
  }

  .link {
    align-self: flex-start;
    min-height: 26px;
    padding: 0;
    color: var(--link);
  }

  .table {
    margin: var(--space-4) var(--space-4) 0;
    font-variant-numeric: tabular-nums;
  }

  .tr {
    display: grid;
    box-sizing: border-box;
    grid-template-columns: minmax(82px, 1.3fr) 36px minmax(56px, 1fr) 52px 18px;
    gap: var(--space-3);
    align-items: center;
    width: 100%;
    min-height: 30px;
    padding: 0 var(--space-4);
    border: none;
    border-radius: var(--radius-inner);
    background: none;
    text-align: left;
    white-space: nowrap;
  }

  .tr > span {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .peaks .tr {
    grid-template-columns: 64px 84px 1fr;
  }

  .cross .tr {
    grid-template-columns: 64px 84px 1fr;
  }

  .cross .icon,
  .peaks .icon {
    justify-self: end;
  }

  .ints .tr {
    grid-template-columns: 1fr 76px 34px;
  }

  div.tr[role='row']:not(.th) {
    cursor: pointer;
  }

  .cell,
  .cell:hover:not(:disabled),
  .cell[aria-pressed='true'],
  .cell[aria-pressed='true']:hover:not(:disabled) {
    min-height: 24px;
    padding: 0;
    border: none;
    background: none;
    color: inherit;
    font: inherit;
    text-align: left;
  }

  .tr:has(.cell:focus-visible) {
    outline: 2px solid var(--live);
    outline-offset: -2px;
    border-radius: var(--radius-control);
  }

  .cell:focus-visible {
    outline: none;
  }

  .typed {
    display: flex;
    gap: var(--space-2);
    align-items: center;
    margin-left: var(--space-3);
    padding-left: var(--space-4);
    border-left: 1px solid var(--border);
  }

  .typed input {
    width: 74px;
    min-height: 28px;
    box-sizing: border-box;
    font-variant-numeric: tabular-nums;
  }

  .tr.th {
    color: var(--muted);
    font-size: var(--text-label);
    font-weight: 600;
  }

  .tr.lit {
    background: var(--hover);
  }

  .tr.current,
  .tr.current:hover {
    background: var(--live-soft);
  }

  .num {
    text-align: right;
  }

  .num input {
    width: 100%;
    min-height: 26px;
    box-sizing: border-box;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }

  .mark {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    color: var(--warn);
    font-weight: 700;
  }

  .mark.confirmed,
  .mark.taken {
    color: var(--ok);
  }

  .ints .mark {
    font-weight: 500;
  }

  .state {
    padding: 1px var(--space-4);
    border-radius: var(--radius-control);
    background: color-mix(in srgb, var(--warn) 14%, transparent);
    color: var(--warn);
    font-size: var(--text-caption);
    font-weight: 600;
  }

  .state.confirmed,
  .state.taken {
    background: color-mix(in srgb, var(--ok) 14%, transparent);
    color: var(--ok);
  }

  .grid {
    display: grid;
    grid-template-columns: auto 1fr;
    gap: var(--space-3) var(--space-5);
    align-items: center;
  }

  .grid input,
  .grid select {
    width: 100%;
    min-width: 0;
    min-height: 30px;
    box-sizing: border-box;
  }

  .grid input.todo {
    border-color: var(--live);
  }

  .pair {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: var(--space-3);
  }

  .actions {
    display: flex;
    gap: var(--space-3);
    justify-content: flex-end;
  }

  .actions .primary {
    flex: 1;
    min-height: 34px;
  }

  .empty {
    padding: 15% var(--space-6);
    color: var(--muted);
    text-align: center;
  }

  @media (max-width: 1180px) {
    .list {
      width: 188px;
    }

    .side {
      width: 292px;
    }
  }
</style>
