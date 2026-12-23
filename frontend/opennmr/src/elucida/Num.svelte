<script lang="ts">
  /** Zahlenfeld mit Dezimalpunkt. `<input type="number">` zeigt auf einem
   *  deutschen Windows ein Komma; dieses Textfeld nimmt beides an und zeigt
   *  immer den Punkt. Pfeiltasten und Mausrad (nur im Feld mit Fokus) ändern um
   *  `step`, Enter und Verlassen übernehmen, Unlesbares springt zurück. */
  import type { HTMLInputAttributes } from 'svelte/elements';

  let {
    value,
    digits,
    min = -Infinity,
    max = Infinity,
    step = 1,
    onchange,
    ...rest
  }: {
    value: number;
    /** Nachkommastellen; ohne Angabe so viele, wie `step` hat. */
    digits?: number;
    min?: number;
    max?: number;
    step?: number;
    onchange: (value: number) => void;
  } & Omit<HTMLInputAttributes, 'value' | 'min' | 'max' | 'step' | 'onchange' | 'type'> = $props();

  const places = $derived(digits ?? (String(step).split('.')[1]?.length || 0));
  const format = (v: number) => (Number.isFinite(v) ? v.toFixed(places) : '');
  /** Was im Feld steht: folgt `value`, bis getippt wird. */
  let text = $derived(format(value));

  /** NaN für alles, was keine Zahl ist. */
  function read(s: string): number {
    const clean = s.trim().replace(',', '.').replace('−', '-');
    return /^[+-]?(\d+\.?\d*|\.\d+)$/.test(clean) ? Number(clean) : NaN;
  }

  function set(v: number) {
    const next = Number(Math.min(Math.max(v, min), max).toFixed(places));
    text = format(next);
    if (format(next) !== format(value)) onchange(next);
  }

  /** Nur Getipptes wird übernommen: Hinein- und Hinausgehen rundet den Wert nicht. */
  function commit(): boolean {
    if (text === format(value)) return true;
    const typed = read(text);
    if (Number.isNaN(typed)) {
      text = format(value);
      return false;
    }
    set(typed);
    return true;
  }

  function nudge(by: number) {
    const typed = read(text);
    const from = text === format(value) || Number.isNaN(typed) ? value : typed;
    if (Number.isFinite(from)) set(from + by * step);
  }

  function onkeydown(e: KeyboardEvent) {
    if (e.key === 'Enter') {
      // Unlesbares darf kein Formular abschicken.
      if (!commit()) e.preventDefault();
    } else if (e.key === 'ArrowUp' || e.key === 'ArrowDown') {
      e.preventDefault();
      nudge(e.key === 'ArrowUp' ? 1 : -1);
    } else if (e.key === 'Escape') {
      text = format(value);
    }
    rest.onkeydown?.(e as KeyboardEvent & { currentTarget: EventTarget & HTMLInputElement });
  }

  /** Nicht passiv, sonst rollt die Seite mit. */
  function wheel(input: HTMLInputElement) {
    const turn = (e: WheelEvent) => {
      if (document.activeElement !== input || e.ctrlKey || e.metaKey || !e.deltaY) return;
      e.preventDefault();
      nudge(e.deltaY < 0 ? 1 : -1);
    };
    input.addEventListener('wheel', turn, { passive: false });
    return () => input.removeEventListener('wheel', turn);
  }
</script>

<input
  {...rest}
  type="text"
  inputmode="decimal"
  class={['num', rest.class]}
  value={text}
  oninput={(e) => (text = e.currentTarget.value)}
  onblur={commit}
  {onkeydown}
  {@attach wheel}
/>

<style>
  .num {
    width: 4.5rem;
    text-align: right;
    font-variant-numeric: tabular-nums;
  }
</style>
