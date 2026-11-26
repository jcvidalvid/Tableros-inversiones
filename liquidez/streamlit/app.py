import os
import pathlib

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots
from datetime import datetime

from datos import cargar_datos

# CSV que genera cada día la GitHub Action (si existe, la app abre al instante).
CSV_DIARIO = pathlib.Path(__file__).resolve().parents[2] / "data" / "liquidez" / "liquidez_usa.csv"

st.set_page_config(page_title="Liquidez EE. UU.", layout="wide")
st.title("Dashboard de liquidez – Mercado EE. UU.")


@st.cache_data(ttl=3600)
def get_data(start):
    if os.path.exists(CSV_DIARIO):
        df = pd.read_csv(CSV_DIARIO, index_col=0, parse_dates=True)
        return df[df.index >= start]
    return cargar_datos(start=start)


start = st.sidebar.date_input("Desde", datetime(2018, 1, 1))
periodo = st.sidebar.radio("Comparar con", ["Día anterior", "Hace 1 semana", "Hace 1 mes"])
lag = {"Día anterior": 1, "Hace 1 semana": 5, "Hace 1 mes": 21}[periodo]

df = get_data(datetime.combine(start, datetime.min.time()))

# Variación diaria de cada indicador
diaria = df[["net_liquidity", "m2", "fed_funds", "spy_dollar_volume", "breadth_rsp_spy"]].diff()

last, prev = df.iloc[-1], df.iloc[-1 - lag]
st.caption(f"Último dato: {df.index[-1]:%d/%m/%Y} · comparado con: {df.index[-1 - lag]:%d/%m/%Y}")
c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Liquidez neta (mm $)", f"{last.net_liquidity:,.0f}", f"{last.net_liquidity - prev.net_liquidity:,.0f}")
c2.metric("M2 (mm $)", f"{last.m2:,.0f}", f"{last.m2 - prev.m2:,.0f}")
c3.metric("Fed Funds (%)", f"{last.fed_funds:.2f}", f"{last.fed_funds - prev.fed_funds:.2f}")
c4.metric("Volumen SPY (mm $)", f"{last.spy_dollar_volume/1e9:,.1f}", f"{(last.spy_dollar_volume - prev.spy_dollar_volume)/1e9:,.1f}")
c5.metric("Amplitud RSP/SPY", f"{last.breadth_rsp_spy:.3f}", f"{last.breadth_rsp_spy - prev.breadth_rsp_spy:.3f}")

# Liquidez neta vs SPY
fig = make_subplots(specs=[[{"secondary_y": True}]])
fig.add_trace(go.Scatter(x=df.index, y=df.net_liquidity, name="Liquidez neta"), secondary_y=False)
fig.add_trace(go.Scatter(x=df.index, y=df.spy_close, name="SPY"), secondary_y=True)
fig.update_layout(title="Liquidez neta vs. SPY", height=450)
st.plotly_chart(fig, use_container_width=True)


# Cambios día a día (barras: verde entra, rojo sale)
def barras(serie, titulo):
    colores = ["green" if v >= 0 else "red" for v in serie.fillna(0)]
    return go.Figure(go.Bar(x=serie.index, y=serie, marker_color=colores)).update_layout(title=titulo)


st.subheader("Variación diaria")
d1, d2 = st.columns(2)
d1.plotly_chart(barras(diaria.net_liquidity, "Cambio diario de liquidez neta (mm $)"), use_container_width=True)
d2.plotly_chart(barras(diaria.spy_dollar_volume / 1e9, "Cambio diario de volumen SPY (mm $)"), use_container_width=True)

st.subheader("Niveles")
col1, col2 = st.columns(2)
col1.plotly_chart(go.Figure(go.Scatter(x=df.index, y=df.spy_dollar_vol_20d)).update_layout(title="Volumen en dólares SPY (media 20d)"), use_container_width=True)
col2.plotly_chart(go.Figure(go.Scatter(x=df.index, y=df.breadth_rsp_spy)).update_layout(title="Amplitud RSP/SPY"), use_container_width=True)
col3, col4 = st.columns(2)
col3.plotly_chart(go.Figure(go.Scatter(x=df.index, y=df.m2)).update_layout(title="M2"), use_container_width=True)
col4.plotly_chart(go.Figure(go.Scatter(x=df.index, y=df.fed_funds)).update_layout(title="Fed Funds"), use_container_width=True)

st.subheader("Tabla diaria")
st.dataframe(df.join(diaria, rsuffix="_cambio").sort_index(ascending=False).head(30))

st.download_button("Descargar CSV", df.to_csv(), "liquidez_usa.csv")
