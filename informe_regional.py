"""
informe_regional.py: el informe de precios de una región para una empresa, en
un solo archivo HTML con los gráficos en Lightweight Charts, y su CSV.

Material para empresas. Corre aparte del sitio: lee los empresas/region_*.json
que escribe precios_regiones.py y deja el informe en la misma carpeta, que está
en .gitignore y que el deploy no copia. No toca indices.py ni build_site.py, y
nada de lo que escribe llega a carestia.cl.

El repositorio es público: el nombre de un cliente o de un prospecto no va en
el código, en los commits ni en los logs. La lista de productos de un pedido se
pasa por la línea de comandos o en un archivo guardado fuera del repositorio,
y el informe con esa lista se arma en un computador propio, no en GitHub
Actions (ahí los artefactos de un repositorio público los puede bajar
cualquier persona con cuenta). Este script no imprime la lista: solo cuenta.

El informe describe: precio de la semana, variación, precio por tipo de punto
de venta y precio en el mercado mayorista de la región. No recomienda dónde
comprar.

Qué trae el HTML:
  - la tabla de la semana: precio, variación de 4 semanas y de 12 meses, y de
    12 meses descontada la inflación, con el rojo y el verde del sitio;
  - por producto, el gráfico semanal (total de la región, cada tipo de punto
    y, si hay, el mercado mayorista), en pesos de cada fecha o en pesos de hoy,
    y el promedio de cada mes de los últimos 12;
  - cómo se calcula, las fuentes (ODEPA, CC BY 4.0) y el deslinde, copiado
    palabra por palabra de textos/metodologia.md.

La identidad sale de build_site.py sin importarlo (necesita un indices.json
para cargarse): los tokens se leen del texto de CSS_BASE, que sigue siendo el
único lugar donde viven. Lightweight Charts va dentro del archivo, para que
el informe abra sin conexión: se baja una vez del registro de npm, se revisa
su sha256 y queda en .cache/.

Correr:
  python precios_regiones.py --mayoristas
  python informe_regional.py                         # un informe por región
  python informe_regional.py --region 8 --productos "Palta, Pollo Entero"
  python informe_regional.py --region 8 --pedido ../pedido.txt --nombre pedido
"""
import argparse
import ast
import csv
import datetime
import glob
import hashlib
import html
import io
import json
import os
import re
import tarfile

import indices as I

RAIZ = os.path.dirname(os.path.abspath(__file__))
CARPETA = "empresas"
LWC_VERSION = "4.1.3"
LWC_ARCHIVO = "dist/lightweight-charts.standalone.production.js"
LWC_TGZ = ("https://registry.npmjs.org/lightweight-charts/-/"
           f"lightweight-charts-{LWC_VERSION}.tgz")
LWC_CDN = f"https://unpkg.com/lightweight-charts@{LWC_VERSION}/{LWC_ARCHIVO}"
LWC_SHA256 = "0c146b9bfbc6e5f19da1a0de876dae43023c332d5157d82f7575f9b7653ee519"
LWC_CACHE = os.path.join(".cache", f"lightweight-charts-{LWC_VERSION}.js")
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
         "septiembre", "octubre", "noviembre", "diciembre"]
POR_UNIDAD = {"kg": "por kilo", "l": "por litro", "un": "por unidad"}
VIGENTE_DIAS = 28        # con precio en las últimas 4 semanas de la región
SIN_DATO = "·"
ATRIBUCION = ("Fuente: ODEPA (Oficina de Estudios y Políticas Agrarias), precios al consumidor "
              "y precios mayoristas de frutas y hortalizas, datos.odepa.gob.cl, licencia "
              "CC BY 4.0. Elaboración de Carestía.")


# ---------------- Identidad: se lee de build_site.py ----------------
def _constantes(*nombres) -> dict:
    """Constantes de texto de build_site.py leídas de su fuente, sin
    importarlo (al importarse abre indices.json)."""
    with open(os.path.join(RAIZ, "build_site.py"), encoding="utf-8") as fh:
        arbol = ast.parse(fh.read())
    out = {}
    for n in arbol.body:
        if (isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name) and n.targets[0].id in nombres
                and isinstance(n.value, ast.Constant) and isinstance(n.value.value, str)):
            out[n.targets[0].id] = n.value.value
    faltan = [x for x in nombres if x not in out]
    if faltan:
        raise RuntimeError(f"build_site.py ya no trae {', '.join(faltan)} como texto")
    return out


def identidad() -> tuple:
    """(link de las fuentes, CSS base) del sitio: el bloque :root del claro
    de CSS_BASE con sus tokens, tal cual, y las reglas base que lo siguen. El
    bloque del modo oscuro no entra: el informe va siempre en el claro."""
    c = _constantes("CSS_BASE", "TEMA_OSCURO", "FUENTES")
    base, i = c["CSS_BASE"], c["CSS_BASE"].index(c["TEMA_OSCURO"])
    css = base[:i] + base[base.index("}", i) + 1:]
    return c["FUENTES"], re.sub(r"/\*.*?\*/", "", css, flags=re.S).strip()


