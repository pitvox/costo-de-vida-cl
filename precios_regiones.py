"""
precios_regiones.py: precios al consumidor por región y por tipo de punto de
venta, y precios mayoristas por mercado. Material para empresas.

Corre aparte del sitio: no toca indices.py, build_site.py ni el workflow que
publica, y nada de lo que escribe llega a carestia.cl. La salida va a
empresas/, que está en .gitignore y que el deploy no copia. En el sitio
público solo se muestra la Región Metropolitana; mostrar otras regiones ahí es
una decisión del dueño que este módulo no toma.

Fuente: ODEPA (Oficina de Estudios y Políticas Agrarias), "Precios al
consumidor" y "Precios mayoristas de frutas y hortalizas", en el portal de
datos abiertos datos.odepa.gob.cl, licencia CC BY 4.0. Elaboración propia.

La vara es la del catálogo de la Región Metropolitana, sin copiarla:

  1. El total de cada producto en cada región sale de
     indices.series_productos sobre las filas de esa región. Es la misma
     función que arma el catálogo del sitio, con sus mismas compuertas: la
     unidad que se lee con certeza, los tipos de punto estables (80% de las
     semanas), la banda de limpieza y el mínimo de 3 puntos de venta por
     semana. Un producto que en una región tiene dos puntos de venta no pasa,
     igual que no pasaría en la RM. Se llama dos veces: con el IPC, para los
     pesos de hoy, y con un IPC plano, para los pesos de cada fecha.
  2. El desglose por tipo de punto (supermercado, feria libre, carnicería y
     los demás) usa las mismas piezas: indices.por_tipo para el precio semanal
     del tipo, indices.limpiar_semanal para la banda e indices.pocos_puntos
     con los puntos de ese tipo. Un tipo muestra una semana solo si ese tipo
     tuvo al menos 3 puntos de venta en la región esa semana y si el total
     del producto se publica esa semana. No se rellena: una semana sin dato
     del tipo queda vacía.
  3. Antes de escribir, el total se vuelve a calcular con las filas que
     alimentan el desglose y tiene que dar, peso por peso, lo mismo que
     series_productos. Si no cuadra, el módulo se detiene: es la alarma de
     que indices.py cambió su forma de elegir las filas.
  4. Los mayoristas salen de mayoristas.armar, mercado por mercado, con su
     mismo mínimo de 52 semanas con precio.

Escribe empresas/region_<id>.json, uno por región:

  {"region": {"id": "8", "nombre": "Región del Biobío"},
   "generado": "2026-12-18", "semana": "2026-12-07", "ipc": {...},
   "fuente": ..., "licencia": "CC BY 4.0", "notas": {...},
   "productos": {"palta": {
       "label": "Palta", "unidad": "kg", "grupo": "Frutas", "t0": "2013-07-01",
       "v": [...], "min": [...], "max": [...],        pesos de hoy
       "n": [...], "n_min": [...], "n_max": [...],    pesos de cada fecha
       "puntos": [...],        puntos de venta de la semana (null: sin filas)
       "arrastre": [...],      1 si la semana repite el último precio (hasta 4)
       "tipos_en_total": ["Feria libre", "Supermercado"],
       "tipos": {"Supermercado": {"v": [...], "n": [...], "puntos": [...]}}}},
   "mayoristas": {"mercados": [...], "productos": {"palta": {
       "Vega Monumental Concepción": {"producto_odepa": "Palta",
           "kg": {"t0": ..., "n": [...], "v": [...], "ponderado": [...],
                  "obs": [...]}}}}}}

Todas las listas de un producto parten en su t0 y traen una semana por
posición (lunes a lunes); las de mayoristas parten en el t0 de su serie.

Correr:
  pip install pandas numpy requests
  python precios_regiones.py                      # todas las regiones
  python precios_regiones.py --regiones 8,9       # solo Biobío y La Araucanía
  python precios_regiones.py --mayoristas         # suma los mercados mayoristas
  python precios_regiones.py --sitio indices.json # sin credenciales del Banco
        Central: saca el IPC del indices.json publicado y revisa que la RM
        cuadre con él
"""
import argparse
import contextlib
import datetime
import io
import json
import os
import re

import numpy as np
import pandas as pd

