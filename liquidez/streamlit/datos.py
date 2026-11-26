"""Descarga y prepara los indicadores de liquidez (versión local del tablero).

La lógica es la misma que usa la actualización diaria (scripts/actualizar.py),
así que este archivo solo la reutiliza. Ejecutarlo genera liquidez_usa.csv aquí.
"""
import pathlib
import sys
from datetime import datetime

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "scripts"))
import actualizar as A  # noqa: E402


def cargar_datos(start=datetime(2018, 1, 1), end=None):
    inicio = f"{start:%Y-%m-%d}"
    precios = A.descargar_precios(["SPY", "RSP"], inicio)
    fred = {k: A.descargar_fred(k, inicio) for k in A.FRED_LIQUIDEZ}
    df = A.tablero_liquidez(precios, fred)
    return df[df.index <= end] if end else df


if __name__ == "__main__":
    df = cargar_datos()
    df.to_csv("liquidez_usa.csv")
    print(df.tail())
