"""Los quiebres de sectores del Biobío (punto 2 del diagnóstico): cuánto
pesaban los sectores que salieron en 2018 y 2020, cómo cotizaban frente a los
que quedaron, y las filas de feria libre por trimestre en la pandemia.

  python analisis/regiones/sectores.py

La entrada y salida de cada sector en todas las regiones está en
resultados/resumen_regiones.json ("sectores").
"""
import numpy as np
import pandas as pd

from comun import REGIONES, cargar

SALEN = {"Chillán", "Chillán Viejo", "Bulnes", "San Carlos", "Los Ángeles"}


def main():
    df = cargar()
    x = df[(df["idr"] == "8") & (df["fecha"] >= "2016-01-01") & (df["fecha"] < "2018-09-01")].copy()
    x["g"] = np.where(x["sector"].astype(str).isin(SALEN), "salen", "quedan")
    x["clave"] = x["ProductoBase"].str.lower().str.replace(r"\s+", "", regex=True)
    x["tipo"] = x["tipo"].astype(str)
    print(f"Biobío, de 2016 a agosto de 2018: los sectores que salen son el "
          f"{100 * (x['g'] == 'salen').mean():.1f}% de las filas")
    m = (x.groupby(["clave", "Unidad", "tipo", "fecha", "g"], observed=True)["Precio promedio"]
         .mean().unstack("g").dropna())
    r = (m["salen"] / m["quedan"]).groupby(level=["clave", "tipo"]).agg(["median", "size"])
    r = r[r["size"] >= 52]
    print("precio de los que salen sobre el de los que quedan (mismo producto, unidad, tipo y "
          "semana; mediana de las medianas por producto):")
    print(r["median"].groupby(level="tipo").agg(["median", "size"]).round(3).to_string())
    for idr in ("8", "4", "13"):
        y = df[(df["idr"] == idr) & (df["tipo"] == "Feria libre")
               & (df["fecha"] >= "2019-01-01") & (df["fecha"] < "2023-01-01")]
        print(REGIONES[idr], "filas de feria libre por trimestre:")
        print(y.groupby(y["fecha"].dt.to_period("Q")).size().to_frame("filas").T.to_string())


if __name__ == "__main__":
    main()
