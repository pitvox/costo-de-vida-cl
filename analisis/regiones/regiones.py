"""Cobertura regional del precio al consumidor y catálogo por región con la
vara de la RM (puntos 1 y 2 del diagnóstico).

  python analisis/regiones/regiones.py

Corta en la última semana del sitio publicado. Antes de mirar las regiones
rehace el catálogo de la RM y lo compara con el sitio: si no calza, avisa.

Escribe en resultados/:
  cobertura_region_anio.csv        filas, productos, semanas, sectores, puntos
                                   (sector y tipo distintos) y filas por tipo
  catalogo_region_producto.csv     una fila por región y producto que pasa la
                                   vara de series_productos
  composicion_tipo_region_anio.csv participación de cada tipo de punto en las
                                   filas, por año
  resumen_regiones.json            los conteos del informe
y en la carpeta de trabajo, catalogos.pkl y seleccion.pkl para brecha.py.
"""
import json
import re

import numpy as np
import pandas as pd

from comun import (I, ORDEN, REGIONES, RESULTADOS, cargar, catalogo, ipc_del_sitio, ruta,
                   seleccion, serie, sitio, ultima_semana)

UMBRAL_PP = 15.0        # el del diagnóstico de composición
CONTINUA = 42           # semanas con precio de las últimas 52 (80%)
ANIO_COMPLETO = 40      # semanas con precio en un año calendario


def validar_rm(out: dict, d: dict) -> dict:
    """La réplica de la RM contra el sitio publicado. El IPC derivado del
    sitio parte en mayo de 2008: las semanas anteriores no se comparan."""
    vivo = d["productos"]
    forma, peor, peor_pct = [], 0.0, 0.0
    for k in set(out) & set(vivo):
        j = pd.concat([serie(out[k]), serie(vivo[k])], axis=1, keys=["r", "s"], sort=True)
        j = j[j.index >= "2008-05-05"]
        if (j["r"].isna() != j["s"].isna()).any():
            forma.append(k)        # semanas con precio en uno y no en el otro
            continue
        j = j.dropna()
        if len(j):
            peor = max(peor, float((j["r"] - j["s"]).abs().max()))
            peor_pct = max(peor_pct, float(((j["r"] - j["s"]).abs() / j["s"]).max() * 100))
    return {"replica": len(out), "sitio": len(vivo),
            "solo_replica": sorted(set(out) - set(vivo)), "solo_sitio": sorted(set(vivo) - set(out)),
            "semanas_distintas_en": sorted(forma), "peor_diferencia_pesos_resto": peor,
            "peor_diferencia_pct_resto": round(peor_pct, 2)}


