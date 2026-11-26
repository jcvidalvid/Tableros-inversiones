#!/usr/bin/env python3
"""Actualiza los datos de los tres tableros (Recesión, Canarios del mercado y Liquidez).

Uso:
    python scripts/actualizar.py

Fuentes gratuitas, sin claves:
- Yahoo Finance (paquete yfinance): ETF, índices y oro.
- FRED (Reserva Federal de St. Louis): balance de la Fed, TGA, repo inverso, M2,
  Fed Funds y diferencial 10-2 años.

Lo que no tiene fuente gratuita fiable (margin debt, amplitud NYSE, fallo de
máximos, ratio S&P 500 / bonos institucional, niveles técnicos del oro...) se lee
de manual/ y se mantiene a mano. Cada fila lleva la columna `fuente`
("auto" o "artículo") para que el tablero lo indique.

Si una fuente falla, se conserva el CSV anterior de ese tablero y el error queda
anotado en data/estado.json.
"""
from __future__ import annotations

import datetime as dt
import io
import json
import pathlib
import sys
import traceback
import urllib.request

import pandas as pd

BASE = pathlib.Path(__file__).resolve().parents[1]
MANUAL = BASE / "manual"
DATA = BASE / "data"

# Fecha de las lecturas del artículo: los máximos de referencia se recalculan desde aquí.
FECHA_ARTICULO = "2026-11-06"


# --------------------------------------------------------------------------- descargas
# Se dejan como funciones de módulo para poder sustituirlas en los tests.

def descargar_precios(tickers: list[str], start: str) -> dict[str, pd.DataFrame]:
    """Devuelve {ticker: DataFrame con columnas close (sin ajustar) y adj (ajustado)}."""
    import yfinance as yf

    raw = yf.download(tickers, start=start, auto_adjust=False, progress=False, threads=False,
                      multi_level_index=True)
    if raw is None or raw.empty:
        raise RuntimeError(f"Yahoo Finance no devolvió datos para {tickers}")
    out = {}
    for t in tickers:
        df = pd.DataFrame({
            "close": raw["Close"][t],
            "adj": raw["Adj Close"][t],
            "volume": raw["Volume"][t],
        }).dropna(subset=["close"])
        if df.empty:
            raise RuntimeError(f"Sin cotizaciones para {t}")
        df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
        out[t] = df
    return out


def descargar_fred(serie: str, start: str) -> pd.Series:
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={serie}&cosd={start}"
    req = urllib.request.Request(url, headers={"User-Agent": "estacion-trading-dashboards"})
    with urllib.request.urlopen(req, timeout=60) as r:
        texto = r.read().decode("utf-8")
    df = pd.read_csv(io.StringIO(texto), index_col=0, parse_dates=True, na_values=".")
    s = pd.to_numeric(df.iloc[:, 0], errors="coerce").dropna()
    if s.empty:
        raise RuntimeError(f"FRED no devolvió datos para {serie}")
    s.name = serie
    return s


# --------------------------------------------------------------------------- utilidades

def hoy() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fmt_fecha(ts) -> str:
    return pd.Timestamp(ts).strftime("%Y-%m-%d")


def inicio_racha(cond: pd.Series) -> str:
    """Fecha en que empezó la racha actual de `cond` verdadera ('' si hoy es falsa)."""
    cond = cond.dropna().astype(bool)
    if cond.empty or not cond.iloc[-1]:
        return ""
    falsos = cond[~cond]
    if falsos.empty:
        return fmt_fecha(cond.index[0])
    return fmt_fecha(cond[cond.index > falsos.index[-1]].index[0])


def leer_manual(tablero: str, nombre: str) -> pd.DataFrame:
    return pd.read_csv(MANUAL / tablero / nombre, dtype=str, keep_default_na=False)


def guardar(df: pd.DataFrame, tablero: str, nombre: str, **kw) -> None:
    destino = DATA / tablero / nombre
    destino.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(destino, lineterminator="\n", **kw)


def num(v, dec: int) -> str:
    return f"{float(v):.{dec}f}"


# --------------------------------------------------------------------------- Recesión

