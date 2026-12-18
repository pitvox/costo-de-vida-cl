"""Baja a la carpeta de trabajo (fuera del repo) los CSV de ODEPA con todas
las regiones, los metadatos de los conjuntos del portal y el indices.json
publicado en carestia.cl.

  python analisis/regiones/descargar.py

Unos 720 MB de precios al consumidor y 900 MB de precios mayoristas. Un CSV
ya bajado con el tamaño que informa el portal no se baja de nuevo.
"""
import json
import os
import time

import requests

from comun import ruta

API = "https://datos.odepa.gob.cl/api/3/action/"
CON_CSV = ("precios-consumidor", "precios-mayoristas-de-frutas-y-hortalizas")
SESION = requests.Session()


def get(url, **kw):
    for i in range(5):
        try:
            r = SESION.get(url, timeout=300, **kw)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            print(f"  [{type(e).__name__}; reintento {i + 1}]", flush=True)
            time.sleep(3 * 2 ** i)
    raise SystemExit("no pude bajar " + url)


def main():
    os.makedirs(ruta("sitio"), exist_ok=True)
    with open(ruta("sitio", "indices.json"), "wb") as fh:
        fh.write(get("https://carestia.cl/indices.json").content)
    conjuntos = get(API + "package_list").json()["result"]
    print("conjuntos del portal:", ", ".join(conjuntos))
    for ds in conjuntos:
        meta = get(API + "package_show", params={"id": ds}).json()["result"]
        os.makedirs(ruta("odepa", ds), exist_ok=True)
        with open(ruta("odepa", ds, "_meta.json"), "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False)
        if ds not in CON_CSV:
            continue
        for r in meta["resources"]:
            if (r.get("format") or "").upper() != "CSV":
                continue
            destino = ruta("odepa", ds, os.path.basename(r["url"]))
            if (os.path.exists(destino) and r.get("size")
                    and os.path.getsize(destino) == int(r["size"])):
                continue
            contenido = get(r["url"]).content
            with open(destino, "wb") as fh:
                fh.write(contenido)
            print(ds, os.path.basename(destino), len(contenido), flush=True)


if __name__ == "__main__":
    main()
