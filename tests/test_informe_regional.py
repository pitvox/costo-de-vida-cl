"""El informe regional para empresas (informe_regional.py), sin red.

Cuida el texto (las reglas de CLAUDE.md y, además, sin léxico de trading ni
recomendaciones de dónde comprar), las atribuciones (ODEPA CC BY y
Lightweight Charts), que el gráfico sea Lightweight Charts y no la librería
del sitio público, que los colores salgan de CSS_BASE y que el deslinde
vaya palabra por palabra."""
import csv
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import informe_regional as F  # noqa: E402
import precios_regiones as R  # noqa: E402
from test_precios_regiones import IPC, SEMANAS, _muestra  # noqa: E402
from test_texto import infracciones  # noqa: E402

NODE = shutil.which("node")
# además de las reglas de texto del sitio: sin léxico de trading y sin
# recomendar dónde comprar
VETADAS = re.compile(r"arbitraje|oportunidad|señal|conviene|recomend|aprovech|"
                     r"compra en|mejor precio|más barato en", re.I)
MERCADO = "Vega Monumental Concepción"


@pytest.fixture(scope="module")
def datos():
    filas = R.leer(_muestra(), 2024)
    d, _log = R.generar(filas[filas["idr"] == "8"], IPC, "de prueba",
                        hoy=datetime.date(2025, 3, 3))
    n = len(SEMANAS)
    d["mayoristas"] = {
        "mercados": [{"mercado": MERCADO, "desde": "2024-01-01", "hasta": "2025-02-17"}],
        "productos": {"palta": {MERCADO: {
            "producto_odepa": "Palta",
            "kg": {"t0": "2024-01-01", "n": [3000] * n, "v": [3100] * n,
                   "ponderado": [2900] * n, "obs": [4] * n}}}}}
    return d


@pytest.fixture(scope="module")
def pagina(datos):
    return F.pagina(datos, lwc_js=None)


def _sin_deslinde(texto: str) -> str:
    return texto.replace(F.deslinde(), "")


def _visible(pagina: str) -> str:
    """El HTML sin los datos embebidos (ahí van nombres de ODEPA, no texto
    nuestro)."""
    return re.sub(r'<script type="application/json" id="datos">.*?</script>', "", pagina,
                  flags=re.S)


# ---------- texto ----------
def test_texto_cumple_las_reglas_del_sitio(pagina):
    assert infracciones(_visible(pagina)) == []


def test_sin_lexico_de_trading_ni_recomendaciones(pagina):
    assert VETADAS.findall(_sin_deslinde(_visible(pagina))) == []
    with open(os.path.join(RAIZ, "informe_regional.py"), encoding="utf-8") as fh:
        fuente = fh.read()
    assert re.findall(r"arbitraje|oportunidad|señal", fuente, re.I) == []


def test_sin_ingles_en_la_ayuda(pagina):
    ayuda = " ".join(re.findall(r'<p class="ayuda">(.*?)</p>', pagina, re.S))
    assert ayuda and not re.search(r"zoom|pinch|scroll|click|mouse", ayuda, re.I)


def test_meses_con_nombre_completo(pagina, datos):
    semana = datetime.date.fromisoformat(datos["semana"])
    assert f"Semana del {semana.day} de febrero de {semana.year}" in pagina
    assert "Generado el 3 de marzo de 2025" in pagina


# ---------- atribuciones y deslinde ----------
def test_atribucion_odepa_y_lightweight(pagina):
    assert "ODEPA" in pagina and "CC BY 4.0" in pagina and "datos.odepa.gob.cl" in pagina
    assert "Elaboración de Carestía" in pagina
    assert 'href="https://www.tradingview.com/"' in pagina
    assert re.search(r"Lightweight Charts™, Copyright \(c\) \d{4} TradingView, Inc\.", pagina)


def test_deslinde_palabra_por_palabra(pagina):
    with open(os.path.join(RAIZ, "textos", "metodologia.md"), encoding="utf-8") as fh:
        md = fh.read()
    d = F.deslinde()
    assert d and d in md and pagina.count(d) == 1
    assert d.startswith("Información de consumo") and "\n" not in d


def test_no_se_indexa(pagina):
    assert '<meta name="robots" content="noindex, nofollow">' in pagina


