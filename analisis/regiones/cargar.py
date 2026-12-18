"""Normaliza los CSV de precios al consumidor con indices._norm (la misma
lectura del sitio) y les deja al lado la región, el sector y el tipo de punto,
que indices.py descarta al quedarse con la RM. Escribe consumidor.pkl en la
carpeta de trabajo.

  python analisis/regiones/cargar.py
"""
import glob
import re

import pandas as pd

from comun import I, ruta


def main():
    frames = []
    for csv in sorted(glob.glob(ruta("odepa", "precios-consumidor", "precio_consumidor_*.csv"))):
        y = int(re.search(r"(\d{4})\.csv$", csv)[1])
        with open(csv, "rb") as fh:
            crudo = I._leer_csv(fh.read())
        n = I._norm(crudo, y)
        low = {c.lower().strip(): c for c in crudo.columns}
        for nuevo, viejo in (("idr", "id region"), ("region", "region"), ("sector", "sector"),
                             ("tipo", "tipo de punto monitoreo"), ("producto_crudo", "producto")):
            n[nuevo] = (crudo.loc[n.index, low[viejo]].astype(str).str.strip()
                        if viejo in low else "")
        frames.append(n)
        print(y, len(n), "filas, regiones", sorted(n["idr"].unique(), key=int), flush=True)
    df = pd.concat(frames, ignore_index=True)
    for c in ("idr", "region", "sector", "tipo", "Unidad", "Grupo", "Punto"):
        df[c] = df[c].astype("category")
    df.to_pickle(ruta("consumidor.pkl"))
    print(len(df), "filas;", df["fecha"].min().date(), "a", df["fecha"].max().date())


if __name__ == "__main__":
    main()
