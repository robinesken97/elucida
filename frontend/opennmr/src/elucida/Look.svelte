<script lang="ts">
  /** Colours of the spectrum, kept by Elucida and used in the SI figure as well. */
  import { Palette } from '@lucide/svelte';
  import { t } from './i18n.svelte';
  import type { Look, LookName } from './state';

  interface Props {
    look: Look;
    /** Which colours this spectrum has. */
    names?: LookName[];
    own: boolean;
    run: (cmd: string, args?: Record<string, unknown>) => unknown;
  }
  const {
    look,
    own,
    run,
    names = ['curve', 'labels', 'integrals', 'values', 'solvent'],
  }: Props = $props();

  /** The same colour is called after what it draws: in a 2D the curve is the spectra at the edges. */
  const nameOf = (name: LookName) => {
    const plane = names.includes('positive');
    if (plane && name === 'curve') return t('nmrw_look_traces');
    if (plane && name === 'labels') return t('nmrw_look_cross');
    return t(`nmrw_look_${name}`);
  };
  /** MNova's defaults and the usual journal colours. */
  const SWATCHES = ['#000000', '#800000', '#ff0000', '#000080', '#1f5fbf', '#008000', '#7030a0', '#808080'];

  let open = $state(false);
  let root = $state<HTMLElement>();

  $effect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => {
      if (!root?.contains(e.target as Node)) open = false;
    };
    const key = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return;
      open = false;
      e.stopPropagation();
    };
    window.addEventListener('pointerdown', away, true);
    window.addEventListener('keydown', key, true);
    return () => {
      window.removeEventListener('pointerdown', away, true);
      window.removeEventListener('keydown', key, true);
    };
  });
</script>

<div class="look" bind:this={root}>
  <button
    class="ghost"
    aria-expanded={open}
    title={t('nmrw_look_tip')}
    onclick={() => (open = !open)}><Palette size={14} /> {t('nmrw_look')}</button
  >
  {#if open}
    <div class="sheet" role="dialog" aria-label={t('nmrw_look')}>
      {#each names as name (name)}
        <span class="name">{nameOf(name)}</span>
        <div class="dots" role="group" aria-label={nameOf(name)}>
          {#each SWATCHES as color (color)}
            <button
              class="dot"
              aria-pressed={look.set[name] === color}
              aria-label={color}
              title={color}
              onclick={() => run('look', { name, color })}
            >
              <svg viewBox="0 0 26 26" aria-hidden="true">
                <circle class="ring" cx="13" cy="13" r="11.5" />
                <circle class="fill" cx="13" cy="13" r="8" fill={color} />
              </svg>
            </button>
          {/each}
          <input
            type="color"
            value={look.set[name]}
            title={look.set[name]}
            aria-label={nameOf(name)}
            onchange={(e) => run('look', { name, color: e.currentTarget.value })}
          />
        </div>
      {/each}
      <div class="foot">
        <button class="ghost" disabled={!own} onclick={() => run('look', { name: null })}
          >{t('nmrw_look_reset')}</button
        >
        <button onclick={() => run('look_all')}>{t('nmrw_look_all')}</button>
      </div>
    </div>
  {/if}
</div>

<style>
  .look {
    position: relative;
  }

  .look > button {
    min-height: 26px;
    padding: 0 var(--space-4);
    font-size: var(--text-label);
  }

  .sheet {
    position: absolute;
    top: calc(100% + 6px);
    right: 0;
    z-index: 20;
    display: grid;
    grid-template-columns: auto auto;
    gap: var(--space-3) var(--space-5);
    align-items: center;
    padding: var(--space-5);
    border: 1px solid var(--border);
    border-radius: var(--radius-overlay);
    background: var(--bg);
    box-shadow: var(--shadow-overlay);
  }

  .dots {
    display: flex;
    gap: 2px;
    align-items: center;
  }

  /* Ring and fill share one centre in one drawing: as two boxes they landed on
     different half pixels at 125 and 150 % and the dot sat off centre. */
  .dot {
    display: block;
    flex: none;
    width: 26px;
    height: 26px;
    min-height: 0;
    padding: 0;
    border: 0;
    border-radius: 50%;
    background: none;
  }

  .dot svg {
    display: block;
    width: 100%;
    height: 100%;
  }

  .ring {
    fill: none;
    stroke: none;
    stroke-width: 2;
  }

  .fill {
    stroke: color-mix(in srgb, var(--fg) 45%, transparent);
    stroke-width: 1;
  }

  .dot:hover .ring {
    stroke: var(--border);
  }

  .dot[aria-pressed='true'],
  .dot:hover {
    background: none;
  }

  .dot[aria-pressed='true'] .ring {
    stroke: var(--live);
  }

  input[type='color'] {
    width: 34px;
    height: 26px;
    margin-left: 6px;
    padding: 2px;
    border: 1px solid var(--border);
    border-radius: var(--radius-inner);
    background: var(--bg);
    cursor: pointer;
  }

  .foot {
    display: flex;
    grid-column: 1 / -1;
    gap: var(--space-3);
    justify-content: flex-end;
    padding-top: var(--space-3);
    border-top: 1px solid var(--border);
  }
</style>