import indices as I
import mayoristas as M

REGION_RM = "13"
SALIDA = "empresas"
CACHE = os.path.join(".cache", "consumidor")     # los CSV anuales; fuera del repo
API = "https://datos.odepa.gob.cl/api/3/action/package_show"
FUENTE = ("ODEPA (Oficina de Estudios y Políticas Agrarias), Precios al consumidor y "
          "Precios mayoristas de frutas y hortalizas, datos.odepa.gob.cl")
LICENCIA = "CC BY 4.0"
# con un IPC que no cambia, series_productos devuelve los pesos de cada fecha
IPC_PLANO = pd.Series(1.0, index=pd.DatetimeIndex(["1990-01-01"]))
CATEGORICAS = ("idr", "region", "Unidad", "Grupo", "Punto")
NOTAS = {
    "v": "pesos de hoy (deflactado con el IPC), por kilo, litro o unidad",
    "n": "pesos de cada fecha (nominal), por kilo, litro o unidad",
    "total": ("el de indices.series_productos sobre las filas de la región: promedio simple "
              "entre los tipos de punto estables, con al menos 3 puntos de venta en la semana"),
    "tipos": ("precio de cada tipo de punto en las semanas en que ese tipo tuvo al menos 3 "
              "puntos de venta en la región y el total se publica; sin relleno"),
    "arrastre": "1 si la semana no tuvo dato propio y repite el último precio (hasta 4 semanas)",
    "mayoristas": ("por kilo o por unidad: n y v son el promedio simple de las filas de la "
                   "semana, en pesos de cada fecha y en pesos de hoy; ponderado, el promedio "
                   "por volumen transado, en pesos de cada fecha; obs, las filas de la semana. "
                   "Mezcla variedades, calidades y orígenes"),
}


# ---------------- Lectura ----------------
def leer(contenido: bytes, anio: int, regiones=None) -> pd.DataFrame:
    """Las filas de un CSV anual de precios al consumidor, leídas como en el
    sitio (indices._leer_csv e indices._norm), con el ID region (idr) y el
    nombre de la región de cada fila, que indices.py no guarda porque se
    queda con la RM. Un CSV sin columna de región es de cuando ODEPA solo
    medía la RM. Con 'regiones', solo esas."""
    crudo = I._leer_csv(contenido)
    n = I._norm(crudo, anio)
    cols = {c.lower().strip(): c for c in crudo.columns}
    c_idr = next((cols[k] for k in ("id region", "id_region", "idregion") if k in cols), None)
    c_reg = next((cols[k] for k in ("region", "región") if k in cols), None)
    if c_idr is not None:
        n["idr"] = crudo.loc[n.index, c_idr].astype(str).str.strip()
    else:
        n["idr"] = np.where(n["region_rm"], REGION_RM, "")
    n["region"] = crudo.loc[n.index, c_reg].astype(str).str.strip() if c_reg is not None else ""
    if regiones is not None:
        n = n[n["idr"].isin(set(regiones))]
    return _categorias(n)


def _categorias(df: pd.DataFrame) -> pd.DataFrame:
    """Las columnas de texto repetido como categorías (son millones de
    filas). La categoría vacía va siempre: indices.py hace fillna("")."""
    df = df.copy()
    for c in CATEGORICAS:
        col = df[c].astype("category")
        if "" not in col.cat.categories:
            col = col.cat.add_categories("")
        df[c] = col
    return df


def _vigencia() -> dict:
    """{id del recurso: (tamaño, md5)} según el portal, para saber si un CSV
    guardado sigue siendo el que ODEPA publica. Vacío si el portal no contesta."""
    try:
        r = json.loads(M._bajar(API, {"id": I.DATASET}))
        out = {}
        for x in r["result"]["resources"]:
            md5 = str(x.get("hash") or "").lower().removeprefix("md5:")
            out[x["id"]] = (x.get("size"), md5 if re.fullmatch(r"[0-9a-f]{32}", md5) else None)
        return out
    except Exception as e:  # noqa
        print(f"  [sin la lista del portal ({type(e).__name__}): se baja todo de nuevo]")
        return {}


