"""Tests de actualizar.py con datos sintéticos (sin red)."""
import json
import pathlib
import sys

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import actualizar as A  # noqa: E402


def serie(valores, fin="2026-11-06"):
    idx = pd.bdate_range(end=fin, periods=len(valores))
    return pd.Series(np.asarray(valores, dtype=float), index=idx)


def precio(valores, fin="2026-11-06"):
    s = serie(valores, fin)
    return pd.DataFrame({"close": s, "adj": s, "volume": 1_000_000.0})


def mercado(n=400, xlp_sube=0.0):
    """Precios sintéticos; xlp_sube > 0 hace subir XLP:XLY en las últimas 25 sesiones."""
    base = np.linspace(100, 110, n)
    xlp = base.copy()
    xlp[-25:] *= np.linspace(1, 1 + xlp_sube, 25)
    return {
        "XLP": precio(xlp), "XLY": precio(base), "XLV": precio(np.linspace(150, 160, n)),
        "^N225": precio(np.linspace(40000, 38000, n)), "^NDX": precio(np.linspace(20000, 21000, n)),
        "^GSPC": precio(np.linspace(6000, 6100, n)),
        "JNK": precio(np.full(n, 92.0)), "TLT": precio(np.full(n, 85.0)), "BKLN": precio(np.full(n, 20.5)),
        "GC=F": precio(np.full(n, 4150.0)), "SPY": precio(np.linspace(500, 600, n)),
        "RSP": precio(np.linspace(150, 170, n)),
    }


# ---------------------------------------------------------------- inicio_racha

def test_inicio_racha_feliz():
    c = serie([0, 0, 1, 1, 1]) > 0.5
    assert A.inicio_racha(c) == A.fmt_fecha(c.index[2])


def test_inicio_racha_inactiva_devuelve_vacio():
    assert A.inicio_racha(serie([1, 1, 0]) > 0.5) == ""


def test_inicio_racha_siempre_activa():
    c = serie([1, 1, 1]) > 0.5
    assert A.inicio_racha(c) == A.fmt_fecha(c.index[0])


# ---------------------------------------------------------------- Recesión

def test_recesion_feliz_sin_terremoto():
    curva = serie(np.full(30, 0.50))
    out = A.tablero_recesion(mercado(), curva)
    s = out["senales.csv"].set_index("id")
    assert s.loc["terremoto", "estado"] == "no activada"
    assert s.loc["curva_2s10s", "estado"] == "no activada"
    assert s.loc["terremoto", "fuente"] == "auto"
    assert s.loc["margin_debt", "fuente"] == "artículo"  # manual intacto
    assert list(out["semana.csv"]["indice"])[0] == "Nikkei 225"  # el que más cae primero
    assert out["defensivos.csv"].set_index("ticker").loc["XLV", "estado"] == "Máximos históricos"


def test_recesion_detecta_terremoto_y_curva():
    vals = np.full(30, 0.50)
    vals[-2] = 0.70  # cae 15 pb en la última sesión
    out = A.tablero_recesion(mercado(xlp_sube=0.15), serie(vals))
    s = out["senales.csv"].set_index("id")
    assert s.loc["terremoto", "estado"] == "activada"
    assert s.loc["curva_2s10s", "estado"] == "activada"
    assert s.loc["curva_2s10s", "valor"] == "20"
    assert s.loc["curva_2s10s", "desde"] == A.fmt_fecha(serie(vals).index[-1])


def test_recesion_error_si_falta_un_ticker():
    p = mercado()
    del p["XLY"]
    with pytest.raises(KeyError):
        A.tablero_recesion(p, serie(np.full(30, 0.5)))


# ---------------------------------------------------------------- Canarios

def test_canarios_feliz():
    out = A.tablero_canarios(mercado())
    i = out["indicadores.csv"].set_index("id")
    assert i.loc["jnk", "valor"] == "92.00"
    assert i.loc["tlt_jnk", "valor"] == "0.924"
    assert i.loc["tlt_jnk", "umbral"] == "0.924"  # media de 50 semanas de una serie plana
    assert i.loc["spx_bonos", "fuente"] == "artículo"
    assert out["oro_niveles.csv"].set_index("nivel").loc["precio", "valor"] == "4150"