def deslinde() -> str:
    """El deslinde del sitio, palabra por palabra, de textos/metodologia.md."""
    with open(os.path.join(RAIZ, "textos", "metodologia.md"), encoding="utf-8") as fh:
        m = re.search(r"^## Deslinde\s*\n+(.+?)\s*(?:\n#|\Z)", fh.read(), re.M | re.S)
    if not m:
        raise RuntimeError("textos/metodologia.md ya no trae la sección Deslinde")
    return m.group(1).strip()


def lwc(cache: str = LWC_CACHE):
    """El JS de Lightweight Charts para dejarlo dentro del informe: de la
    caché o, si no está, del paquete del registro de npm. Solo vale el
    archivo con el sha256 esperado. Sin red, None: el informe lo pide
    entonces a la CDN al abrirse."""
    def bueno(b):
        return hashlib.sha256(b).hexdigest() == LWC_SHA256
    if os.path.exists(cache):
        with open(cache, "rb") as fh:
            b = fh.read()
        if bueno(b):
            return b.decode("utf-8")
    try:
        import requests
        r = requests.get(LWC_TGZ, timeout=60)
        r.raise_for_status()
        with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as tgz:
            b = tgz.extractfile("package/" + LWC_ARCHIVO).read()
    except Exception as e:  # noqa
        print(f"AVISO sin Lightweight Charts del registro de npm ({type(e).__name__}): "
              "el informe lo pedirá a la CDN al abrirse")
        return None
    if not bueno(b):
        raise RuntimeError("el Lightweight Charts que entregó npm no tiene el sha256 esperado")
    os.makedirs(os.path.dirname(cache) or ".", exist_ok=True)
    with open(cache, "wb") as fh:
        fh.write(b)
    return b.decode("utf-8")


# ---------------- Formato ----------------
def clp(x) -> str:
    return SIN_DATO if x is None else I.clp(x)


def fecha_larga(d: datetime.date) -> str:
    return f"{d.day} de {MESES[d.month - 1]} de {d.year}"


def mes_largo(aaaa_mm: str) -> str:
    a, m = aaaa_mm.split("-")
    return f"{MESES[int(m) - 1]} de {a}"


def variacion(x) -> str:
    """Una variación en % como en el sitio: la flecha en gris al lado y el
    número en rojo si el precio subió, en verde si bajó y en el color del
    texto si redondea a 0,0. Sin dato, el marcador."""
    if x is None:
        return SIN_DATO
    r = round(x, 1)
    num = f"{abs(r):.1f}".replace(".", ",") + "%"
    if r == 0:
        return f'<i class="f">=</i> {num}'
    return (f'<i class="f">{"▲" if r > 0 else "▼"}</i> '
            f'<span class="{"v-sube" if r > 0 else "v-baja"}">{num}</span>')


def _dia(t0: str, i: int) -> datetime.date:
    return datetime.date.fromisoformat(t0) + datetime.timedelta(days=7 * i)


# ---------------- Selección de productos ----------------
def elegir(datos: dict, pedidos: list = None) -> tuple:
    """(slugs, no encontrados). Sin pedido, todos los productos de la
    región, por grupo y nombre. Con pedido, en su orden: cada texto se busca
    como clave, como nombre o como el slug que indices.py le da al nombre."""
    prods = datos["productos"]
    if not pedidos:
        return sorted(prods, key=lambda s: (prods[s]["grupo"], prods[s]["label"].lower())), []
    por_nombre = {p["label"].strip().lower(): s for s, p in prods.items()}
    slugs, faltan = [], []
    for texto in pedidos:
        t = texto.strip()
        if not t:
            continue
        s = (t if t in prods else por_nombre.get(t.lower())
             or (I._slug(t) if I._slug(t) in prods else None))
        if s is None:
            faltan.append(t)
        elif s not in slugs:
            slugs.append(s)
    return slugs, faltan


# ---------------- Tabla de la semana ----------------
def fila_semana(p: dict, semana: datetime.date) -> dict:
    """Lo que la tabla dice de un producto: su última semana con precio (y
    si es de las últimas 4 de la región), el precio en pesos de esa fecha,
    las variaciones y los puntos de venta de su última semana con dato
    propio."""
    n, v = p["n"], p["v"]
    i = max(k for k, x in enumerate(n) if x is not None)

    def var(xs, k):
        if i - k < 0 or not xs[i] or not xs[i - k]:
            return None
        return (xs[i] / xs[i - k] - 1) * 100
    propia = max((k for k in range(i + 1) if n[k] is not None and not p["arrastre"][k]),
                 default=i)
    f = _dia(p["t0"], i)
    return {"fecha": f, "vigente": (semana - f).days <= VIGENTE_DIAS, "precio": n[i],
            "v4": var(n, 4), "v52": var(n, 52), "v52_real": var(v, 52),
            "puntos": p["puntos"][propia], "fecha_propia": _dia(p["t0"], propia)}