def cargar(cache: str = CACHE, completo: bool = False, regiones=None) -> pd.DataFrame:
    """Las filas de precios al consumidor de todos los años y de todas las
    regiones (o de las pedidas), de los mismos recursos que lee indices.py.
    El año en curso se baja siempre; los anteriores salen de la caché si el
    archivo guardado es el que publica el portal (mayoristas.vigente). A
    diferencia de indices.cargar_odepa, un año que no se puede bajar detiene
    todo: aquí un hueco no puede pasar callado."""
    anios = sorted(I.RESOURCES)
    vig = {} if completo else _vigencia()
    print(f"ODEPA, precios al consumidor: {len(anios)} CSV, de {anios[0]} a {anios[-1]}")
    frames = []
    for y in anios:
        ruta = os.path.join(cache, f"precio_consumidor_{y}.csv")
        contenido = None
        if not completo and y < anios[-1] and os.path.exists(ruta):
            with open(ruta, "rb") as fh:
                guardado = fh.read()
            if M.vigente(guardado, *vig.get(I.RESOURCES[y], (None, None))):
                contenido, origen = guardado, "caché"
        if contenido is None:
            contenido = M._bajar(I.URL.format(ds=I.DATASET, rid=I.RESOURCES[y], y=y))
            origen = f"{len(contenido) / 1e6:.0f} MB"
            M._guardar(ruta, contenido)
        df = leer(contenido, y, regiones)
        print(f"  {y}: {len(df)} filas ({origen})")
        frames.append(df)
    return _categorias(pd.concat(frames, ignore_index=True))


# ---------------- IPC ----------------
def ipc_de_indices(d: dict) -> pd.Series:
    """Niveles mensuales del IPC (en escala arbitraria) sacados de un
    indices.json publicado: en cada semana, el valor real de un índice sobre
    su valor nominal es el IPC de hoy sobre el del mes. Se suman los 4
    índices del mes para bajar el error de redondeo a pesos enteros. Sirve
    donde no están las credenciales del Banco Central; parte en el primer
    mes con algún índice."""
    real, nom = {}, {}
    for ind in d["indices"].values():
        for p in ind["real"]:
            real[p["time"]] = real.get(p["time"], 0) + p["value"]
        for p in ind["nominal"]:
            nom[p["time"]] = nom.get(p["time"], 0) + p["value"]
    t = pd.DataFrame({"real": pd.Series(real), "nom": pd.Series(nom)}).dropna()
    t.index = pd.to_datetime(t.index)
    f = t.groupby(t.index.to_period("M")).sum()
    ipc = 100.0 * f["nom"] / f["real"]
    ipc.index = ipc.index.to_timestamp()
    if d.get("ipc_mes"):      # las semanas de un mes sin IPC todavía usan el anterior
        ipc = ipc[ipc.index <= pd.Timestamp(d["ipc_mes"] + "-01")]
    return ipc.rename("ipc")


def _factor(idx: pd.DatetimeIndex, ipc: pd.Series) -> np.ndarray:
    """Por semana, IPC de hoy sobre el IPC del mes: lo mismo que hace
    indices.series_productos (merge_asof hacia atrás sobre el lunes)."""
    izq = pd.DataFrame({"fecha": idx})
    der = ipc.rename("ipc").rename_axis("fecha").reset_index().sort_values("fecha")
    m = pd.merge_asof(izq, der, on="fecha", direction="backward")
    return (float(ipc.iloc[-1]) / m["ipc"]).to_numpy()


# ---------------- Productos de una región ----------------
def seleccion(df: pd.DataFrame):
    """Las filas de cada producto como las elige indices.series_productos
    (dos pasadas: los de las canastas por texto, el resto por nombre sin
    espacios ni mayúsculas), ya en su unidad (indices.de_su_unidad). Rinde
    (slug, contenido del envase, filas). Solo alimenta el desglose por tipo
    de punto; el total sale siempre de series_productos, y armar() revisa que
    los dos cuadren."""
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
        yield I._slug(lab), p[1], I.de_su_unidad(df[mask])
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
        yield slug, p[1], I.de_su_unidad(sub)


def _enteros(xs) -> list:
    return [int(round(x)) if pd.notna(x) and np.isfinite(x) else None for x in xs]