# ---------- gráfico: Lightweight Charts, no la librería del sitio ----------
def test_grafico_en_lightweight_charts(pagina):
    assert "LightweightCharts.createChart" in pagina
    assert f"lightweight-charts@{F.LWC_VERSION}" in pagina          # sin el JS, la CDN
    for vetado in ("charting_library", "TradingView.widget", "datafeeds", "carestia-tv"):
        assert vetado not in pagina, vetado


def test_lightweight_va_dentro_si_se_entrega(datos):
    js = "/*! TradingView Lightweight Charts v0 Copyright (c) 2024 TradingView, Inc. */"
    pagina = F.pagina(datos, lwc_js=js)
    assert f"<script>{js}</script>" in pagina and "unpkg.com" not in pagina
    assert "Copyright (c) 2024 TradingView, Inc.</p>" in pagina


def test_lwc_solo_acepta_el_archivo_esperado(tmp_path, monkeypatch):
    """De la caché sale solo el archivo con el sha256 esperado; con otro y
    sin red, None (el informe lo pide a la CDN)."""
    cache = tmp_path / "lwc.js"
    cache.write_bytes(b"// otro archivo")

    def sin_red(*a, **k):
        raise OSError("sin red")
    import requests
    monkeypatch.setattr(requests, "get", sin_red)
    assert F.lwc(str(cache)) is None
    monkeypatch.setattr(F, "LWC_SHA256", hashlib.sha256(b"// otro archivo").hexdigest())
    assert F.lwc(str(cache)) == "// otro archivo"


# ---------- identidad: los tokens salen de CSS_BASE ----------
def test_tokens_de_css_base(pagina):
    c = F._constantes("CSS_BASE", "TEMA_OSCURO")
    claro = c["CSS_BASE"][:c["CSS_BASE"].index(c["TEMA_OSCURO"])]
    tokens = dict(re.findall(r"--([a-z0-9-]+):(#[0-9a-f]{6})", claro))
    assert tokens["rojo"] == "#c8321c" and tokens["verde"] == "#1a7f47"
    estilo = re.search(r"<style>(.*?)</style>", pagina, re.S).group(1)
    for nombre, valor in tokens.items():
        assert f"--{nombre}:{valor}" in estilo, nombre
    # el informe va siempre en el claro: nada del bloque del modo oscuro
    oscuro = c["CSS_BASE"][c["CSS_BASE"].index(c["TEMA_OSCURO"]):]
    oscuro = oscuro[:oscuro.index("}")]
    assert 'data-tema="oscuro"' not in pagina
    for valor in set(re.findall(r"#[0-9a-f]{6}", oscuro)) - set(tokens.values()):
        assert valor not in pagina, valor
    # y fuera de los tokens no hay colores sueltos en el CSS ni en el JS propios
    assert re.findall(r"#[0-9a-fA-F]{6}\b", F.CSS + F.JS) == []
    assert "Archivo" in pagina


def test_variaciones_con_los_colores_del_sitio():
    assert F.variacion(3.24) == '<i class="f">▲</i> <span class="v-sube">3,2%</span>'
    assert F.variacion(-10.0) == '<i class="f">▼</i> <span class="v-baja">10,0%</span>'
    assert F.variacion(0.04) == '<i class="f">=</i> 0,0%'
    assert F.variacion(None) == F.SIN_DATO


# ---------- contenido ----------
def test_tabla_de_la_semana(pagina, datos):
    assert 'data-slug="palta"' in pagina and 'data-slug="tomate"' in pagina
    assert "pera" not in datos["productos"] and 'data-slug="pera"' not in pagina
    fila = re.search(r'<tr data-slug="palta">.*?</tr>', pagina, re.S).group(0)
    assert "$4.500" in fila and "por kilo" in fila and ">5</td>" in fila
    x = F.fila_semana(datos["productos"]["palta"], datetime.date.fromisoformat(datos["semana"]))
    assert x["vigente"] and x["precio"] == 4500 and x["puntos"] == 5
    assert x["v4"] == 0 and x["v52"] == 0
    assert x["v52_real"] == pytest.approx((4500 / 4950 - 1) * 100)


