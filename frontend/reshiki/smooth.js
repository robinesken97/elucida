// Qt's browser has no WebGPU, and the editor's WebGL fallback draws without antialiasing: thin bonds were jagged and at a
// small zoom missing. It gets a canvas of twice the size, which the browser scales down smoothly. Screens with a scale
// of 2 or more need no help (and would cost four times the pixels). Runs before the editor reads either value.
{
  const real = Object.getOwnPropertyDescriptor(window, "devicePixelRatio").get;
  const factor = () => (real.call(window) < 2 ? 2 : 1);
  Object.defineProperty(window, "devicePixelRatio", { configurable: true, get: () => real.call(window) * factor() });
  Object.defineProperty(window, "realPixelRatio", { get: () => real.call(window) });
  const grown = (sizes) => [...sizes].map((b) => ({ inlineSize: b.inlineSize * factor(), blockSize: b.blockSize * factor() }));
  const entry = (e) => new Proxy(e, {
    get(target, key) {
      if (key === "devicePixelContentBoxSize") return grown(target.devicePixelContentBoxSize);
      const value = Reflect.get(target, key, target);
      return typeof value === "function" ? value.bind(target) : value;
    },
  });
  window.ResizeObserver = class extends window.ResizeObserver {
    constructor(callback) { super((entries, observer) => callback(entries.map(entry), observer)); }
  };
  // Our tool bars read the editor's picture between two frames (drive.js): it must not be thrown away after showing.
  const context = HTMLCanvasElement.prototype.getContext;
  HTMLCanvasElement.prototype.getContext = function (kind, options) {
    return context.call(this, kind, kind === "webgl2" ? { ...options, preserveDrawingBuffer: true } : options);
  };
  // The editor multiplies wheel steps by the pixel ratio: keep the usual speed.
  window.addEventListener("wheel", (e) => {
    const dx = e.deltaX / factor(), dy = e.deltaY / factor();
    Object.defineProperties(e, { deltaX: { value: dx }, deltaY: { value: dy } });
  }, true);
}