def _total(sub: pd.DataFrame, contenido: float) -> pd.Series:
    """El total semanal del producto antes del arrastre, con los pasos de
    series_productos: precio oficial, banda de limpieza y mínimo de puntos."""
    crudo = (I.precio_oficial(sub) / contenido).resample("W-MON").mean()
    s, _, _ = I.limpiar_semanal(crudo)
    malo, _ = I.pocos_puntos(crudo, I._puntos(sub))
    return s.mask(malo)


def _tipos(sub: pd.DataFrame, contenido: float, idx: pd.DatetimeIndex,
           publicado: np.ndarray, factor: np.ndarray) -> dict:
    """{tipo de punto: {"v", "n", "puntos"}} de un producto, alineado con
    idx. Una semana del tipo entra con al menos indices.LIMPIEZA_MIN_PUNTOS
    puntos de ese tipo, dentro de la banda de limpieza, y solo si el total
    del producto se publica esa semana. Las filas sin tipo de punto no arman
    un tipo."""
    base = I.por_tipo(sub) / contenido
    tp = I.tipo_punto(sub)
    out = {}
    for tipo in base.columns:
        if tipo == I.SIN_TIPO:
            continue
        puntos = I._puntos(sub[tp == tipo])
        if puntos is None:
            continue
        s, _, _ = I.limpiar_semanal(base[tipo])
        malo, _ = I.pocos_puntos(base[tipo], puntos)
        s = s.mask(malo).reindex(idx).where(publicado)
        if not s.notna().any():
            continue
        out[str(tipo)] = {"v": _enteros(s.to_numpy() * factor), "n": _enteros(s),
                          "puntos": _enteros(puntos.reindex(idx).where(s.notna()))}
    return out


def armar(filas: pd.DataFrame, ipc: pd.Series) -> tuple:
    """(productos, log) de una región: {slug: producto} con el formato del
    encabezado, y el texto que imprime series_productos (excluidos, otra
    unidad, respaldo). El total es el de indices.series_productos; lo demás
    se le alinea."""
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        real = I.series_productos(filas, ipc)
        nominal = I.series_productos(filas, IPC_PLANO)
    if list(real) != list(nominal):
        raise RuntimeError("series_productos no dio los mismos productos en pesos de hoy "
                           "y en pesos de cada fecha")
    propias = {slug: (cont, sub) for slug, cont, sub in seleccion(filas)}
    out = {}
    for slug, r in real.items():
        n = nominal[slug]
        if slug not in propias:
            raise RuntimeError(f"{slug}: series_productos lo publica y la selección de "
                               "filas del desglose no lo encuentra")
        cont, sub = propias[slug]
        idx = pd.date_range(r["t0"], periods=len(r["v"]), freq="7D")
        propio = _total(sub, cont)
        if n["t0"] != r["t0"] or _enteros(propio.ffill(limit=4).reindex(idx)) != n["v"]:
            raise RuntimeError(f"{slug}: el total recalculado con las filas del desglose "
                               "no cuadra con el de series_productos")
        con_dato = propio.reindex(idx).notna().to_numpy()
        publicado = np.array([x is not None for x in n["v"]])
        pts = I._puntos(sub)
        out[slug] = {
            "label": r["label"], "unidad": r["unidad"], "grupo": r["grupo"], "t0": r["t0"],
            "v": r["v"], "min": r["min"], "max": r["max"],
            "n": n["v"], "n_min": n["min"], "n_max": n["max"],
            "puntos": (_enteros(pts.reindex(idx).where(con_dato)) if pts is not None
                       else [None] * len(idx)),
            "arrastre": [int(p and not c) for p, c in zip(publicado, con_dato)],
            "tipos_en_total": [str(t) for t in I.tipos_estables(I.por_tipo(sub))],
            "tipos": _tipos(sub, cont, idx, publicado, _factor(idx, ipc)),
        }
    return out, log.getvalue()


# ---------------- Mayoristas por mercado ----------------
def _serie_mayorista(semanas: list, ipc: pd.Series) -> dict:
    """Las semanas de mayoristas.armar como listas alineadas desde t0, con
    null en las semanas sin filas: n y v son el promedio simple en pesos de
    cada fecha y en pesos de hoy (null antes del primer mes del IPC)."""
    s = pd.DataFrame(semanas).set_index("semana")
    s.index = pd.to_datetime(s.index)
    idx = pd.date_range(s.index[0], s.index[-1], freq="7D")
    s = s.reindex(idx)
    simple = s["precio_simple"].astype(float)
    return {"t0": idx[0].strftime("%Y-%m-%d"), "n": _enteros(simple),
            "v": _enteros(simple.to_numpy() * _factor(idx, ipc)),
            "ponderado": _enteros(s["precio"]), "obs": _enteros(s["obs"])}


