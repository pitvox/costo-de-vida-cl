"""Mercados mayoristas de frutas y hortalizas fuera de Santiago (punto 4 del
diagnóstico): el conteo por mercado y la vara de mayoristas.py.

  python analisis/regiones/mayoristas_regiones.py

Importa las reglas de mayoristas.py (medida de la unidad, banda de limpieza,
volumen dudoso, mínimo de 52 semanas) y las aplica a cada mercado por
separado; mayoristas.py no se modifica. Escribe en resultados/:
  mayoristas_mercados.csv           por mercado: desde, hasta, filas, productos,
                                    semanas, y lo mismo en 2026
  mayoristas_productos_anio.csv     productos con filas por mercado y año
  mayoristas_vara.csv               series por kilo que pasan la vara
  mayoristas_brecha_lo_valledor.csv promedio simple semanal de cada mercado
                                    sobre el de Lo Valledor, últimas 52 semanas

La brecha entre mercados mezcla variedades, calidades y orígenes distintos:
es una primera mirada, no una comparación de producto idéntico.

Fuente: ODEPA, precios mayoristas de frutas y hortalizas (CC BY 4.0).
"""
import glob
import os
import sys
import warnings

import numpy as np
import pandas as pd

from comun import REPO, RESULTADOS, ruta

sys.path.insert(0, REPO)
import mayoristas as M  # noqa: E402

CATEGORICAS = ("mercado", "subsector", "producto", "unidad", "base")
LO_VALLEDOR = "Mercado Mayorista Lo Valledor de Santiago"


