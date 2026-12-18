"""Diferencia de nivel entre cada región y la RM (punto 3 del diagnóstico).
Solo descripción. Corre después de regiones.py.

  python analisis/regiones/brecha.py

Compara cada producto con los tipos de punto que son estables en la región y
también en la RM (la regla de indices.py), porque con los tipos estables de
cada una por separado se compara, por ejemplo, la feria de una región con el
supermercado de Santiago. Las dos series van en pesos del último IPC del
sitio y solo en las semanas en que el producto pasa la vara en las dos.

  brecha_pct                 promedio de la región sobre el de la RM, últimas
                             52 semanas del sitio
  brecha_metodo_actual_pct   lo mismo con las series que saldrían hoy de
                             series_productos, cada una con sus tipos estables
  brecha_2019 ... 2026       por año calendario (con 20 semanas o más)
  mismo_signo_2022_2026      el mismo signo en cada año de 2022 a 2026
  brecha_supermercado_pct, brecha_feria_pct, brecha_carniceria_pct
                             el mismo tipo de punto en la región y en la RM

Escribe resultados/brecha_region_rm.csv y brecha_top10.csv.
"""
import warnings

import pandas as pd

from comun import (I, ORDEN, REGIONES, RESULTADOS, a_pesos_de_hoy, ipc_del_sitio, ruta, serie,
                   sitio, ultima_semana)

MIN_SEMANAS = 26        # semanas comunes de las últimas 52 para comparar
MIN_ANIO = 20           # semanas comunes de un año calendario
TIPOS = (("Supermercado", "brecha_supermercado_pct"), ("Feria libre", "brecha_feria_pct"),
         ("Carnicería", "brecha_carniceria_pct"))


