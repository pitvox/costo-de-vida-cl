"""Piezas comunes del diagnóstico regional (fase 1, solo lectura).

No toca indices.py, mayoristas.py ni el sitio: importa sus reglas y las aplica
a las filas de cada región. Los CSV de ODEPA y el indices.json publicado se
guardan en una carpeta de trabajo fuera del repo (REGIONES_TRABAJO, por
omisión .cache/regiones, que está en .gitignore).

Fuente: ODEPA, Oficina de Estudios y Políticas Agrarias, datos abiertos
(datos.odepa.gob.cl), licencia CC BY 4.0. Elaboración propia.
"""
import contextlib
import io
import json
import os
import re
import sys

import numpy as np
import pandas as pd

AQUI = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(AQUI))
sys.path.insert(0, REPO)
import indices as I  # noqa: E402

TRABAJO = os.environ.get("REGIONES_TRABAJO", os.path.join(REPO, ".cache", "regiones"))
RESULTADOS = os.path.join(AQUI, "resultados")
REGIONES = {"15": "Arica y Parinacota", "4": "Coquimbo", "5": "Valparaíso",
            "13": "Metropolitana", "7": "Maule", "16": "Ñuble", "8": "Biobío",
            "9": "La Araucanía", "10": "Los Lagos"}
ORDEN = ["15", "4", "5", "13", "7", "16", "8", "9", "10"]   # de norte a sur


def ruta(*partes):
    return os.path.join(TRABAJO, *partes)


def sitio() -> dict:
    """El indices.json publicado en carestia.cl (lo baja descargar.py)."""
    with open(ruta("sitio", "indices.json"), encoding="utf-8") as fh:
        return json.load(fh)


def ultima_semana(d: dict = None) -> pd.Timestamp:
    """La última semana del sitio publicado: el corte de todo el diagnóstico,
    para que lo que se cite de la RM cuadre con el sitio."""
    d = d or sitio()
    return max(pd.Timestamp(i["real"][-1]["time"]) for i in d["indices"].values())


def ipc_del_sitio(d: dict = None) -> pd.Series:
    """Niveles mensuales del IPC (escala arbitraria) leídos del propio sitio:
    en cada semana, real / nominal de los 4 índices es ipc_hoy / ipc del mes
    del lunes. Se suman los 4 índices del mes para bajar el error de redondeo
    a pesos enteros. Parte en el primer mes con algún índice (mayo de 2008)."""
    d = d or sitio()
    real, nom = {}, {}
    for ind in d["indices"].values():
        for p in ind["real"]:
            real[p["time"]] = real.get(p["time"], 0) + p["value"]
        for p in ind["nominal"]:
            nom[p["time"]] = nom.get(p["time"], 0) + p["value"]
    t = pd.DataFrame({"real": pd.Series(real), "nom": pd.Series(nom)}).dropna()
    t.index = pd.to_datetime(t.index)
    f = t.groupby(t.index.to_period("M")).sum()
    ipc = 100.0 / (f["real"] / f["nom"])
    ipc.index = ipc.index.to_timestamp()
    return ipc.rename("ipc")


def a_pesos_de_hoy(s: pd.Series, ipc: pd.Series) -> pd.Series:
    """Una serie nominal en pesos del último IPC, como indices.py
    (merge_asof hacia atrás sobre el lunes de la semana)."""
    izq = s.rename("n").rename_axis("fecha").reset_index().sort_values("fecha")
    der = ipc.rename("ipc").rename_axis("fecha").reset_index().sort_values("fecha")
    m = pd.merge_asof(izq, der, on="fecha", direction="backward").set_index("fecha")
    return m["n"] * float(ipc.iloc[-1]) / m["ipc"]


def cargar() -> pd.DataFrame:
    """Las filas de precios al consumidor de todas las regiones (cargar.py)."""
    return pd.read_pickle(ruta("consumidor.pkl"))


def catalogo(df: pd.DataFrame, ipc: pd.Series):
    """indices.series_productos sobre las filas dadas (las de una región):
    la misma vara del catálogo de la RM. Devuelve (productos, descartes de 8
    semanas, descartes de 52 semanas, descartes por puntos, texto del log)."""
    d, a, p = [], [], []
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        out = I.series_productos(df, ipc, d, a, p)
    return out, d, a, p, buf.getvalue()


def serie(prod: dict) -> pd.Series:
    """La serie semanal de un producto del formato compacto de indices.json."""
    idx = pd.date_range(prod["t0"], periods=len(prod["v"]), freq="7D")
    return pd.Series([np.nan if x is None else x for x in prod["v"]], index=idx, dtype=float)


def seleccion(df: pd.DataFrame):
    """Las filas de cada producto como las elige indices.series_productos
    (dos pasadas: los de las canastas por texto, el resto por nombre sin
    espacios), ya en su unidad (de_su_unidad). Rinde (slug, etiqueta, base,
    contenido, filas). Se usa para mirar dentro de cada producto (tipos de
    punto, puntos por semana); el catálogo sale siempre de catalogo()."""
    vistos = set()
    consumidos = pd.Series(False, index=df.index)
    universo = {}
    for meta in I.BASKETS.values():
        for (lab, match, _q, uni) in meta["items"]:
            universo.setdefault(match, (lab, uni))
    for match, (lab, uni) in universo.items():
        mask = df["ProductoBase"].str.contains(match, case=False, na=False)
        if not mask.any():
            continue
        consumidos |= mask
        p = I.parse_envase_estricto(I.unidad_modal(df, match))
        if p is None or p[0] != uni:
            continue
        vistos.add(I._slug(lab))
        yield I._slug(lab), lab, uni, p[1], I.de_su_unidad(df[mask])
    resto = df[~consumidos]
    clave = resto["ProductoBase"].astype(str).str.lower().str.replace(r"\s+", "", regex=True)
    for _k, sub in resto.groupby(clave):
        label = re.sub(r"\s+", " ", I._modal(sub["ProductoBase"]))
        if not label:
            continue
        p = I.parse_envase_estricto(I._modal(sub["Unidad"]))
        if p is None:
            continue
        slug = I._slug(label)
        if slug in vistos:
            continue
        vistos.add(slug)
        yield slug, label, p[0], p[1], I.de_su_unidad(sub)
