import type { Document2DInfo, DocumentInfo, Molecule } from '../api';

/** One signal as the table shows it; everything in it was worked out by Elucida. */
export interface Signal {
  uid: string;
  hi: number;
  lo: number;
  status: 'suggested' | 'confirmed' | 'check' | 'unmeasured' | 'taken';
  state: string;
  why: string;
  area: number | null;
  pos: string;
  kind: string;
  js: string;
  nh: number | null;
  nh_own: number | null;
  assign: string;
  atoms: number[];
  notes: string;
  unmeasured: boolean;
}

export type LookName =
  | 'curve'
  | 'labels'
  | 'integrals'
  | 'values'
  | 'solvent'
  | 'positive'
  | 'negative';
export type Look = Record<'shown' | 'set' | 'default', Record<LookName | 'axis', string>>;

export interface Doc extends DocumentInfo {
  el: {
    uid: string;
    look: Look;
    look_own: boolean;
    signals: Signal[];
    digits: number;
    proton: boolean;
    /** What stands behind a number of nuclei: H, F, P, D. */
    symbol: string;
    /** Decimals of shifts as chosen by the user, -1 for the rule of the nucleus. */
    digits_own: number;
    /** Whether integrals say how many nuclei there are. */
    integrals: boolean;
    /** Where the lines of a nucleus without a usual axis are. */
    range: [number, number] | null;
    scaled: boolean;
    /** Window and size of an FID TopSpin never processed. */
    window: {
      lb: number;
      si: number;
      sizes: number[];
      std: number;
      own: boolean;
      note: string;
    } | null;
    phase: {
      text: string;
      ok: boolean;
      can: boolean;
      auto: boolean;
      p0: number;
      p1: number;
      busy: boolean;
    };
    baseline: { key: string; items: [string, string][]; note: string };
    ref: {
      text: string;
      note: string;
      ok: boolean;
      can: boolean;
      unified: boolean;
      can_unified: boolean;
      why: string;
      scale: string;
      scales: [string, string][];
    };
    peaks_ok: boolean;
    note: string;
    can_suggest: boolean;
    no_suggest: string;
    facts: string[];
  };
}

/** A 1D spectrum beside a 2D, and the height it is drawn to. */
export interface Side extends DocumentInfo {
  top: number;
}

export type Traces = '1d' | 'proj' | 'off';

export interface Plane extends Document2DInfo {
  el: {
    uid: string;
    kind: string;
    look: Look;
    look_own: boolean;
    level: number;
    level_own: boolean;
    digits: [number, number];
    traces: Traces;
    sides: [Side | null, Side | null];
    range: [[number, number], [number, number]];
    range_own: boolean;
    axes: { nucleus: string; ok: boolean; text: string }[];
    nominal: boolean;
    peaks_ok: boolean;
    notes: string[];
    caption: string;
    use: boolean;
    released: boolean;
    why: string;
  };
}

export interface Row {
  uid: string;
  name: string;
  nucleus: string;
  kind: string;
  solvent: string;
  own: boolean;
  current: boolean;
  si: boolean;
  ready: boolean;
}

export interface State {
  rows: Row[];
  doc: Doc | null;
  plane: Plane | null;
  line: {
    html: string;
    plain: string;
    errs: string[];
    open: number;
    use: boolean;
    released: boolean;
    why: string;
  } | null;
  molecule: Molecule | null;
  drawn: boolean;
  compound: string;
  told: string;
  error?: string;
}

export interface Boot {
  lang: string;
  dark: boolean;
  /** The views of the tab, [command, text], the evaluation first; empty: a button to the figure instead. */
  pages: [string, string][];
  texts: Record<string, string>;
  colors: Record<string, string>;
}