def test_un_producto_sin_precio_reciente_va_aparte(datos):
    viejo = json.loads(json.dumps(datos))
    p = viejo["productos"]["palta"]
    for k in ("v", "n", "min", "max", "n_min", "n_max", "puntos", "arrastre"):
        p[k] = p[k][:-10]
    for t in p["tipos"].values():
        for k in ("v", "n", "puntos"):
            t[k] = t[k][:-10]
    pagina = F.pagina(viejo, lwc_js=None)
    aparte = pagina.split("Sin precio en las últimas 4 semanas", 1)[1]
    assert 'data-slug="palta"' in aparte and 'data-slug="tomate"' not in aparte


def test_datos_embebidos(pagina, datos):
    m = re.search(r'<script type="application/json" id="datos">(.*?)</script>', pagina, re.S)
    d = json.loads(m.group(1))
    assert d["region"] == "Región del Biobío" and d["semana"] == datos["semana"]
    palta = next(p for p in d["productos"] if p["s"] == "palta")
    assert palta["n"] == datos["productos"]["palta"]["n"]
    assert list(palta["t"]) == ["Supermercado"]
    assert palta["m"][MERCADO]["n"][0] == 3000 and palta["m"][MERCADO]["v"][0] == 3100
    tomate = next(p for p in d["productos"] if p["s"] == "tomate")
    assert tomate["m"] == {}


def test_elegir_productos(datos):
    todos, faltan = F.elegir(datos)
    assert todos == ["palta", "tomate"] and faltan == []
    slugs, faltan = F.elegir(datos, [" Tomate ", "palta", "Pera", "TOMATE"])
    assert slugs == ["tomate", "palta"] and faltan == ["Pera"]
    pagina = F.pagina(datos, slugs=["tomate"], lwc_js=None)
    assert 'data-slug="palta"' not in pagina and "1 producto," in pagina
    with pytest.raises(ValueError):
        F.pagina(datos, slugs=[], lwc_js=None)


def test_csv_con_la_fuente_en_cada_fila(datos, tmp_path):
    ruta = tmp_path / "precios.csv"
    n = F.escribir_csv(datos, ["palta"], str(ruta))
    with open(ruta, encoding="utf-8-sig", newline="") as fh:
        filas = list(csv.DictReader(fh))
    assert len(filas) == n == 3 * len(SEMANAS)
    assert list(filas[0]) == F.COLUMNAS
    assert all("ODEPA" in f["fuente"] and "CC BY 4.0" in f["fuente"] for f in filas)
    assert {f["tipo_de_punto"] for f in filas} == {
        "Total de la región", "Supermercado", f"Mayorista: {MERCADO}"}
    total = [f for f in filas if f["tipo_de_punto"] == "Total de la región"]
    assert total[0]["semana"] == "2024-01-01" and total[0]["unidad"] == "por kilo"
    assert total[0]["precio_pesos_de_cada_fecha"] == "4500"
    assert total[0]["precio_pesos_de_hoy"] == "4950" and total[0]["repite_ultimo_precio"] == "no"
    assert infracciones(ruta.read_text(encoding="utf-8-sig")) == []


def test_main_no_escribe_en_datos_ni_imprime_el_pedido(datos, tmp_path, capsys, monkeypatch):
    with pytest.raises(SystemExit):
        F.main(["--carpeta", os.path.join("datos", "x")])
    R.escribir(datos, str(tmp_path))
    monkeypatch.setattr(F, "lwc", lambda *a, **k: None)
    pedido = tmp_path / "pedido.txt"
    pedido.write_text("Tomate\nProducto Reservado\n", encoding="utf-8")
    assert F.main(["--carpeta", str(tmp_path), "--region", "8", "--pedido", str(pedido),
                   "--nombre", "prueba"]) == 0
    salida = capsys.readouterr().out
    assert "Producto Reservado" not in salida and "Tomate" not in salida
    assert "1 productos del pedido" in salida
    assert (tmp_path / "informe_prueba.html").exists() and (tmp_path / "precios_prueba.csv").exists()


@pytest.mark.skipif(NODE is None, reason="sin Node")
def test_el_js_del_informe_es_valido(pagina, tmp_path):
    js = re.findall(r"<script>(.*?)</script>", pagina, re.S)[-1]
    archivo = tmp_path / "informe.js"
    archivo.write_text(js, encoding="utf-8")
    r = subprocess.run([NODE, "--check", str(archivo)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