def tabla_semana(datos: dict, slugs: list) -> str:
    semana = datetime.date.fromisoformat(datos["semana"])
    prods = datos["productos"]
    filas = {s: fila_semana(prods[s], semana) for s in slugs}
    vigentes = [s for s in slugs if filas[s]["vigente"]]
    resto = [s for s in slugs if not filas[s]["vigente"]]
    out = ['<table class="semana"><thead><tr><th>Producto</th><th>Precio</th>'
           '<th>4 semanas</th><th>12 meses</th><th>12 meses, descontada la inflación</th>'
           '<th>Puntos de venta</th></tr></thead><tbody>']
    grupo = None
    for s in vigentes:
        p, x = prods[s], filas[s]
        if p["grupo"] != grupo:
            grupo = p["grupo"]
            out.append(f'<tr class="grupo"><th colspan="6">{html.escape(grupo)}</th></tr>')
        nota = ("" if x["fecha"] == semana else
                f' <small>semana del {fecha_larga(x["fecha"])}</small>')
        out.append(
            f'<tr data-slug="{html.escape(s)}"><th><a href="#detalle">{html.escape(p["label"])}</a> '
            f'<small>{POR_UNIDAD[p["unidad"]]}</small></th>'
            f'<td>{clp(x["precio"])}{nota}</td><td>{variacion(x["v4"])}</td>'
            f'<td>{variacion(x["v52"])}</td><td>{variacion(x["v52_real"])}</td>'
            f'<td>{SIN_DATO if x["puntos"] is None else x["puntos"]}</td></tr>')
    out.append("</tbody></table>")
    if resto:
        out.append('<h3>Sin precio en las últimas 4 semanas</h3><table class="semana fuera">'
                   '<thead><tr><th>Producto</th><th>Último precio</th><th>Semana</th></tr>'
                   '</thead><tbody>')
        for s in resto:
            p, x = prods[s], filas[s]
            out.append(
                f'<tr data-slug="{html.escape(s)}"><th><a href="#detalle">'
                f'{html.escape(p["label"])}</a> <small>{POR_UNIDAD[p["unidad"]]}</small></th>'
                f'<td>{clp(x["precio"])}</td><td>{fecha_larga(x["fecha"])}</td></tr>')
        out.append("</tbody></table>")
    return "\n".join(out)


# ---------------- Datos que van dentro del HTML ----------------
def compacto(datos: dict, slugs: list) -> dict:
    """Lo que el JS del informe necesita, con claves cortas."""
    may = datos.get("mayoristas", {}).get("productos", {})
    productos = []
    for s in slugs:
        p = datos["productos"][s]
        m = {}
        for mercado, x in may.get(s, {}).items():
            serie = x.get(p["unidad"])
            if serie:
                m[mercado] = {"t0": serie["t0"], "n": serie["n"], "v": serie["v"]}
        productos.append({
            "s": s, "l": p["label"], "u": p["unidad"], "g": p["grupo"], "t0": p["t0"],
            "n": p["n"], "v": p["v"], "p": p["puntos"], "a": p["arrastre"],
            "et": p["tipos_en_total"],
            "t": {t: {"n": x["n"], "v": x["v"], "p": x["puntos"]} for t, x in p["tipos"].items()},
            "m": m})
    return {"region": datos["region"]["nombre"], "semana": datos["semana"],
            "ipc_mes": datos["ipc"]["mes"], "productos": productos}


