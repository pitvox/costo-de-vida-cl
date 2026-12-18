"""Precios por región y tipo de punto (precios_regiones.py), sin red.

Es material para empresas: lo que arma no se publica en el sitio. La vara de
una serie regional es la de la RM porque el total sale de
indices.series_productos sobre las filas de la región; estos tests cuidan
eso, el desglose por tipo de punto (mínimo de 3 puntos por tipo), el aviso
cuando el total recalculado no cuadra y que nada de esto llegue al deploy."""
import glob
import json
import os
import sys

import pandas as pd
import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
import indices as I  # noqa: E402
import mayoristas as M  # noqa: E402
import precios_regiones as R  # noqa: E402

CABECERA = ["Anio", "Mes", "Semana", "Fecha inicio", "Fecha termino", "ID region", "Region",
            "Sector", "Tipo de punto monitoreo", "Grupo", "Producto", "Unidad",
            "Precio minimo", "Precio maximo", "Precio promedio"]
BIOBIO, RM = ("8", "Región del Biobío"), ("13", "Región Metropolitana de Santiago")
SEMANAS = pd.date_range("2024-01-01", periods=60, freq="7D")       # lunes
SIN_FILAS = SEMANAS[30]          # el tomate del Biobío no tiene filas esa semana
FERIA_CORTA = SEMANAS[40]        # y esa semana su feria tiene solo 2 puntos
# IPC: 100 hasta junio de 2024 y 110 desde julio (el de hoy)
IPC = pd.Series([100.0, 110.0], index=pd.to_datetime(["2023-12-01", "2024-07-01"]))


def _fila(fecha, region, sector, tipo, producto, precio, unidad="$/kilo"):
    idr, nombre = region
    p = f"{precio:.6f}".replace(".", ",")
    return [str(fecha.year), str(fecha.month), "1", fecha.strftime("%Y-%m-%d"),
            (fecha + pd.Timedelta(days=4)).strftime("%Y-%m-%d"), idr, nombre, sector, tipo,
            "Prueba", producto, unidad, str(int(precio * 0.9)), str(int(precio * 1.1)), p]


def _csv(filas) -> bytes:
    lineas = [",".join(f'"{c}"' for c in CABECERA)]
    lineas += [",".join(f'"{c}"' for c in f) for f in filas]
    return ("\ufeff" + "\n".join(lineas) + "\n").encode("utf-8")


def _muestra() -> bytes:
    """Biobío: la palta con 3 supermercados (5.000) y 2 ferias (4.000); la
    pera con 2 supermercados y nada más; el tomate con 3 supermercados
    (2.000) y 3 ferias (1.000), una semana sin filas y otra con 2 ferias.
    RM: la palta con 3 supermercados (6.000)."""
    fs = []
    for f in SEMANAS:
        for s in ("Concepción", "Talcahuano", "Coronel"):
            fs.append(_fila(f, BIOBIO, s, "Supermercado", "Palta", 5000))
            fs.append(_fila(f, RM, s, "Supermercado", "Palta", 6000))
        for s in ("Concepción", "Talcahuano"):
            fs.append(_fila(f, BIOBIO, s, "Feria libre", "Palta", 4000))
            fs.append(_fila(f, BIOBIO, s, "Supermercado", "Pera", 1500))
        if f == SIN_FILAS:
            continue
        for s in ("Concepción", "Talcahuano", "Coronel"):
            fs.append(_fila(f, BIOBIO, s, "Supermercado", "Tomate", 2000))
            if not (f == FERIA_CORTA and s == "Coronel"):
                fs.append(_fila(f, BIOBIO, s, "Feria libre", "Tomate", 1000))
    return _csv(fs)


@pytest.fixture(scope="module")
def filas():
    return R.leer(_muestra(), 2024)


@pytest.fixture(scope="module")
def biobio(filas):
    return R.armar(filas[filas["idr"] == "8"], IPC)[0]


# ---------- lectura ----------
def test_leer_guarda_la_region(filas):
    assert set(filas["idr"].astype(str)) == {"8", "13"}
    assert set(filas["region"].astype(str)) == {BIOBIO[1], RM[1]}
    assert list(filas["region_rm"].unique()) in ([False, True], [True, False])
    solo = R.leer(_muestra(), 2024, ["8"])
    assert set(solo["idr"].astype(str)) == {"8"}


