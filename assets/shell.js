/* Barra superior común: navegación entre tableros y fecha de la última actualización. */
(function () {
  const raiz = document.documentElement.getAttribute('data-raiz') || '../';
  const actual = document.documentElement.getAttribute('data-tablero') || '';
  const tableros = [
    ['', 'Inicio'],
    ['recesion', 'Recesión'],
    ['canarios', 'Canarios del mercado'],
    ['liquidez', 'Liquidez EE. UU.']
  ];
  const nav = document.createElement('nav');
  nav.className = 'tb-nav';
  nav.setAttribute('aria-label', 'Tableros');
  for (const [slug, nombre] of tableros) {
    const a = document.createElement('a');
    a.href = raiz + (slug ? slug + '/' : '');
    a.textContent = nombre;
    if (slug === actual) a.setAttribute('aria-current', 'page');
    nav.appendChild(a);
  }
  const upd = document.createElement('span');
  upd.className = 'tb-upd';
  upd.textContent = 'Cargando datos…';
  nav.appendChild(upd);
  document.querySelector('.tb-shell').prepend(nav);

  fetch(raiz + 'data/estado.json?v=' + Date.now())
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((e) => {
      const t = (actual && e.tableros && e.tableros[actual]) || { ok: !e.errores || !e.errores.length, actualizado: e.actualizado };
      if (!t.actualizado) { upd.textContent = 'Aún sin actualización automática'; return; }
      const f = new Date(t.actualizado);
      const horas = (Date.now() - f) / 36e5;
      upd.textContent = 'Datos actualizados: ' + f.toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' }) +
        (t.ok === false ? ' · la última descarga falló' : '');
      if (horas > 96 || t.ok === false) upd.classList.add('tb-viejo');
    })
    .catch(() => { upd.textContent = 'Aún sin actualización automática'; });
})();
