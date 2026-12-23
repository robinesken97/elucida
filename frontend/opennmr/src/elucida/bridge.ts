/** Elucida's Python behind the plot: `invoke` stands in for Tauri's, so openNMR's own `api.ts` works unchanged. */

interface Host {
  call(job: number, cmd: string, raw: string, done: (raw: string) => void): void;
  state: { connect(f: (raw: string) => void): void };
  boot: { connect(f: (raw: string) => void): void };
  reply: { connect(f: (job: number, raw: string) => void): void };
}
declare const qt: { webChannelTransport: unknown } | undefined;
declare const QWebChannel: {
  new (transport: unknown, ready: (c: { objects: { elucida: Host } }) => void): unknown;
};

let job = 0;
const waiting = new Map<number, (raw: string) => void>();

/** The host, once the channel stands. */
export const host = new Promise<Host>((resolve, reject) => {
  const ask = (attempt: number) => {
    if (typeof qt !== 'undefined' && typeof QWebChannel !== 'undefined')
      return void new QWebChannel(qt.webChannelTransport, (c) => {
        const h = c.objects.elucida;
        h.reply.connect((id, raw) => {
          waiting.get(id)?.(raw);
          waiting.delete(id);
        });
        resolve(h);
      });
    if (attempt > 100) return reject(new Error('No connection to the application'));
    setTimeout(() => ask(attempt + 1), 50);
  };
  ask(0);
});

function unpack(raw: string): unknown {
  const got = JSON.parse(raw) as { v?: unknown; b?: string; e?: string };
  if (got.e !== undefined) throw new Error(got.e);
  if (got.b === undefined) return got.v;
  const binary = atob(got.b);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes.buffer;
}

export async function invoke<T>(cmd: string, args: unknown = {}): Promise<T> {
  const h = await host;
  const id = ++job;
  const raw = await new Promise<string>((resolve) => {
    waiting.set(id, resolve);
    h.call(id, cmd, JSON.stringify(args ?? {}), (answer) => {
      if (answer === '') return; // follows by `reply`
      waiting.delete(id);
      resolve(answer);
    });
  });
  return unpack(raw) as T;
}
