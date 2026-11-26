# Tableros de mercado

Copia de los tableros **Recesión**, **Canarios del mercado** y **Dashboard de liquidez – Mercado EE. UU.**,
convertidos en web estática que se actualiza sola cada día laborable.

## Cómo funciona

1. La GitHub Action `.github/workflows/dashboards.yml` se ejecuta de lunes a viernes a las 22:17 UTC
   (tras el cierre de Wall Street). También se puede lanzar a mano desde *Actions → Tableros · datos diarios → Run workflow*.
2. Ejecuta `scripts/actualizar.py`, que descarga los datos de **Yahoo Finance** y **FRED** (sin claves)
   y escribe los CSV en `data/`.
3. Hace commit de `data/` en `main` y publica el repositorio en **GitHub Pages**.

Si una fuente falla, se conserva el CSV del día anterior y el aviso aparece en la barra superior de cada tablero.

## Qué es automático y qué no

| Tablero | Automático | A mano (`manual/`) |
|---|---|---|
| Recesión | XLP:XLY interanual y a 5 semanas («terremoto»), curva 10-2 años (FRED `T10Y2Y`), variación semanal de Nasdaq 100, S&P 500 y Nikkei, defensivos (XLV, XLP) frente a máximos | Margin debt, amplitud NYSE, fallo de máximos, clústeres históricos |
| Canarios | JNK, BKLN (y su máximo), TLT:JNK y su media de 50 semanas, cotización del oro | Umbrales de JNK y BKLN, ratio S&P 500 : bonos, niveles técnicos del oro, correcciones, midterms |
| Liquidez | Todo: WALCL, WTREGEN, RRPONTSYD, M2SL, FEDFUNDS, SPY y RSP | — |

Para cambiar un dato manual, edita el CSV en `manual/` y haz commit; la siguiente ejecución lo copia a `data/`.

## Estructura

```
  index.html                 portada
  recesion/  canarios/       index.html + contenido.html (página original del tablero)
  liquidez/index.html        versión web del dashboard de Streamlit
  liquidez/streamlit/        app.py y datos.py originales (lee data/liquidez/liquidez_usa.csv)
  assets/                    tema, barra superior y dash-shim.js (motor que ejecuta las páginas originales)
  manual/                    valores del artículo, editables a mano
  data/                      CSV generados cada día + estado.json
  scripts/                   actualizar.py, tests y requirements.txt
```

## Uso local

```bash
pip install -r scripts/requirements.txt
python scripts/actualizar.py
python -m http.server 8000
```

App Streamlit: `pip install streamlit plotly` y `cd liquidez/streamlit && streamlit run app.py`.

Tests: `python -m pytest -q scripts`.

## Primera puesta en marcha

1. *Settings → Pages → Source*: elegir **GitHub Actions**.
2. *Actions → Tableros · datos diarios → Run workflow* para tener datos sin esperar a la noche.