# ---------------- La página ----------------
CSS = """
  body { padding:0 20px 56px; line-height:1.5; }
  .hoja { max-width:1080px; margin:0 auto; }
  header.cab { display:flex; justify-content:space-between; align-items:baseline;
    gap:16px; flex-wrap:wrap; padding:22px 0 14px; border-bottom:2px solid var(--tinta); }
  .marca { font-weight:800; font-size:22px; letter-spacing:.02em; text-transform:uppercase; }
  .cab span { font-size:13px; font-weight:600; color:var(--tinta2); }
  h1 { font-size:30px; line-height:1.15; font-weight:700; margin:26px 0 6px; }
  h2 { font-size:20px; font-weight:700; margin:40px 0 10px; padding-top:14px;
    border-top:1px solid var(--line); }
  h3 { font-size:15px; font-weight:700; margin:26px 0 8px; }
  p { margin:8px 0; max-width:76ch; }
  .bajada { color:var(--tinta2); }
  small { font-size:12px; font-weight:400; color:var(--tinta3); }
  a { color:inherit; }
  table { border-collapse:collapse; width:100%; font-size:14px; }
  th, td { text-align:right; padding:6px 10px; border-bottom:1px solid var(--line);
    font-weight:400; white-space:nowrap; }
  thead th { font-size:12px; font-weight:600; color:var(--tinta2); white-space:normal;
    vertical-align:bottom; }
  th:first-child, td:first-child { text-align:left; white-space:normal; }
  tbody th { font-weight:500; }
  td { font-weight:700; }
  tr.grupo th { font-size:12px; font-weight:600; color:var(--tinta2); background:var(--panel); }
  tr[data-slug] { cursor:pointer; }
  tr[data-slug]:hover, tr.activo { background:var(--hover); }
  .rueda { overflow-x:auto; }
  .f { font-style:normal; color:var(--tinta3); }
  .v-sube { color:var(--sube); }
  .v-baja { color:var(--baja); }
  .controles { display:flex; gap:10px 18px; flex-wrap:wrap; align-items:center; margin:12px 0; }
  select, button { font:inherit; font-size:14px; color:var(--tinta); background:var(--bg);
    border:1px solid var(--line); border-radius:4px; padding:7px 10px; }
  select { min-width:260px; max-width:100%; }
  button { cursor:pointer; font-weight:600; }
  button:hover { background:var(--hover); }
  button[aria-pressed="true"] { background:var(--tinta); color:var(--bg); border-color:var(--tinta); }
  .grupo-b { display:inline-flex; gap:4px; }
  #grafico { height:420px; border:1px solid var(--line); margin-top:6px; }
  #leyenda { display:flex; flex-wrap:wrap; gap:6px 18px; font-size:13px; margin:10px 0 2px; }
  #leyenda label { display:inline-flex; align-items:center; gap:6px; cursor:pointer; }
  #leyenda i { display:inline-block; width:18px; height:0; border-top:3px solid; }
  #leyenda b { font-weight:700; }
  .ayuda, .pie { font-size:13px; color:var(--tinta2); }
  .pie { margin-top:44px; padding-top:14px; border-top:2px solid var(--tinta); }
  .pie p { max-width:none; }
  ul { margin:8px 0 8px 20px; max-width:76ch; }
  li { margin:4px 0; }
  @media (max-width:640px) { h1 { font-size:24px; } #grafico { height:320px; } }
  @media print { .controles, .ayuda { display:none; } tr[data-slug] { cursor:auto; } }
"""

