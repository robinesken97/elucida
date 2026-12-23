// Elucida: the evaluation page alone, loaded from 127.0.0.1 inside the app. openNMR's calls to its Rust core
// (`invoke`) go to Elucida's Python instead, so no part of Tauri is bundled.
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { svelte } from '@sveltejs/vite-plugin-svelte';
import { defineConfig, type Plugin } from 'vite';

/** Name, version, licence and licence text of every npm package that really ends up in the page (the bundler's own list of
 *  modules, not node_modules). A package without a licence text stops the build. */
function notices(): Plugin {
  const root = fileURLToPath(new URL('./node_modules/', import.meta.url)).replaceAll('\\', '/');
  return {
    name: 'third-party-notices',
    generateBundle(_options, bundle) {
      const found = new Set<string>();
      for (const part of Object.values(bundle)) {
        if (part.type !== 'chunk') continue;
        for (const [raw, module] of Object.entries(part.modules)) {
          if (!module.renderedLength) continue;
          const id = raw.split('?')[0].replaceAll('\\', '/');
          if (id.startsWith('\0') && id.includes('rolldown')) found.add(root + 'rolldown'); // the bundler's own helpers
          if (!id.includes('/node_modules/')) continue;
          let dir = dirname(id);
          while (!existsSync(join(dir, 'package.json')) || !JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8')).version)
            dir = dirname(dir);
          found.add(dir.replaceAll('\\', '/'));
        }
      }
      const texts = [...found].sort().map((dir) => {
        const info = JSON.parse(readFileSync(join(dir, 'package.json'), 'utf8'));
        const files = readdirSync(dir).filter((n) => /^(licen[cs]e|copying|notice)/i.test(n)).sort();
        const text = files.map((n) => readFileSync(join(dir, n), 'utf8').trim()).join('\n\n');
        if (!text || !info.license) this.error(`No licence text for ${info.name} ${info.version}, which is part of the page`);
        return `${info.name} ${info.version} (${info.license})\n\n${text}\n`;
      });
      if (!texts.length) this.error('The list of bundled packages is empty');
      const source = 'Packages contained in nmr.js and embedded.css\n\n' + texts.join('\n' + '-'.repeat(80) + '\n\n');
      this.emitFile({ type: 'asset', fileName: 'THIRD-PARTY-NOTICES.txt', source });
    },
  };
}

export default defineConfig({
  plugins: [svelte(), notices()],
  base: './',
  publicDir: false,
  clearScreen: false,
  resolve: {
    alias: {
      '@tauri-apps/api/core': fileURLToPath(new URL('./src/elucida/bridge.ts', import.meta.url)),
    },
  },
  build: {
    target: 'chrome122',
    outDir: '../../assets/opennmr',
    emptyOutDir: true,
    modulePreload: false,
    rollupOptions: {
      input: 'embedded.html',
      output: { entryFileNames: 'nmr.js', chunkFileNames: '[name].js', assetFileNames: '[name][extname]' },
    },
  },
});
