/*
 * Motor mínimo que imita la API `dash` de los tableros de Claude, para que las
 * páginas originales (contenido.html) funcionen como web estática.
 *
 * Uso: definir window.DASH_CONFIG = { fragment, datasets: {id: 'ruta.csv'} } y
 * cargar d3 v7 y este script. El fragmento se inserta en #dash-root.
 */
(function () {
  const cfg = window.DASH_CONFIG || {};
  const store = {};
  const calcs = {};
  const draws = {};
  const listeners = [];
  let pending = false;

  const dash = {
    colors: ['var(--color-accent)', '#d08a2e', '#3c9a8f', '#8a6fbf', '#b35d8d'],
    data(id) {
      return store[id] || { status: 'missing', data: [], message: 'Fuente desconocida: ' + id };
    },
    calc(id, def) { calcs[id] = def; schedule(); },
    loader() {},
    draw(name, fn) { draws[name] = fn; schedule(); },
    onData(fn) { listeners.push(fn); safe(fn); },
    refresh() {},
    params() { return {}; },
    setParams() {},
    resetParams() {},
    setLink() {}
  };
  window.dash = dash;

  function safe(fn, arg) {
    try { fn(arg); } catch (e) { console.error(e); }
  }

  function computeCalcs() {
    for (const [id, def] of Object.entries(calcs)) {
      const ins = (def.inputs || []).map((i) => dash.data(i));
      const bad = ins.find((d) => d.status !== 'ok');
      if (bad) { store[id] = { status: bad.status === 'loading' ? 'loading' : 'error', data: null }; continue; }
      try {
        store[id] = { status: 'ok', data: def.fn(...ins.map((d) => d.data)) };
      } catch (e) {
        console.error(e);
        store[id] = { status: 'error', data: null, message: String(e) };
      }
    }
  }

  function render() {
    pending = false;
    computeCalcs();
    listeners.forEach((fn) => safe(fn));
    for (const [name, fn] of Object.entries(draws)) {
      document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => safe(fn, el));
    }
  }

  function schedule() {
    if (pending) return;
    pending = true;
    requestAnimationFrame(render);
  }

  let lastW = 0;
  window.addEventListener('resize', () => {
    if (Math.abs(window.innerWidth - lastW) > 4) { lastW = window.innerWidth; schedule(); }
  });

  const bust = '?v=' + Date.now();

  function loadData() {
    for (const [id, url] of Object.entries(cfg.datasets || {})) {
      store[id] = { status: 'loading', data: [] };
      d3.csv(url + bust).then((rows) => {
        store[id] = { status: 'ok', data: rows, columns: rows.columns };
        schedule();
      }).catch((e) => {
        console.error(e);
        store[id] = { status: 'error', data: [], message: String(e) };
        schedule();
      });
    }
  }

  async function mount() {
    const root = document.getElementById('dash-root');
    const html = await fetch(cfg.fragment + bust).then((r) => r.text());
    const tpl = document.createElement('template');
    tpl.innerHTML = html.replace(/<meta[^>]*dash-one-writer[^>]*>/i, '');
    const scripts = [...tpl.content.querySelectorAll('script')];
    scripts.forEach((s) => s.remove());
    root.replaceChildren(tpl.content);
    for (const s of scripts) {
      const n = document.createElement('script');
      n.textContent = s.textContent;
      document.body.appendChild(n);
    }
    lastW = window.innerWidth;
    schedule();
  }

  loadData();
  mount().catch((e) => {
    console.error(e);
    document.getElementById('dash-root').textContent = 'No se pudo cargar el tablero.';
  });
})();