JS = r"""
(function () {
  "use strict";
  var D = JSON.parse(document.getElementById("datos").textContent);
  var MESES = __MESES__;
  var POR = {kg: "por kilo", l: "por litro", un: "por unidad"};
  var raiz = getComputedStyle(document.documentElement);
  function tok(n) { return raiz.getPropertyValue("--" + n).trim(); }
  var CMP = [tok("cmp1"), tok("cmp2"), tok("cmp3"), tok("cmp4")];
  var est = {slug: D.productos.length ? D.productos[0].s : null, modo: "n", rango: 156, ocultas: {}};
  var grafico = null, series = [], lins = [];

  function $(id) { return document.getElementById(id); }
  function dia(t0, i) {
    var d = new Date(t0 + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + 7 * i);
    return d;
  }
  function iso(d) { return d.toISOString().slice(0, 10); }
  function clp(x) { return "$" + String(Math.round(x)).replace(/\B(?=(\d{3})+(?!\d))/g, "."); }
  function larga(d) { return d.getUTCDate() + " de " + MESES[d.getUTCMonth()] + " de " + d.getUTCFullYear(); }
  function esc(s) {
    return String(s).replace(/[&<>"]/g, function (c) {
      return {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c];
    });
  }
  function producto() {
    for (var i = 0; i < D.productos.length; i++) if (D.productos[i].s === est.slug) return D.productos[i];
    return null;
  }

  // las líneas de un producto: el total, cada tipo de punto y cada mercado mayorista
  function lineas(p) {
    var out = [{id: "total", nombre: "Total de la región", color: tok("producto"), ancho: 3,
                estilo: 0, t0: p.t0, n: p.n, v: p.v, p: p.p}];
    Object.keys(p.t).sort().forEach(function (t, k) {
      out.push({id: "t:" + t, nombre: t, color: CMP[k % 4], ancho: 2, estilo: k < 4 ? 0 : 2,
                t0: p.t0, n: p.t[t].n, v: p.t[t].v, p: p.t[t].p});
    });
    Object.keys(p.m).sort().forEach(function (m, k) {
      out.push({id: "m:" + m, nombre: "Mayorista: " + m, color: tok("tinta3"), ancho: 2,
                estilo: [2, 1, 3, 4][k % 4], t0: p.m[m].t0, n: p.m[m].n, v: p.m[m].v});
    });
    return out;
  }
  function valores(l) { return l[est.modo]; }
  function ultimo(xs, hasta) {
    for (var i = Math.min(xs.length - 1, hasta == null ? xs.length - 1 : hasta); i >= 0; i--) {
      if (xs[i] != null) return i;
    }
    return -1;
  }

  function pintarGrafico(p) {
    if (!window.LightweightCharts) {
      $("grafico").textContent = "El gráfico necesita conexión para cargarse.";
      return;
    }
    if (!grafico) {
      grafico = LightweightCharts.createChart($("grafico"), {
        autoSize: true,
        layout: {background: {type: "solid", color: tok("bg")}, textColor: tok("tinta2"),
                 fontFamily: tok("sans")},
        grid: {vertLines: {color: tok("grid")}, horzLines: {color: tok("grid")}},
        rightPriceScale: {borderColor: tok("line")},
        timeScale: {borderColor: tok("line")},
        crosshair: {vertLine: {color: tok("cruz")}, horzLine: {color: tok("cruz")}},
        localization: {locale: "es-CL", priceFormatter: clp}
      });
      grafico.subscribeCrosshairMove(function (param) { pintarLeyenda(param); });
    }
    series.forEach(function (s) { grafico.removeSeries(s); });
    series = [];
    lins = lineas(p);
    lins.forEach(function (l) {
      var s = grafico.addLineSeries({color: l.color, lineWidth: l.ancho, lineStyle: l.estilo,
                                     priceLineVisible: false, lastValueVisible: false,
                                     visible: !est.ocultas[l.id]});
      // Lightweight Charts une con una recta los puntos a cada lado de un
      // hueco: el tramo que sale del último punto antes del hueco va
      // transparente, y una semana suelta (hueco a los dos lados) va como marca
      var xs = valores(l), datos = [], sueltas = [];
      for (var i = 0; i < xs.length; i++) {
        var t = iso(dia(l.t0, i));
        if (xs[i] == null) { datos.push({time: t}); continue; }
        var antes = i > 0 && xs[i - 1] != null, despues = i + 1 < xs.length && xs[i + 1] != null;
        var d = {time: t, value: xs[i]};
        if (!despues && i + 1 < xs.length) d.color = "transparent";
        if (!antes && !despues) {
          sueltas.push({time: t, position: "inBar", shape: "circle", color: l.color, size: 0.4});
        }
        datos.push(d);
      }
      s.setData(datos);
      s.setMarkers(sueltas);
      series.push(s);
    });
    encuadrar(p);
    pintarLeyenda(null);
  }
  function encuadrar(p) {
    if (!grafico) return;
    var fin = dia(p.t0, p.n.length - 1);
    if (!est.rango) { grafico.timeScale().fitContent(); return; }
    var ini = new Date(fin); ini.setUTCDate(ini.getUTCDate() - 7 * est.rango);
    var t0 = new Date(p.t0 + "T00:00:00Z");
    lins.forEach(function (l) { var d = new Date(l.t0 + "T00:00:00Z"); if (d < t0) t0 = d; });
    if (ini < t0) ini = t0;
    grafico.timeScale().setVisibleRange({from: iso(ini), to: iso(fin)});
  }
  // sin el cursor encima, la leyenda trae el precio de la última semana del
  // total, o el de hasta 4 semanas antes: una línea que terminó hace años
  // (un mercado que ya no existe) queda sin cifra
  function pintarLeyenda(param) {
    var h = "", p = producto(), fin = p ? dia(p.t0, ultimo(valores(lins[0]))) : null;
    lins.forEach(function (l, k) {
      var x = null;
      if (param && param.time && param.seriesData) {
        var d = param.seriesData.get(series[k]);
        if (d && d.value != null) x = d.value;
      } else if (fin) {
        var xs = valores(l), j = Math.round((fin - new Date(l.t0 + "T00:00:00Z")) / 6048e5);
        var i = ultimo(xs, j);
        if (i >= 0 && j - i <= 4) x = xs[i];
      }
      h += '<label><input type="checkbox" data-linea="' + esc(l.id) + '"' +
           (est.ocultas[l.id] ? "" : " checked") + '><i style="border-top-color:' + l.color +
           (l.estilo ? ";border-top-style:dashed" : "") + '"></i>' + esc(l.nombre) +
           " <b>" + (x == null ? "" : clp(x)) + "</b></label>";
    });
    $("leyenda").innerHTML = h;
  }

  // la descripción de la última semana con dato propio
  function pintarTexto(p) {
    var xs = p[est.modo], i = xs.length - 1;
    while (i >= 0 && (xs[i] == null || p.a[i])) i--;
    if (i < 0) { $("texto").innerHTML = ""; return; }
    var f = dia(p.t0, i), h = [];
    var pesos = est.modo === "v" ? " (en pesos de hoy)" : "";
    h.push("<p><b>" + esc(p.l) + "</b>, precio " + POR[p.u] + pesos + ". En la semana del " +
           larga(f) + ": <b>" + clp(xs[i]) + "</b> en la " + esc(D.region) +
           (p.p[i] == null ? "" : ", con precios de " + p.p[i] + " puntos de venta") + ".</p>");
    var tipos = Object.keys(p.t).sort().filter(function (t) { return p.t[t][est.modo][i] != null; });
    if (tipos.length) {
      var partes = tipos.map(function (t) {
        return esc(t) + ", " + clp(p.t[t][est.modo][i]) + " (" + p.t[t].p[i] + " puntos)";
      });
      var frase = "Por tipo de punto de venta: " + partes.join("; ") + ".";
      if (tipos.length > 1) {
        var vals = tipos.map(function (t) { return p.t[t][est.modo][i]; });
        var mn = Math.min.apply(null, vals), mx = Math.max.apply(null, vals);
        if (mx > mn) {
          frase += " Entre el tipo con el precio más alto y el tipo con el más bajo hubo " +
                   clp(mx - mn) + " de diferencia (" +
                   String(Math.round((mx / mn - 1) * 100)) + "% sobre el más bajo).";
        }
      }
      h.push("<p>" + frase + "</p>");
    }
    if (p.et.length) {
      h.push("<p>El total de la región promedia estos tipos de punto: " +
             p.et.map(esc).join(", ") + ".</p>");
    }
    Object.keys(p.m).sort().forEach(function (m) {
      var s = p.m[m], k = Math.round((f - new Date(s.t0 + "T00:00:00Z")) / 6048e5);
      var ys = s[est.modo];
      if (k >= 0 && k < ys.length && ys[k] != null) {
        h.push("<p>En el mercado mayorista (" + esc(m) + "), esa semana: " + clp(ys[k]) + " " +
               POR[p.u] + ", promedio simple de lo transado. Ese precio mezcla variedades, " +
               "calidades y orígenes.</p>");
      }
    });
    $("texto").innerHTML = h.join("");
  }

  // el promedio de cada mes de los últimos 12
  function pintarMeses(p) {
    var fin = dia(p.t0, p.n.length - 1), meses = [];
    for (var k = 0; k < 12; k++) {
      var d = new Date(Date.UTC(fin.getUTCFullYear(), fin.getUTCMonth() - k, 1));
      meses.push(d.getUTCFullYear() + "-" + ("0" + (d.getUTCMonth() + 1)).slice(-2));
    }
    var cols = lineas(p).map(function (l) {
      var xs = valores(l), suma = {}, cuenta = {};
      for (var i = 0; i < xs.length; i++) {
        if (xs[i] == null) continue;
        var m = iso(dia(l.t0, i)).slice(0, 7);
        suma[m] = (suma[m] || 0) + xs[i];
        cuenta[m] = (cuenta[m] || 0) + 1;
      }
      return {l: l, suma: suma, cuenta: cuenta};
    }).filter(function (c) { return meses.some(function (m) { return c.cuenta[m]; }); });
    var h = '<table><thead><tr><th>Mes</th>';
    cols.forEach(function (c) { h += "<th>" + esc(c.l.nombre) + "</th>"; });
    h += "<th>Semanas con precio</th></tr></thead><tbody>";
    meses.forEach(function (m) {
      h += "<tr><th>" + MESES[+m.slice(5) - 1] + " de " + m.slice(0, 4) + "</th>";
      cols.forEach(function (c) {
        h += "<td>" + (c.cuenta[m] ? clp(c.suma[m] / c.cuenta[m]) : "__SIN_DATO__") + "</td>";
      });
      h += "<td>" + (cols.length && cols[0].cuenta[m] ? cols[0].cuenta[m] : 0) + "</td></tr>";
    });
    $("meses").innerHTML = h + "</tbody></table>";
  }

  function pintar() {
    var p = producto();
    if (!p) return;
    $("producto").value = p.s;
    Array.prototype.forEach.call(document.querySelectorAll("tr[data-slug]"), function (tr) {
      tr.classList.toggle("activo", tr.getAttribute("data-slug") === p.s);
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-modo]"), function (b) {
      b.setAttribute("aria-pressed", String(b.getAttribute("data-modo") === est.modo));
    });
    Array.prototype.forEach.call(document.querySelectorAll("[data-rango]"), function (b) {
      b.setAttribute("aria-pressed", String(+b.getAttribute("data-rango") === est.rango));
    });
    pintarGrafico(p);
    pintarTexto(p);
    pintarMeses(p);
  }

  $("producto").addEventListener("change", function () {
    est.slug = this.value; est.ocultas = {}; pintar();
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest("[data-modo]");
    if (b) { est.modo = b.getAttribute("data-modo"); pintar(); return; }
    b = e.target.closest("[data-rango]");
    if (b) { est.rango = +b.getAttribute("data-rango"); pintar(); return; }
    var tr = e.target.closest("tr[data-slug]");
    if (tr) { est.slug = tr.getAttribute("data-slug"); est.ocultas = {}; pintar(); }
  });
  $("leyenda").addEventListener("change", function (e) {
    var id = e.target.getAttribute("data-linea");
    if (!id) return;
    est.ocultas[id] = !e.target.checked;
    lins.forEach(function (l, k) {
      if (l.id === id && series[k]) series[k].applyOptions({visible: e.target.checked});
    });
  });
  pintar();
})();
"""


