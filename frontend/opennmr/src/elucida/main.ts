import { mount } from 'svelte';
import '../app.css';
import './elucida.css';
import Shell from './Shell.svelte';

const target = document.getElementById('app');
if (!target) throw new Error('Missing #app element');

// The plot writes on a canvas, which does not redraw when a typeface arrives later: load it first (it is served
// locally). Without it the page still opens, in the next typeface of the list.
await Promise.race([
  document.fonts.load('13px Inter').catch(() => []),
  new Promise((done) => setTimeout(done, 1500)),
]);

export default mount(Shell, { target });