def mayoristas_region(df: pd.DataFrame, ipc: pd.Series) -> dict:
    """{"mercados": [...], "productos": {slug del sitio: {mercado: {...}}}} de
    las filas mayoristas de una región (mayoristas.cargar con region=None,
    filtradas por idr). Cada mercado se arma por separado con
    mayoristas.armar y su mínimo de semanas; entran solo los productos con
    equivalente en el catálogo al consumidor (mayoristas.EQUIVALENCIAS)."""
    productos = {}
    for mercado, sub in df.groupby("mercado", observed=True, sort=True):
        armado = M.armar(sub, M.MIN_SEMANAS)["productos"]
        for slug, x in armado.items():
            if not x["en_indices"]:
                continue
            series = {b: _serie_mayorista(x[b]["semanas"], ipc)
                      for b in ("kg", "un") if b in x}
            productos.setdefault(slug, {})[str(mercado)] = {
                "producto_odepa": x["producto_odepa"], **series}
    return {"mercados": M.mercados(df), "productos": productos}


# ---------------- Salida ----------------
def generar(filas: pd.DataFrame, ipc: pd.Series, origen_ipc: str,
            mayoristas: pd.DataFrame = None, hoy: datetime.date = None) -> tuple:
    """(datos, log) de una región desde sus filas al consumidor y, si se
    entregan, sus filas mayoristas."""
    if filas.empty:
        raise ValueError("la región no tiene filas")
    productos, log = armar(filas, ipc)
    idr = str(filas["idr"].iloc[0])
    datos = {
        "region": {"id": idr, "nombre": I._modal(filas["region"].astype(str)) or idr},
        "generado": (hoy or datetime.date.today()).isoformat(),
        "semana": pd.Timestamp(filas["fecha"].max()).strftime("%Y-%m-%d"),
        "ipc": {"origen": origen_ipc, "mes": ipc.index[-1].strftime("%Y-%m")},
        "fuente": FUENTE, "licencia": LICENCIA,
        "modificaciones": ("Elaboración propia sobre los datos de ODEPA: precio por kilo, "
                           "litro o unidad, promedio semanal por región y por tipo de punto "
                           "de venta, sin las semanas con error de captura o con menos de 3 "
                           "puntos de venta."),
        "notas": NOTAS,
        "productos": productos,
    }
    if mayoristas is not None and not mayoristas.empty:
        datos["mayoristas"] = mayoristas_region(mayoristas, ipc)
    return datos, log


def comparar_con_sitio(productos_rm: dict, sitio: dict, tolerancia: float = 0.011,
                       desde: pd.Timestamp = None) -> list:
    """Avisos de lo que no cuadra entre los productos de la RM armados aquí y
    los del indices.json publicado: productos que sobran o faltan, y series
    que en alguna semana en común difieren en más que la tolerancia (y en
    más de 1 peso) o que no cubren las mismas semanas. Se mira hasta la
    última semana del sitio (ODEPA puede haber publicado otra después) y,
    con 'desde', a partir de ahí (el IPC sacado del sitio parte más tarde
    que los precios)."""
    avisos = []
    pub = sitio.get("productos", {})
    for slug in sorted(set(pub) - set(productos_rm)):
        avisos.append(f"{slug}: está en el sitio y no aquí")
    for slug in sorted(set(productos_rm) - set(pub)):
        avisos.append(f"{slug}: está aquí y no en el sitio")

    def serie(p):
        return pd.Series(p["v"], dtype=float,
                         index=pd.date_range(p["t0"], periods=len(p["v"]), freq="7D")).dropna()
    hasta = max(serie(p).index[-1] for p in pub.values()) if pub else None
    for slug in sorted(set(pub) & set(productos_rm)):
        a, b = serie(productos_rm[slug])[:hasta], serie(pub[slug])
        if desde is not None:
            a, b = a[desde:], b[desde:]
        comun = a.index.intersection(b.index)
        if len(comun) != len(a) or len(comun) != len(b):
            avisos.append(f"{slug}: {len(a)} semanas aquí y {len(b)} en el sitio "
                          f"({len(comun)} en común)")
        if len(comun):
            d = (a[comun] - b[comun]).abs()
            malo = (d > 1) & (d / b[comun] > tolerancia)
            if malo.any():
                avisos.append(f"{slug}: {int(malo.sum())} semanas con más de "
                              f"{tolerancia:.1%} de diferencia (la mayor, ${d.max():.0f})")
    return avisos