def _json_script(x) -> str:
    return json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def pagina(datos: dict, slugs: list = None, lwc_js: str = None) -> str:
    """El HTML completo del informe de una región con los productos pedidos
    (todos, sin pedido). lwc_js es el JS de Lightweight Charts para dejarlo
    dentro del archivo; sin él, el informe lo pide a la CDN."""
    if slugs is None:
        slugs, _ = elegir(datos)
    if not slugs:
        raise ValueError("el informe no tiene productos")
    fuentes, base = identidad()
    region = datos["region"]["nombre"]
    semana = datetime.date.fromisoformat(datos["semana"])
    prods = datos["productos"]
    con_may = any(datos.get("mayoristas", {}).get("productos", {}).get(s) for s in slugs)
    opciones, grupo = [], None
    for s in sorted(slugs, key=lambda s: (prods[s]["grupo"], prods[s]["label"].lower())):
        p = prods[s]
        if p["grupo"] != grupo:
            if grupo is not None:
                opciones.append("</optgroup>")
            grupo = p["grupo"]
            opciones.append(f'<optgroup label="{html.escape(grupo)}">')
        opciones.append(f'<option value="{html.escape(s)}">{html.escape(p["label"])}</option>')
    opciones.append("</optgroup>")
    m = re.search(r"Copyright \(c\) (\d{4}) TradingView", lwc_js or "")
    anio_lwc = m.group(1) if m else "2023"
    script_lwc = (f"<script>{lwc_js}</script>" if lwc_js else
                  f'<script src="{LWC_CDN}"></script>')
    n = len(slugs)
    como = [
        "El precio de cada semana es el promedio de los precios que ODEPA registró en los "
        f"puntos de venta de la {html.escape(region)}, con el mismo método del catálogo de "
        "carestia.cl para la Región Metropolitana.",
        f"Una semana se muestra solo si ODEPA registró el producto en al menos "
        f"{I.LIMPIEZA_MIN_PUNTOS} puntos de venta de la región. Con menos, queda vacía.",
        f"El total promedia los tipos de punto de venta que tienen precio en al menos el "
        f"{I.TIPO_ESTABLE:.0%} de las semanas. Cada tipo de punto se muestra solo en las "
        f"semanas en que tuvo al menos {I.LIMPIEZA_MIN_PUNTOS} puntos de venta.",
        f"Una semana sin dato propio repite el último precio, hasta por {I.TIPO_FFILL} semanas.",
        f"Los pesos de hoy descuentan la inflación con el IPC de {mes_largo(datos['ipc']['mes'])}.",
    ]
    if con_may:
        como.append("El precio mayorista es el promedio simple de lo transado en la semana en "
                    "cada mercado. Mezcla variedades, calidades y orígenes: no es el mismo "
                    "producto que se mide al consumidor.")
    return f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>Precios en la {html.escape(region)}. Carestía</title>
{fuentes}
<style>
{base}
{CSS}</style>
</head>
<body>
<div class="hoja">
<header class="cab"><div class="marca">Carestía</div><span>Informe para empresas</span></header>
<h1>Precios al consumidor en la {html.escape(region)}</h1>
<p class="bajada">Semana del {fecha_larga(semana)}. {n} {"producto" if n == 1 else "productos"},
por semana, por tipo de punto de venta{" y en el mercado mayorista" if con_may else ""}.</p>