def tablero_recesion(precios: dict[str, pd.DataFrame], t10y2y: pd.Series) -> dict[str, pd.DataFrame]:
    senales = leer_manual("recesion", "senales.csv")
    senales["valor"] = ""
    senales["fuente"] = "artículo"
    umbral = dict(zip(senales["id"], pd.to_numeric(senales["umbral"], errors="coerce")))

    ratio = (precios["XLP"]["adj"] / precios["XLY"]["adj"]).dropna()

    def poner(id_, valor, activa, desde):
        m = senales["id"] == id_
        senales.loc[m, "valor"] = valor
        senales.loc[m, "estado"] = "activada" if activa else "no activada"
        senales.loc[m, "desde"] = desde if activa else ""
        senales.loc[m, "fuente"] = "auto"

    # XLP:XLY interanual (252 sesiones)
    yoy = (ratio / ratio.shift(252) - 1) * 100
    u = umbral["xlp_xly_anual"]
    poner("xlp_xly_anual", num(yoy.iloc[-1], 1), yoy.iloc[-1] > u, inicio_racha(yoy > u))

    # «Terremoto»: XLP:XLY a 5 semanas (25 sesiones)
    c5 = (ratio / ratio.shift(25) - 1) * 100
    u = umbral["terremoto"]
    poner("terremoto", num(c5.iloc[-1], 1), c5.iloc[-1] > u, inicio_racha(c5 > u))

    # Curva 2-10: estrechamiento en una sesión, en puntos básicos (positivo = se estrecha)
    estrecha = -(t10y2y.diff() * 100).dropna()
    u = umbral["curva_2s10s"]
    recientes = estrecha.tail(5)
    eventos = recientes[recientes >= u]
    poner("curva_2s10s", num(estrecha.iloc[-1], 0), not eventos.empty,
          fmt_fecha(eventos.index[-1]) if not eventos.empty else "")

    # Variación de la última semana (cierre de hoy frente al último cierre de hace 7 días o antes)
    filas = []
    for t, nombre in (("^N225", "Nikkei 225"), ("^NDX", "Nasdaq 100"), ("^GSPC", "S&P 500")):
        c = precios[t]["close"]
        ult = c.index[-1]
        base = c[c.index <= ult - pd.Timedelta(days=7)]
        filas.append({"indice": nombre, "variacion_pct": round((c.iloc[-1] / base.iloc[-1] - 1) * 100, 2),
                      "desde": fmt_fecha(base.index[-1]), "hasta": fmt_fecha(ult)})
    semana = pd.DataFrame(filas).sort_values("variacion_pct")

    # Defensivos: distancia al máximo histórico (precios ajustados)
    filas = []
    for t, sector in (("XLV", "Salud"), ("XLP", "Consumo básico")):
        a = precios[t]["adj"]
        maximo = a.max()
        dist = (a.iloc[-1] / maximo - 1) * 100
        estado = "Máximos históricos" if dist >= -0.5 else f"A {abs(dist):.1f} % del máximo".replace(".", ",")
        filas.append({"ticker": t, "sector": sector, "estado": estado,
                      "fecha": fmt_fecha(a.idxmax()), "distancia_pct": round(dist, 2)})
    defensivos = pd.DataFrame(filas)

    return {
        "senales.csv": senales,
        "semana.csv": semana,
        "defensivos.csv": defensivos,
        "episodios.csv": leer_manual("recesion", "episodios.csv"),
    }


# --------------------------------------------------------------------------- Canarios

