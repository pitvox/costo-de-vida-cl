# Regiones: diagnóstico de la fase 1

Diagnóstico de solo lectura sobre lo que traen los CSV de ODEPA fuera de la Región Metropolitana. No toca `indices.py`, `mayoristas.py`, `build_site.py` ni el sitio, y nada de esto se publica. El resultado está en [`informe.md`](informe.md) y las tablas completas en `resultados/`.

Los scripts importan las reglas de `indices.py` y `mayoristas.py` (unidades, tipos estables, limpieza, mínimo de puntos) y las aplican a las filas de cada región. Los CSV y el `indices.json` publicado se guardan fuera del repo, en `.cache/regiones` (o donde diga `REGIONES_TRABAJO`).

```bash
pip install pandas numpy requests
cd analisis/regiones
python descargar.py             # CSV de ODEPA (1,6 GB) e indices.json de carestia.cl
python cargar.py                # precios al consumidor de todas las regiones
python regiones.py              # cobertura, catálogo por región y composición
python brecha.py                # diferencia de nivel con la RM
python sectores.py              # quiebres de sectores del Biobío
python mayoristas_regiones.py   # mercados mayoristas fuera de Santiago
```

Todo corta en la última semana del sitio publicado. El IPC no se pide al Banco Central: se lee del propio sitio (en cada semana, el índice ajustado sobre el índice a precio de la época), para que los pesos sean los mismos. `regiones.py` rehace primero el catálogo de la RM y lo compara con el sitio.

**Atribución:** datos de ODEPA, Oficina de Estudios y Políticas Agrarias, [Precios al consumidor](https://datos.odepa.gob.cl/dataset/precios-consumidor) y [Precios mayoristas de frutas y hortalizas](https://datos.odepa.gob.cl/dataset/precios-mayoristas-de-frutas-y-hortalizas), bajo licencia [Creative Commons Atribución 4.0 (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/deed.es). Las tablas de `resultados/` son elaboración propia sobre esos datos, modificados: filas agrupadas por región, producto y semana, precio por kilo, unidad o litro, filas descartadas por la limpieza y promedios. ODEPA no hizo ni revisó este procesamiento. La inflación es el IPC del Banco Central de Chile, leído del sitio.