def escribir(datos: dict, carpeta: str = SALIDA) -> str:
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, f"region_{int(datos['region']['id']):02d}.json")
    with open(ruta, "w", encoding="utf-8") as fh:
        json.dump(datos, fh, ensure_ascii=False, separators=(",", ":"))
    return ruta


def main(argv: list = None) -> int:
    p = argparse.ArgumentParser(description="Precios por región y tipo de punto a empresas/")
    p.add_argument("--regiones", default="",
                   help="ID region de ODEPA separados por coma (por omisión, todas)")
    p.add_argument("--cache", default=CACHE, help=f"carpeta de los CSV (por omisión {CACHE})")
    p.add_argument("--completo", action="store_true", help="baja de nuevo todos los años")
    p.add_argument("--salida", default=SALIDA, help=f"carpeta de salida (por omisión {SALIDA})")
    p.add_argument("--mayoristas", action="store_true",
                   help="suma los mercados mayoristas de cada región")
    p.add_argument("--cache-mayoristas", default=M.CACHE,
                   help=f"carpeta de los CSV mayoristas (por omisión {M.CACHE})")
    p.add_argument("--sitio", default="",
                   help="un indices.json publicado: da el IPC si no hay credenciales del "
                        "Banco Central y sirve para revisar que la RM cuadre con el sitio")
    args = p.parse_args(argv)
    if os.path.normpath(args.salida).split(os.sep)[0] == "datos":
        p.error("la salida no puede ir a datos/: el deploy copia esa carpeta entera")

    sitio = None
    if args.sitio:
        with open(args.sitio, encoding="utf-8") as fh:
            sitio = json.load(fh)
    if sitio is not None and not (I.BCCH_USER and I.BCCH_PASS):
        ipc, origen = ipc_de_indices(sitio), "derivado del indices.json publicado en carestia.cl"
    else:
        ipc, origen = I.cargar_ipc(), "Banco Central de Chile, como en indices.py"
    print(f"IPC: {origen}, hasta {ipc.index[-1]:%Y-%m}")

    pedidas = [x.strip() for x in args.regiones.split(",") if x.strip()] or None
    df = cargar(args.cache, args.completo, pedidas)
    may = M.cargar(args.cache_mayoristas, args.completo, region=None) if args.mayoristas else None
    regiones = sorted(set(df["idr"].astype(str)) - {""}, key=int)
    for falta in sorted(set(pedidas or []) - set(regiones)):
        print(f"AVISO región {falta}: sin filas en ODEPA")
    for idr in regiones:
        datos, _log = generar(df[df["idr"] == idr], ipc, origen,
                              None if may is None else may[may["idr"] == idr])
        ruta = escribir(datos, args.salida)
        prods = datos["productos"]
        con_tipos = sum(1 for x in prods.values() if x["tipos"])
        linea = (f"{ruta}: {datos['region']['nombre']}, {len(prods)} productos "
                 f"({con_tipos} con desglose por tipo de punto), semana {datos['semana']}")
        if "mayoristas" in datos:
            linea += (f", {len(datos['mayoristas']['mercados'])} mercados mayoristas y "
                      f"{len(datos['mayoristas']['productos'])} productos con precio mayorista")
        print(linea)
        if idr == REGION_RM and sitio is not None:
            avisos = comparar_con_sitio(prods, sitio, desde=ipc.index[0] + pd.Timedelta(days=6))
            print(f"  RM contra el sitio publicado: "
                  f"{'cuadra' if not avisos else str(len(avisos)) + ' avisos'}")
            for a in avisos:
                print(f"  AVISO {a}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