def leer(csv: str) -> pd.DataFrame:
    """Como mayoristas.leer_csv, sin el filtro de la RM y con la región."""
    df = pd.read_csv(csv, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    df.columns = [c.strip() for c in df.columns]
    unidad = df["Unidad de comercializacion"].str.strip()
    med = {u: M.medida(u) or (None, np.nan, np.nan) for u in unidad.unique()}
    out = pd.DataFrame({
        "fecha": pd.to_datetime(df["Fecha"].str.strip(), format="%Y-%m-%d", errors="coerce"),
        "idr": df["ID region"].str.strip(), "region": df["Region"].str.strip(),
        "mercado": df["Mercado"].str.strip(), "subsector": df["Subsector"].str.strip(),
        "producto": df["Producto"].str.strip(), "unidad": unidad,
        "base": unidad.map(lambda u: med[u][0]),
        "por_precio": unidad.map(lambda u: med[u][1]).astype(float),
        "por_volumen": unidad.map(lambda u: med[u][2]).astype(float),
        "precio": M._numero(df["Precio promedio"]), "volumen": M._numero(df["Volumen"])})
    out = out[out["fecha"].notna()]
    out["semana"] = M.lunes(out["fecha"])
    for producto, uni, mercado, desde, hasta in M.VOLUMEN_INCIERTO:
        incierto = ((out["producto"] == producto) & out["unidad"].str.startswith(uni)
                    & (out["mercado"] == mercado) & out["fecha"].between(desde, hasta))
        out.loc[incierto, "por_volumen"] = np.nan
    out["precio_base"] = out["precio"] / out["por_precio"]
    out["volumen_base"] = out["volumen"] * out["por_volumen"]
    for c in ("idr", "region") + CATEGORICAS:
        out[c] = out[c].astype("category")
    return out.reset_index(drop=True)


def main():
    warnings.simplefilter("ignore")
    carpeta = ruta("odepa", "precios-mayoristas-de-frutas-y-hortalizas")
    df = pd.concat([leer(c) for c in sorted(glob.glob(os.path.join(carpeta, "*.csv")))],
                   ignore_index=True)
    print(len(df), "filas;", df["fecha"].min().date(), "a", df["fecha"].max().date())
    k = ["idr", "region", "mercado"]
    g = df.groupby(k, observed=True).agg(desde=("fecha", "min"), hasta=("fecha", "max"),
                                         filas=("fecha", "size"), productos=("producto", "nunique"),
                                         semanas=("semana", "nunique"))
    d26 = df[df["fecha"].dt.year == 2026].groupby(k, observed=True)
    g["filas_2026"] = d26.size()
    g["productos_2026"] = d26["producto"].nunique()
    g["semanas_2026"] = d26["semana"].nunique()
    g["dias_por_semana_2026"] = (d26["fecha"].nunique() / g["semanas_2026"]).round(1)
    g.reset_index().to_csv(f"{RESULTADOS}/mayoristas_mercados.csv", index=False)
    pd.set_option("display.width", 250)
    print(g.to_string())
    (df.groupby([df["fecha"].dt.year.rename("anio"), "mercado"], observed=True)["producto"].nunique()
     .unstack().fillna(0).astype(int).to_csv(f"{RESULTADOS}/mayoristas_productos_anio.csv"))

    ult = df["semana"].max()
    ini52 = ult - pd.Timedelta(weeks=51)
    del_sitio = set(M.EQUIVALENCIAS.values())
    vara, series = [], {}
    for (idr, mercado), x in df.groupby(["idr", "mercado"], observed=True):
        x = x.copy()
        for c in CATEGORICAS:
            x[c] = x[c].astype(str).astype("category")
        arm = M.armar(x)
        kg = {s: pd.DataFrame(v["kg"]["semanas"]).assign(
                  semana=lambda t: pd.to_datetime(t["semana"])).set_index("semana")
              for s, v in arm["productos"].items() if "kg" in v}
        series[str(mercado)] = kg
        vig = {s for s, t in kg.items() if t.index[-1] >= ult - pd.Timedelta(weeks=4)}
        vara.append({"id_region": idr, "mercado": str(mercado),
                     "productos_con_filas": int(x["producto"].nunique()),
                     "series_por_kilo": len(kg), "series_fuera": len(arm["fuera"]),
                     "con_precio_ultimas_4_semanas": len(vig),
                     "con_26_semanas_de_las_ultimas_52": int(sum((t.index >= ini52).sum() >= 26
                                                                 for t in kg.values())),
                     "de_los_45_del_sitio": len(set(kg) & del_sitio),
                     "de_los_45_con_precio_reciente": len(vig & del_sitio),
                     "primer_anio": int(x["fecha"].dt.year.min())})
        print(vara[-1], flush=True)
    pd.DataFrame(vara).to_csv(f"{RESULTADOS}/mayoristas_vara.csv", index=False)

    lv, filas = series[LO_VALLEDOR], []
    for mercado, kg in series.items():
        if "Santiago" in mercado:
            continue
        for s, t in kg.items():
            if s not in lv:
                continue
            j = pd.concat([t["precio_simple"], lv[s]["precio_simple"]], axis=1,
                          keys=["m", "lv"], sort=True).dropna()
            w = j[j.index >= ini52]
            if len(w) < 26:
                continue
            ys = [(a["m"].mean() / a["lv"].mean() - 1) * 100
                  for a in (j[j.index.year == y] for y in range(2022, 2027)) if len(a) >= 20]
            filas.append({"mercado": mercado, "slug": s, "semanas_52": len(w),
                          "precio_mercado": round(w["m"].mean()), "precio_lo_valledor": round(w["lv"].mean()),
                          "brecha_pct": round((w["m"].mean() / w["lv"].mean() - 1) * 100, 1),
                          "pct_semanas_mas_caro": round(100 * (w["m"] > w["lv"]).mean()),
                          "mismo_signo_2022_2026": bool(len(ys) >= 4 and (all(y > 0 for y in ys)
                                                                          or all(y < 0 for y in ys)))})
    t = pd.DataFrame(filas)
    t.to_csv(f"{RESULTADOS}/mayoristas_brecha_lo_valledor.csv", index=False)
    print(t.groupby("mercado").agg(productos=("slug", "size"), mediana=("brecha_pct", "median"),
                                   p25=("brecha_pct", lambda x: x.quantile(.25)),
                                   p75=("brecha_pct", lambda x: x.quantile(.75)),
                                   mismo_signo=("mismo_signo_2022_2026", "sum")).round(1).to_string())


if __name__ == "__main__":
    main()