<h2>La semana</h2>
<p class="ayuda">Precio en pesos de la semana. Elige un producto de la tabla para ver su detalle.</p>
<div class="rueda">
{tabla_semana(datos, slugs)}
</div>

<h2 id="detalle">Detalle por producto</h2>
<div class="controles">
<select id="producto" aria-label="Producto">
{chr(10).join(opciones)}
</select>
<span class="grupo-b"><button type="button" data-modo="n">Pesos de cada fecha</button><button type="button" data-modo="v">Pesos de hoy</button></span>
<span class="grupo-b"><button type="button" data-rango="52">1 año</button><button type="button" data-rango="156">3 años</button><button type="button" data-rango="260">5 años</button><button type="button" data-rango="0">Todo</button></span>
</div>
<div id="texto"></div>
<div id="grafico"></div>
<div id="leyenda"></div>
<p class="ayuda">Para acercar, usa dos dedos o la rueda sobre el gráfico. Para moverte en el tiempo, arrástralo.</p>
<h3>Promedio de cada mes</h3>
<div class="rueda" id="meses"></div>

<h2>Cómo se calcula</h2>
<ul>
{chr(10).join(f"<li>{x}</li>" for x in como)}
</ul>

<div class="pie">
<p>{ATRIBUCION}</p>
<p>Gráficos: <a href="https://www.tradingview.com/">TradingView</a> Lightweight Charts™, Copyright (c) {anio_lwc} TradingView, Inc.</p>
<p>{html.escape(deslinde())}</p>
<p>Generado el {fecha_larga(datetime.date.fromisoformat(datos["generado"]))}.</p>
</div>
</div>
<script type="application/json" id="datos">{_json_script(compacto(datos, slugs))}</script>
{script_lwc}
<script>{JS.replace("__MESES__", json.dumps(MESES, ensure_ascii=False)).replace("__SIN_DATO__", SIN_DATO)}</script>
</body>
</html>
"""


# ---------------- CSV ----------------
COLUMNAS = ["region", "producto", "unidad", "semana", "tipo_de_punto", "precio_pesos_de_cada_fecha",
            "precio_pesos_de_hoy", "puntos_de_venta", "repite_ultimo_precio", "fuente"]


def filas_csv(datos: dict, slugs: list):
    """Una fila por semana con precio: el total de la región, cada tipo de
    punto y cada mercado mayorista ("Mayorista: ..."), con la fuente en cada
    fila porque el archivo viaja solo."""
    region = datos["region"]["nombre"]
    fuente = "ODEPA, datos.odepa.gob.cl, CC BY 4.0. Elaboración de Carestía"
    may = datos.get("mayoristas", {}).get("productos", {})
    for s in slugs:
        p = datos["productos"][s]
        uni = POR_UNIDAD[p["unidad"]]
        series = [("Total de la región", p["t0"], p["n"], p["v"], p["puntos"], p["arrastre"])]
        series += [(t, p["t0"], x["n"], x["v"], x["puntos"], None)
                   for t, x in sorted(p["tipos"].items())]
        series += [(f"Mayorista: {m}", x[p["unidad"]]["t0"], x[p["unidad"]]["n"],
                    x[p["unidad"]]["v"], None, None)
                   for m, x in sorted(may.get(s, {}).items()) if p["unidad"] in x]
        for nombre, t0, n, v, puntos, arrastre in series:
            for i, precio in enumerate(n):
                if precio is None:
                    continue
                yield [region, p["label"], uni, _dia(t0, i).isoformat(), nombre, precio,
                       "" if v[i] is None else v[i],
                       "" if puntos is None or puntos[i] is None else puntos[i],
                       "" if arrastre is None else ("sí" if arrastre[i] else "no"), fuente]


def escribir_csv(datos: dict, slugs: list, ruta: str) -> int:
    n = 0
    with open(ruta, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(COLUMNAS)
        for fila in filas_csv(datos, slugs):
            w.writerow(fila)
            n += 1
    return n


def main(argv: list = None) -> int:
    p = argparse.ArgumentParser(description="Informe regional para empresas (HTML y CSV)")
    p.add_argument("--carpeta", default=CARPETA,
                   help=f"donde están los region_*.json y donde queda el informe ({CARPETA})")
    p.add_argument("--region", default="", help="ID region de ODEPA (por omisión, todas)")
    p.add_argument("--productos", default="", help="productos separados por coma")
    p.add_argument("--pedido", default="",
                   help="archivo con un producto por línea; guárdalo fuera del repositorio")
    p.add_argument("--nombre", default="",
                   help="nombre de los archivos de salida, sin extensión (con --region)")
    args = p.parse_args(argv)
    if os.path.normpath(args.carpeta).split(os.sep)[0] == "datos":
        p.error("el informe no puede ir a datos/: el deploy copia esa carpeta entera")
    if args.nombre and not args.region:
        p.error("--nombre va con --region")

    pedidos = [x for x in args.productos.split(",") if x.strip()]
    if args.pedido:
        with open(args.pedido, encoding="utf-8") as fh:
            pedidos += [x for x in fh.read().splitlines() if x.strip()]
    rutas = (sorted(glob.glob(os.path.join(args.carpeta, "region_*.json"))) if not args.region
             else [os.path.join(args.carpeta, f"region_{int(args.region):02d}.json")])
    if not rutas:
        p.error(f"no hay region_*.json en {args.carpeta}: corre antes precios_regiones.py")
    lwc_js = lwc()
    for ruta in rutas:
        with open(ruta, encoding="utf-8") as fh:
            datos = json.load(fh)
        slugs, faltan = elegir(datos, pedidos)
        if faltan:
            print(f"AVISO {len(faltan)} productos del pedido no pasan la vara o no están "
                  f"en la {datos['region']['nombre']}")
        if not slugs:
            print(f"AVISO {datos['region']['nombre']}: ningún producto, no se escribe")
            continue
        base = args.nombre or os.path.splitext(os.path.basename(ruta))[0]
        salida = os.path.join(args.carpeta, f"informe_{base}.html")
        with open(salida, "w", encoding="utf-8") as fh:
            fh.write(pagina(datos, slugs, lwc_js))
        n = escribir_csv(datos, slugs, os.path.join(args.carpeta, f"precios_{base}.csv"))
        print(f"{salida}: {datos['region']['nombre']}, {len(slugs)} productos, "
              f"{os.path.getsize(salida) / 1e6:.1f} MB; el CSV, {n} filas")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