def tablero_canarios(precios: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    ind = leer_manual("canarios", "indicadores.csv")
    ind["fuente"] = "artículo"

    def ultimo(t):
        return precios[t]["close"].iloc[-1]

    def maximo_desde(t):
        c = precios[t]["close"]
        return c[c.index >= FECHA_ARTICULO].max() if (c.index >= FECHA_ARTICULO).any() else float("nan")

    for id_, t in (("jnk", "JNK"), ("bkln", "BKLN")):
        m = ind["id"] == id_
        ind.loc[m, "valor"] = num(ultimo(t), 2)
        ref = float(ind.loc[m, "referencia"].iloc[0])
        nuevo_max = maximo_desde(t)
        if pd.notna(nuevo_max) and nuevo_max > ref:
            ind.loc[m, "referencia"] = num(nuevo_max, 2)
        ind.loc[m, "fuente"] = "auto"

    # TLT:JNK y su media de 50 semanas (umbral de alerta)
    r = (precios["TLT"]["close"] / precios["JNK"]["close"]).dropna()
    semanal = r.resample("W-FRI").last().dropna()
    m = ind["id"] == "tlt_jnk"
    ind.loc[m, "valor"] = num(r.iloc[-1], 3)
    if len(semanal) >= 50:
        ind.loc[m, "umbral"] = num(semanal.rolling(50).mean().iloc[-1], 3)
    ind.loc[m, "fuente"] = "auto"

    oro = leer_manual("canarios", "oro_niveles.csv")
    oro["fuente"] = "artículo"
    m = oro["nivel"] == "precio"
    oro.loc[m, "valor"] = num(ultimo("GC=F"), 0)
    oro.loc[m, "fuente"] = "auto"

    return {
        "indicadores.csv": ind,
        "oro_niveles.csv": oro,
        "oro_midterms.csv": leer_manual("canarios", "oro_midterms.csv"),
        "correcciones.csv": leer_manual("canarios", "correcciones.csv"),
    }


# --------------------------------------------------------------------------- Liquidez

FRED_LIQUIDEZ = {
    "WALCL": "fed_balance",
    "WTREGEN": "tga",
    "RRPONTSYD": "reverse_repo",
    "M2SL": "m2",
    "FEDFUNDS": "fed_funds",
}


def tablero_liquidez(precios: dict[str, pd.DataFrame], fred: dict[str, pd.Series]) -> pd.DataFrame:
    macro = pd.concat([fred[k].rename(v) for k, v in FRED_LIQUIDEZ.items()], axis=1, sort=True)
    macro["fed_balance"] /= 1000  # millones -> miles de millones
    macro["tga"] /= 1000
    macro = macro.ffill()
    macro["net_liquidity"] = macro["fed_balance"] - macro["tga"] - macro["reverse_repo"]

    spy, rsp = precios["SPY"], precios["RSP"]
    market = pd.DataFrame(index=spy.index)
    market["spy_close"] = spy["adj"]
    market["spy_dollar_volume"] = spy["adj"] * spy["volume"]
    market["spy_dollar_vol_20d"] = market["spy_dollar_volume"].rolling(20).mean()
    market["breadth_rsp_spy"] = rsp["adj"] / spy["adj"]

    # Las series macro se alinean con los días de mercado arrastrando el último dato publicado.
    macro = macro.reindex(market.index.union(macro.index)).ffill().reindex(market.index)
    df = market.join(macro).dropna()
    df.index.name = "date"
    return df.round({"spy_close": 2, "spy_dollar_volume": 0, "spy_dollar_vol_20d": 0, "breadth_rsp_spy": 5,
                     "fed_balance": 1, "tga": 1, "reverse_repo": 1, "m2": 1, "fed_funds": 2, "net_liquidity": 1})


# --------------------------------------------------------------------------- principal

def main() -> int:
    estado = {"actualizado": hoy(), "tableros": {}, "errores": []}
    inicio = "2018-01-01"

    def intentar(nombre, fn):
        try:
            fn()
            estado["tableros"][nombre] = {"ok": True, "actualizado": hoy()}
        except Exception as e:  # se conserva el CSV anterior
            traceback.print_exc()
            estado["tableros"][nombre] = {"ok": False}
            estado["errores"].append(f"{nombre}: {type(e).__name__}: {e}")

    cache: dict = {}

    def precios(tickers, start=inicio):
        falta = [t for t in tickers if t not in cache]
        if falta:
            cache.update(descargar_precios(falta, start))
        return cache

    def recesion():
        p = precios(["XLP", "XLY", "XLV", "^N225", "^NDX", "^GSPC"])
        curva = descargar_fred("T10Y2Y", "2024-01-01")
        for nombre, df in tablero_recesion(p, curva).items():
            guardar(df, "recesion", nombre, index=False)

    def canarios():
        p = precios(["JNK", "TLT", "BKLN", "GC=F"])
        for nombre, df in tablero_canarios(p).items():
            guardar(df, "canarios", nombre, index=False)

    def liquidez():
        p = precios(["SPY", "RSP"])
        fred = {k: descargar_fred(k, inicio) for k in FRED_LIQUIDEZ}
        guardar(tablero_liquidez(p, fred), "liquidez", "liquidez_usa.csv", date_format="%Y-%m-%d")

    intentar("recesion", recesion)
    intentar("canarios", canarios)
    intentar("liquidez", liquidez)

    # Conserva la última fecha buena de cada tablero que haya fallado hoy.
    previo_path = DATA / "estado.json"
    if previo_path.exists():
        try:
            previo = json.loads(previo_path.read_text(encoding="utf-8"))
            for k, v in estado["tableros"].items():
                if not v["ok"] and k in previo.get("tableros", {}):
                    v["actualizado"] = previo["tableros"][k].get("actualizado")
        except (ValueError, OSError):
            pass

    previo_path.write_text(json.dumps(estado, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(estado, ensure_ascii=False, indent=2))
    return 1 if len(estado["errores"]) == 3 else 0


if __name__ == "__main__":
    sys.exit(main())