def test_canarios_nuevo_maximo_sube_referencia():
    p = mercado()
    p["JNK"] = precio(np.r_[np.full(399, 92.0), 96.0])
    i = A.tablero_canarios(p)["indicadores.csv"].set_index("id")
    assert i.loc["jnk", "referencia"] == "96.00"


def test_canarios_error_sin_oro():
    p = mercado()
    del p["GC=F"]
    with pytest.raises(KeyError):
        A.tablero_canarios(p)


# ---------------------------------------------------------------- Liquidez

def fred_sintetico():
    fin = "2026-11-06"
    sem = pd.date_range(end=fin, periods=60, freq="W-WED")
    mes = pd.date_range(end=fin, periods=15, freq="MS")
    return {
        "WALCL": pd.Series(7_000_000.0, index=sem), "WTREGEN": pd.Series(800_000.0, index=sem),
        "RRPONTSYD": pd.Series(100.0, index=pd.bdate_range(end=fin, periods=400)),
        "M2SL": pd.Series(21_000.0, index=mes), "FEDFUNDS": pd.Series(4.0, index=mes),
    }


def test_liquidez_feliz():
    df = A.tablero_liquidez(mercado(), fred_sintetico())
    assert not df.empty
    assert df["net_liquidity"].iloc[-1] == pytest.approx(7000 - 800 - 100)
    assert df["spy_dollar_vol_20d"].notna().all()


def test_liquidez_rellena_series_mensuales():
    df = A.tablero_liquidez(mercado(), fred_sintetico())
    assert df["m2"].nunique() == 1 and df["fed_funds"].iloc[-1] == 4.0


def test_liquidez_error_sin_fred():
    f = fred_sintetico()
    del f["M2SL"]
    with pytest.raises(KeyError):
        A.tablero_liquidez(mercado(), f)


# ---------------------------------------------------------------- integración

def test_main_escribe_csv_y_estado(tmp_path, monkeypatch):
    for sub in ("recesion", "canarios"):
        (tmp_path / "manual" / sub).mkdir(parents=True)
        for f in (A.MANUAL / sub).glob("*.csv"):
            (tmp_path / "manual" / sub / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(A, "MANUAL", tmp_path / "manual")
    monkeypatch.setattr(A, "DATA", tmp_path / "data")
    (tmp_path / "data").mkdir()
    m = mercado()
    monkeypatch.setattr(A, "descargar_precios", lambda ts, start: {t: m[t] for t in ts})
    fred = {**fred_sintetico(), "T10Y2Y": serie(np.full(30, 0.5))}
    monkeypatch.setattr(A, "descargar_fred", lambda s, start: fred[s])

    assert A.main() == 0
    estado = json.loads((tmp_path / "data" / "estado.json").read_text(encoding="utf-8"))
    assert estado["errores"] == [] and all(v["ok"] for v in estado["tableros"].values())
    assert (tmp_path / "data" / "liquidez" / "liquidez_usa.csv").exists()
    assert (tmp_path / "data" / "recesion" / "senales.csv").exists()


def test_main_fallo_conserva_csv_previo(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "DATA", tmp_path)
    (tmp_path / "canarios").mkdir()
    (tmp_path / "canarios" / "indicadores.csv").write_text("previo\n", encoding="utf-8")

    def falla(*a, **k):
        raise RuntimeError("sin red")

    monkeypatch.setattr(A, "descargar_precios", falla)
    monkeypatch.setattr(A, "descargar_fred", falla)
    assert A.main() == 1
    assert (tmp_path / "canarios" / "indicadores.csv").read_text(encoding="utf-8") == "previo\n"
    assert len(json.loads((tmp_path / "estado.json").read_text(encoding="utf-8"))["errores"]) == 3