def main():
    warnings.simplefilter("ignore")
    d = sitio()
    ipc = ipc_del_sitio(d)
    ult = ultima_semana(d)
    ini52 = ult - pd.Timedelta(weeks=51)
    cats = pd.read_pickle(ruta("catalogos.pkl"))
    sel = pd.read_pickle(ruta("seleccion.pkl"))
    est = {r: {s: I.tipos_estables(I.por_tipo(v[3])) for s, v in sel[r].items()
               if s in cats[r] and not v[3].empty} for r in ORDEN}
    filas, conteo = [], []
    for r in ORDEN:
        if r == "13":
            continue
        c = {"region": REGIONES[r], "productos_en_las_dos": 0, "mismos_tipos_estables": 0,
             "algun_tipo_comun": 0, "sin_tipo_comun": 0, "otra_unidad": 0}
        conteo.append(c)
        for s, p in cats[r].items():
            if s not in cats["13"] or s not in est[r] or s not in est["13"]:
                continue
            q = cats["13"][s]
            c["productos_en_las_dos"] += 1
            if p["unidad"] != q["unidad"] or sel[r][s][2] != sel["13"][s][2]:
                c["otra_unidad"] += 1
                continue
            er, em = est[r][s], est["13"][s]
            comunes = sorted(set(er) & set(em))
            c["mismos_tipos_estables"] += set(er) == set(em)
            if not comunes:
                c["sin_tipo_comun"] += 1
                continue
            c["algun_tipo_comun"] += 1
            ofi = pd.concat([serie(p), serie(q)], axis=1, keys=["reg", "rm"], sort=True).dropna()
            a = I.precio_oficial(sel[r][s][3], estables=comunes) / sel[r][s][2]
            b = I.precio_oficial(sel["13"][s][3], estables=comunes) / sel["13"][s][2]
            j = pd.concat([a_pesos_de_hoy(a, ipc), a_pesos_de_hoy(b, ipc)], axis=1,
                          keys=["reg", "rm"], sort=True).dropna()
            j = j[j.index.isin(ofi.index)]
            w = j[j.index >= ini52]
            if len(w) < MIN_SEMANAS:
                continue
            dif = w["reg"] / w["rm"] - 1
            wo = ofi[ofi.index >= ini52]
            fila = {"id_region": r, "region": REGIONES[r], "slug": s, "label": q["label"],
                    "grupo": q["grupo"], "unidad": q["unidad"],
                    "tipos_region": " + ".join(er), "tipos_rm": " + ".join(em),
                    "tipos_comparados": " + ".join(comunes), "semanas_52": len(w),
                    "precio_region": round(w["reg"].mean()), "precio_rm": round(w["rm"].mean()),
                    "brecha_pct": round((w["reg"].mean() / w["rm"].mean() - 1) * 100, 1),
                    "brecha_pesos": round(w["reg"].mean() - w["rm"].mean()),
                    "pct_semanas_region_mas_cara": round(100 * (dif > 0).mean()),
                    "brecha_metodo_actual_pct": round((wo["reg"].mean() / wo["rm"].mean() - 1) * 100, 1)
                    if len(wo) >= MIN_SEMANAS else None}
            # el mismo tipo de punto en la región y en la RM (nominal sobre
            # nominal: la razón no cambia con el IPC)
            tr, tm = I.por_tipo(sel[r][s][3]), I.por_tipo(sel["13"][s][3])
            for tipo, col in TIPOS:
                if tipo in tr.columns and tipo in tm.columns:
                    jt = pd.concat([tr[tipo], tm[tipo]], axis=1, keys=["reg", "rm"], sort=True).dropna()
                    jt = jt[jt.index >= ini52]
                    if len(jt) >= MIN_SEMANAS:
                        fila[col] = round((jt["reg"].mean() / jt["rm"].mean() - 1) * 100, 1)
            ult5 = []
            for y in range(2019, 2027):
                jy = j[j.index.year == y]
                if len(jy) >= MIN_ANIO:
                    fila[f"brecha_{y}"] = round((jy["reg"].mean() / jy["rm"].mean() - 1) * 100, 1)
                    if y >= 2022:
                        ult5.append(fila[f"brecha_{y}"])
            fila["anios_2022_2026"] = len(ult5)
            fila["mismo_signo_2022_2026"] = bool(len(ult5) >= 4 and (all(x > 0 for x in ult5)
                                                                     or all(x < 0 for x in ult5)))
            fila["cambia_de_signo_2022_2026"] = bool(len(ult5) >= 2 and min(ult5) < 0 < max(ult5))
            filas.append(fila)
    t = pd.DataFrame(filas)
    anuales = [f"brecha_{y}" for y in range(2019, 2027)]
    por_tipo = [c for _t, c in TIPOS]
    t = t[[c for c in t.columns if c not in anuales + por_tipo] + por_tipo + anuales]
    t.to_csv(f"{RESULTADOS}/brecha_region_rm.csv", index=False)
    pd.DataFrame(conteo).to_csv(f"{RESULTADOS}/brecha_tipos_comunes.csv", index=False)
    pd.set_option("display.width", 250)
    print(pd.DataFrame(conteo).to_string(index=False))
    g = t.groupby("region").agg(
        productos=("slug", "size"), mediana=("brecha_pct", "median"),
        p25=("brecha_pct", lambda x: x.quantile(.25)), p75=("brecha_pct", lambda x: x.quantile(.75)),
        mas_caros=("brecha_pct", lambda x: int((x > 0).sum())),
        mas_baratos=("brecha_pct", lambda x: int((x < 0).sum())),
        dentro_de_5=("brecha_pct", lambda x: int((x.abs() <= 5).sum())),
        sobre_10=("brecha_pct", lambda x: int((x.abs() > 10).sum())),
        mismo_signo=("mismo_signo_2022_2026", "sum"),
        cambia_de_signo=("cambia_de_signo_2022_2026", "sum"))
    g.round(1).to_csv(f"{RESULTADOS}/brecha_resumen_region.csv")
    print(g.round(1).to_string())
    print(t.groupby("region")[por_tipo].median().round(1).to_string())
    fh = t[t["grupo"].isin(["Frutas", "Hortalizas"])]
    print("frutas y hortalizas, mediana por tipo:")
    print(fh.groupby("region")[por_tipo[:2]].agg(["median", "count"]).round(1).to_string())
    print(t.groupby(["region", "grupo"])["brecha_pct"].median().unstack().round(1).to_string())
    dm = (t["brecha_pct"] - t["brecha_metodo_actual_pct"]).abs()
    print(f"pares: {len(t)}; el método actual se aleja más de 5 puntos en {int((dm > 5).sum())} "
          f"y más de 10 en {int((dm > 10).sum())}")
    # persistente: mismo signo en 90% de las semanas del último año y en cada año desde 2022
    pers = t[t["mismo_signo_2022_2026"] & (t["semanas_52"] >= 40)
             & ((t["pct_semanas_region_mas_cara"] >= 90) | (t["pct_semanas_region_mas_cara"] <= 10))]
    pers = pers.assign(abs=pers["brecha_pct"].abs()).sort_values("abs", ascending=False)
    top = pers.drop_duplicates("slug").head(10).drop(columns="abs")
    top.to_csv(f"{RESULTADOS}/brecha_top10.csv", index=False)
    cols = ["region", "label", "unidad", "tipos_comparados", "precio_region", "precio_rm",
            "brecha_pct", "brecha_2022", "brecha_2023", "brecha_2024", "brecha_2025", "brecha_2026",
            "brecha_metodo_actual_pct"]
    print(f"persistentes: {len(pers)}")
    print(top[cols].to_string(index=False))


if __name__ == "__main__":
    main()