def test_leer_lee_lo_mismo_que_el_sitio(filas):
    """Las columnas de indices._norm quedan intactas: las de la RM son las
    filas que usa el sitio."""
    sitio = I._norm(I._leer_csv(_muestra()), 2024)
    aqui = filas.loc[sitio.index, list(sitio.columns)]
    for c in sitio.columns:
        assert list(aqui[c].astype(sitio[c].dtype)) == list(sitio[c]), c


def test_un_csv_sin_region_es_de_la_rm():
    crudo = _muestra().decode("utf-8-sig").replace('"ID region","Region",', "")
    lineas = crudo.splitlines()
    sin = [lineas[0]] + [",".join(x.split(",")[:5] + x.split(",")[7:]) for x in lineas[1:]]
    df = R.leer(("\n".join(sin) + "\n").encode("utf-8"), 2010)
    assert set(df["idr"].astype(str)) == {"13"} and df["region_rm"].all()


# ---------- la vara de la RM ----------
def test_dos_puntos_de_venta_no_se_muestra(biobio):
    """La pera tiene 2 puntos de venta en la región: no pasa la vara de 3,
    como no pasaría en la RM."""
    assert "pera" not in biobio
    assert {"palta", "tomate"} <= set(biobio)


def test_el_total_es_el_de_series_productos(filas):
    """En cada región, pesos de hoy y de cada fecha son los de
    indices.series_productos sobre sus filas."""
    for idr in ("8", "13"):
        sub = filas[filas["idr"] == idr]
        aqui = R.armar(sub, IPC)[0]
        real = I.series_productos(sub, IPC)
        nominal = I.series_productos(sub, R.IPC_PLANO)
        assert list(aqui) == list(real)
        for slug, p in aqui.items():
            assert (p["t0"], p["v"], p["min"], p["max"]) == (
                real[slug]["t0"], real[slug]["v"], real[slug]["min"], real[slug]["max"])
            assert (p["n"], p["n_min"], p["n_max"]) == (
                nominal[slug]["v"], nominal[slug]["min"], nominal[slug]["max"])


def test_la_rm_no_cambia_con_las_otras_regiones(filas):
    """La RM armada aquí es la del sitio: lo mismo que series_productos da
    con las filas que cargar_odepa deja (region_rm)."""
    aqui = R.armar(filas[filas["idr"] == "13"], IPC)[0]
    sitio = I.series_productos(filas[filas["region_rm"]], IPC)
    assert {s: p["v"] for s, p in aqui.items()} == {s: p["v"] for s, p in sitio.items()}
    assert aqui["palta"]["n"] == [6000] * len(SEMANAS)


def test_pesos_de_hoy_y_de_cada_fecha(biobio):
    p = biobio["palta"]
    assert p["t0"] == "2024-01-01" and p["unidad"] == "kg"
    assert p["n"] == [4500] * len(SEMANAS)            # promedio simple entre los dos tipos
    antes = sum(1 for f in SEMANAS if f < pd.Timestamp("2024-07-01"))
    assert p["v"] == [4950] * antes + [4500] * (len(SEMANAS) - antes)
    assert p["puntos"] == [5] * len(SEMANAS)
    assert p["tipos_en_total"] == ["Feria libre", "Supermercado"]


# ---------- desglose por tipo de punto ----------
def test_un_tipo_con_dos_puntos_no_se_muestra(biobio):
    """La feria de la palta tiene 2 puntos: entra al total (el producto pasa
    con 5), pero no se muestra sola."""
    t = biobio["palta"]["tipos"]
    assert list(t) == ["Supermercado"]
    assert t["Supermercado"]["n"] == [5000] * len(SEMANAS)
    assert t["Supermercado"]["puntos"] == [3] * len(SEMANAS)
    assert t["Supermercado"]["v"][0] == 5500 and t["Supermercado"]["v"][-1] == 5000