def main():
    d = sitio()
    ipc = ipc_del_sitio(d)
    ult = ultima_semana(d)
    ini52 = ult - pd.Timedelta(weeks=51)
    df = cargar()
    df = df[df["fecha"] <= ult]
    df = df.assign(clave=df["ProductoBase"].astype(str).str.lower()
                   .str.replace(r"\s+", "", regex=True))
    res = {"fuente": "ODEPA, precios al consumidor (CC BY 4.0). Elaboración propia.",
           "sitio_generado": d["generado"], "ipc_mes": d["ipc_mes"],
           "ultima_semana": str(ult.date()), "ventana_52": [str(ini52.date()), str(ult.date())],
           "regiones": {}}

    # ---- cobertura cruda por región y año
    filas = []
    for r in ORDEN:
        x = df[df["idr"] == r]
        for y, g in x.groupby(x["fecha"].dt.year):
            t = g["tipo"].astype(str).value_counts()
            filas.append({"id_region": r, "region": REGIONES[r], "anio": y, "filas": len(g),
                          "productos": g["clave"].nunique(), "semanas": g["fecha"].nunique(),
                          "sectores": g["sector"].astype(str).nunique(),
                          "puntos": g["Punto"].astype(str).nunique(),
                          **{"filas_" + k: int(v) for k, v in t.items()}})
    cob = pd.DataFrame(filas).fillna(0)
    for c in cob.columns:
        if c.startswith("filas"):
            cob[c] = cob[c].astype(int)
    cob.to_csv(f"{RESULTADOS}/cobertura_region_anio.csv", index=False)

    # ---- catálogo por región con la vara de la RM
    cats, sel, prod = {}, {}, []
    for r in ORDEN:
        x = df[df["idr"] == r]
        out, de, an, pu, log = catalogo(x, ipc)
        cats[r] = out
        sel[r] = {s: (lab, base, cont, sub) for s, lab, base, cont, sub in seleccion(x)}
        if r == "13":
            res["validacion_rm"] = validar_rm(out, d)
            print("RM contra el sitio:", res["validacion_rm"], flush=True)
        por_anio, vig, cont52, en_rm, ambos = {}, 0, 0, 0, 0
        for s, p in out.items():
            v = serie(p)
            val = v.dropna()
            n52 = int(v[v.index >= ini52].notna().sum())
            vigente = bool(v.index[-1] == ult and pd.notna(v.iloc[-1]))
            esta = s in d["productos"]
            vig += vigente
            cont52 += n52 >= CONTINUA
            en_rm += esta
            ambos += vigente and esta and n52 >= CONTINUA
            yy = val.groupby(val.index.year).size()
            for y, n in yy.items():
                a = por_anio.setdefault(int(y), [0, 0])
                a[0] += 1
                a[1] += int(n >= ANIO_COMPLETO)
            prod.append({"id_region": r, "region": REGIONES[r], "slug": s, "label": p["label"],
                         "unidad": p["unidad"], "grupo": p["grupo"], "primera_semana": p["t0"],
                         "ultima_semana": str(val.index[-1].date()),
                         "semanas_con_precio": len(val), "semanas_ult52": n52,
                         "vigente": vigente, "en_catalogo_rm": esta,
                         "primer_anio_completo": next((int(y) for y, n in yy.items()
                                                       if n >= ANIO_COMPLETO), None)})
        res["regiones"][r] = {
            "nombre": REGIONES[r], "primera_fila": str(x["fecha"].min().date()),
            "productos_con_filas": int(x["clave"].nunique()), "catalogo": len(out),
            "en_catalogo_rm": en_rm, "vigentes": vig, "continuos_ult52": cont52,
            "continuos_vigentes_y_en_rm": ambos,
            "excluidos_por_unidad": len(re.findall(r"^EXCLUIDOS", log, flags=re.M)),
            "sin_semanas_publicables": re.findall(r"^SIN SEMANAS PUBLICABLES.*: (.*)$", log, flags=re.M),
            "respaldo_de_tipo": len(re.findall(r"^RESPALDO", log, flags=re.M)),
            "semanas_producto_con_filas": int(sum(v[3]["fecha"].nunique() for v in sel[r].values())),
            "semanas_descartadas_por_puntos": len(pu),
            "semanas_descartadas_8sem": len(de), "semanas_descartadas_52sem": len(an),
            "por_anio": {y: {"con_precio": a, "anio_completo": b}
                         for y, (a, b) in sorted(por_anio.items())}}
        i = res["regiones"][r]
        print(f"{REGIONES[r]}: desde {i['primera_fila']}, {i['catalogo']} en catálogo, "
              f"{i['vigentes']} vigentes, {i['continuos_vigentes_y_en_rm']} continuos y vigentes, "
              f"{i['semanas_descartadas_por_puntos']} de {i['semanas_producto_con_filas']} "
              f"semanas-producto bajo 3 puntos", flush=True)
    pd.DataFrame(prod).to_csv(f"{RESULTADOS}/catalogo_region_producto.csv", index=False)
    pd.to_pickle(cats, ruta("catalogos.pkl"))
    pd.to_pickle(sel, ruta("seleccion.pkl"))

    # ---- composición por tipo de punto y cuánto aguanta el método por tipo
    comp = []
    for r in ORDEN:
        x = df[df["idr"] == r]
        part = x.groupby([x["fecha"].dt.year, x["tipo"].astype(str)]).size().unstack(fill_value=0)
        part = part.div(part.sum(axis=1), axis=0) * 100
        anios = list(part.index)
        for n, y in enumerate(anios):
            for t in part.columns:
                comp.append({"id_region": r, "region": REGIONES[r], "anio": int(y), "tipo": t,
                             "participacion_filas_pct": round(float(part.loc[y, t]), 1),
                             "cambio_pp": None if n == 0 else
                             round(float(part.loc[y, t] - part.loc[anios[n - 1], t]), 1)})
        # el primer año de una región es parcial: los saltos se miran desde el tercero
        salto = part.diff().abs()
        info = res["regiones"][r]
        info["saltos_de_tipo_sobre_15pp"] = [
            [int(y), t, round(float(salto.loc[y, t]), 1)]
            for y in anios[2:] for t in part.columns if salto.loc[y, t] > UMBRAL_PP]
        sec = x.groupby(x["sector"].astype(str))["fecha"].agg(["min", "max"])
        info["sectores"] = {k: [str(a.date()), str(b.date())] for k, a, b in sec.itertuples()}
        k_est, pts, total = [], [], 0
        for s, (_lab, _base, _cont, sub) in sel[r].items():
            if s not in cats[r] or sub.empty:
                continue
            est = I.tipos_estables(I.por_tipo(sub))
            k_est.append(len(est))
            w = sub[sub["fecha"] >= ini52]
            if w.empty:
                continue
            c = (w.assign(_t=I.tipo_punto(w)).groupby(["fecha", "_t"])["Punto"].nunique()
                 .unstack().reindex(columns=est))
            v = c.to_numpy().ravel()
            total += len(v)
            pts.append(v[~np.isnan(v)])
        pts = np.concatenate(pts) if pts else np.array([])
        info["metodo_por_tipo"] = {
            "productos_con_1_tipo_estable": int(sum(1 for k in k_est if k == 1)),
            "productos_con_2_o_mas": int(sum(1 for k in k_est if k >= 2)),
            "puntos_por_tipo_y_semana_mediana": float(np.median(pts)) if len(pts) else None,
            "pct_tipo_semana_con_1_punto": round(100 * float((pts == 1).mean()), 1) if len(pts) else None,
            "pct_tipo_semana_sin_filas": round(100 * (total - len(pts)) / total, 1) if total else None}
        print(f"{REGIONES[r]}: saltos {info['saltos_de_tipo_sobre_15pp']}, {info['metodo_por_tipo']}",
              flush=True)
    pd.DataFrame(comp).to_csv(f"{RESULTADOS}/composicion_tipo_region_anio.csv", index=False)
    with open(f"{RESULTADOS}/resumen_regiones.json", "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