def test_tipo_solo_en_semanas_con_tres_puntos_y_sin_relleno(biobio):
    p = biobio["tomate"]
    i, j = list(SEMANAS).index(SIN_FILAS), list(SEMANAS).index(FERIA_CORTA)
    # la semana sin filas repite el total, y los tipos quedan vacíos
    assert p["n"][i] == 1500 and p["arrastre"][i] == 1 and p["puntos"][i] is None
    assert sum(p["arrastre"]) == 1
    assert p["tipos"]["Supermercado"]["n"][i] is None
    assert p["tipos"]["Feria libre"]["n"][i] is None
    # la semana con 2 ferias: el total se publica (5 puntos), la feria no
    assert p["n"][j] == 1500 and p["puntos"][j] == 5 and p["arrastre"][j] == 0
    assert p["tipos"]["Feria libre"]["n"][j] is None
    assert p["tipos"]["Feria libre"]["puntos"][j] is None
    assert p["tipos"]["Supermercado"]["n"][j] == 2000
    resto = [k for k in range(len(SEMANAS)) if k not in (i, j)]
    assert all(p["tipos"]["Feria libre"]["n"][k] == 1000 for k in resto)
    assert all(p["tipos"]["Feria libre"]["puntos"][k] == 3 for k in resto)


def test_todas_las_listas_alineadas(biobio):
    for p in biobio.values():
        n = len(p["v"])
        for k in ("min", "max", "n", "n_min", "n_max", "puntos", "arrastre"):
            assert len(p[k]) == n, k
        for t in p["tipos"].values():
            assert len(t["v"]) == len(t["n"]) == len(t["puntos"]) == n
            # un tipo nunca trae precio donde el total no se publica
            assert all(x is None for x, tot in zip(t["n"], p["n"]) if tot is None)


def test_si_el_total_no_cuadra_se_detiene(filas, monkeypatch):
    """Si la selección de filas del desglose se separa de la de
    series_productos, no se escribe nada."""
    original = R.seleccion

    def otra(df):
        for slug, cont, sub in original(df):
            yield slug, cont, sub.assign(**{"Precio promedio": sub["Precio promedio"] * 2})
    monkeypatch.setattr(R, "seleccion", otra)
    with pytest.raises(RuntimeError, match="no cuadra"):
        R.armar(filas[filas["idr"] == "8"], IPC)


def test_seleccion_elige_lo_que_publica_series_productos(filas):
    sub = filas[filas["idr"] == "8"]
    assert set(I.series_productos(sub, IPC)) <= {s for s, _c, _f in R.seleccion(sub)}


# ---------- IPC y comparación con el sitio ----------
def _sitio(productos=None, ipc_mes="2024-07"):
    """Un indices.json mínimo: un índice con nominal 1.000 y real según IPC."""
    real, nom = [], []
    for f in SEMANAS:
        factor = 1.1 if f < pd.Timestamp("2024-07-01") else 1.0
        nom.append({"time": f.strftime("%Y-%m-%d"), "value": 1000})
        real.append({"time": f.strftime("%Y-%m-%d"), "value": round(1000 * factor)})
    return {"ipc_mes": ipc_mes, "indices": {"x": {"real": real, "nominal": nom}},
            "productos": productos or {}}


def test_ipc_de_indices():
    ipc = R.ipc_de_indices(_sitio())
    assert ipc.index[0] == pd.Timestamp("2024-01-01") and ipc.index[-1] == pd.Timestamp("2024-07-01")
    assert ipc.iloc[-1] / ipc.iloc[0] == pytest.approx(1.1)
    assert list(R._factor(SEMANAS[:1], ipc)) == pytest.approx([1.1])
    assert list(R._factor(SEMANAS[-1:], ipc)) == pytest.approx([1.0])


def test_comparar_con_sitio(filas):
    rm = R.armar(filas[filas["idr"] == "13"], IPC)[0]
    igual = {s: {"t0": p["t0"], "v": list(p["v"])} for s, p in rm.items()}
    assert R.comparar_con_sitio(rm, _sitio(igual)) == []
    # una semana más aquí que en el sitio no es aviso: ODEPA publicó después
    corto = {s: {"t0": p["t0"], "v": p["v"][:-1]} for s, p in igual.items()}
    assert R.comparar_con_sitio(rm, _sitio(corto)) == []
    otro = {s: {"t0": p["t0"], "v": [x + 500 for x in p["v"]]} for s, p in igual.items()}
    avisos = R.comparar_con_sitio(rm, _sitio({**otro, "pera": igual["palta"]}))
    assert any(a.startswith("pera: está en el sitio") for a in avisos)
    assert any(a.startswith("palta:") and "de diferencia" in a for a in avisos)


# ---------- mayoristas por mercado ----------
def _muestra_mayoristas() -> bytes:
    with open(os.path.join(RAIZ, "tests", "muestra_mayoristas.csv"), "rb") as fh:
        return fh.read()


def test_leer_csv_mayorista_por_region():
    """El parámetro nuevo de mayoristas.leer_csv: por omisión sigue siendo
    solo la RM; con None entran todas, con su idr."""
    rm = M.leer_csv(_muestra_mayoristas())
    todas = M.leer_csv(_muestra_mayoristas(), region=None)
    assert set(rm["idr"].astype(str)) == {"13"}
    assert set(todas["idr"].astype(str)) == {"13", "5"}
    assert len(todas) == len(rm) + 1
    assert set(M.leer_csv(_muestra_mayoristas(), region="5")["mercado"].astype(str)) == {
        "Femacal de La Calera"}
    columnas = [c for c in todas.columns if c != "idr"]
    pd.testing.assert_frame_equal(todas[todas["idr"] == "13"][columnas].reset_index(drop=True),
                                  rm[columnas].reset_index(drop=True), check_categorical=False)


def test_mayoristas_region_por_mercado(monkeypatch):
    monkeypatch.setattr(M, "MIN_SEMANAS", 1)
    df = M.leer_csv(_muestra_mayoristas(), region=None)
    rm = df[df["idr"] == "13"]
    out = R.mayoristas_region(rm, IPC)
    assert [m["mercado"] for m in out["mercados"]] == sorted(set(rm["mercado"].astype(str)))
    for slug, por_mercado in out["productos"].items():
        assert slug in M.EQUIVALENCIAS.values()
        for mercado, x in por_mercado.items():
            ref = M.armar(rm[rm["mercado"] == mercado], 1)["productos"][slug]
            for base in ("kg", "un"):
                if base not in ref:
                    assert base not in x
                    continue
                con = [w for w in ref[base]["semanas"]]
                s = x[base]
                assert s["t0"] == con[0]["semana"]
                assert [v for v in s["n"] if v is not None] == [
                    int(round(w["precio_simple"])) for w in con]
                assert len(s["n"]) == len(s["v"]) == len(s["ponderado"]) == len(s["obs"])
    assert out["productos"]       # la muestra trae al menos un producto con equivalente


# ---------- salida ----------
def test_generar_y_escribir(filas, tmp_path):
    datos, log = R.generar(filas[filas["idr"] == "8"], IPC, "de prueba")
    assert datos["region"] == {"id": "8", "nombre": BIOBIO[1]}
    assert datos["semana"] == SEMANAS[-1].strftime("%Y-%m-%d")
    assert datos["licencia"] == "CC BY 4.0" and "ODEPA" in datos["fuente"]
    assert "mayoristas" not in datos
    assert "Catálogo:" in log
    ruta = R.escribir(datos, str(tmp_path))
    assert os.path.basename(ruta) == "region_08.json"
    with open(ruta, encoding="utf-8") as fh:
        assert json.load(fh)["productos"].keys() == datos["productos"].keys()


def test_la_salida_no_puede_ir_a_datos():
    with pytest.raises(SystemExit):
        R.main(["--salida", os.path.join("datos", "regiones")])


def test_no_se_publica():
    """Mostrar regiones en el sitio público es una decisión del dueño que
    este módulo no toma: build_site.py no lo lee, el deploy no copia su
    salida y el workflow que lo corre es manual y no publica."""
    with open(os.path.join(RAIZ, "build_site.py"), encoding="utf-8") as fh:
        sitio = fh.read()
    for palabra in ("precios_regiones", "informe_regional", "empresas/", "region_"):
        assert palabra not in sitio, palabra
    with open(os.path.join(RAIZ, ".gitignore"), encoding="utf-8") as fh:
        assert "empresas/" in fh.read().split()
    assert R.SALIDA == "empresas"
    propios = {"regiones.yml"}
    for ruta in glob.glob(os.path.join(RAIZ, ".github", "workflows", "*.yml")):
        with open(ruta, encoding="utf-8") as fh:
            texto = fh.read()
        if os.path.basename(ruta) in propios:
            disparos = texto.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
            assert disparos.lstrip().startswith("workflow_dispatch:")
            for palabra in ("schedule", "push:", "pull_request"):
                assert palabra not in disparos, palabra
            assert "contents: read" in texto
            for palabra in ("pages", "git push", "git commit", "datos/"):
                assert palabra not in texto, palabra
        else:
            for palabra in ("precios_regiones", "informe_regional", "empresas"):
                assert palabra not in texto, (ruta, palabra)
