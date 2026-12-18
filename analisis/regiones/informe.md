# Regiones: informe de la fase 1

Diagnóstico de solo lectura. No se tocó `indices.py`, `mayoristas.py`, `validar.py`, `build_site.py` ni ninguna página. Corte: la semana del 07-12-2026, la última del sitio publicado (generado el 12-12-2026, en pesos de noviembre de 2026). Los CSV se bajaron el 18-12-2026 directo de datos.odepa.gob.cl, sin pasar por Actions. Las tablas completas están en `resultados/` y los scripts en esta carpeta.

Fuente: ODEPA, Oficina de Estudios y Políticas Agrarias, datos abiertos bajo licencia CC BY 4.0. Elaboración propia: ODEPA no hizo ni revisó este procesamiento.

## Conteos

**Precio al consumidor.** El CSV no trae ninguna región antes de julio de 2013: de 2008 a 2012 solo existe la RM. El detalle por región y año (productos, semanas, sectores, puntos y filas por tipo) está en `resultados/cobertura_region_anio.csv`.

| Región | Primera fila | Sectores y puntos, 2026 | Productos con filas, 2026 | En catálogo con la vara de la RM | Con serie continua y vigente | Primer año completo | Semanas bajo 3 puntos |
|---|---|---|---|---|---|---|---|
| Arica y Parinacota | 06-10-2014 | 1 y 5 | 129 | 36 | 16 | ninguno | 83,7% |
| Coquimbo | 02-06-2014 | 3 y 12 | 119 | 117 | 91 | 2015 | 12,3% |
| Valparaíso | 07-07-2014 | 6 y 23 | 120 | 119 | 95 | 2015 | 3,0% |
| Metropolitana | 17-03-2008 | 8 y 23 | 123 | 121 | 100 | 2013 | 2,6% |
| Maule | 01-07-2013 | 3 y 12 | 120 | 120 | 94 | 2014 | 10,3% |
| Ñuble | 03-09-2018 | 3 y 11 | 118 | 119 | 87 | 2019 | 19,9% |
| Biobío | 22-07-2013 | 5 y 18 | 119 | 119 | 83 | 2014 | 11,1% |
| La Araucanía | 04-08-2014 | 8 y 31 | 142 | 126 (119 de los de la RM) | 98 | 2016 | 8,2% |
| Los Lagos | 11-08-2014 | 4 y 13 | 119 | 118 | 91 | 2015 | 13,0% |

Cómo leerla. Un punto es un sector con un tipo de punto ("Concepción | Supermercado"), igual que en la RM: el CSV no dice cuántos locales hay detrás de cada fila. "En catálogo" es lo que deja pasar `series_productos` tal cual (unidad reconocida, limpieza y al menos 3 puntos en la semana), que exige una sola semana publicable. "Continua y vigente" es la medida que sirve: precio en la última semana y en 42 o más de las últimas 52, y además está en el catálogo de la RM. "Primer año completo" es el primero con 60 o más productos con precio en 40 semanas o más. "Semanas bajo 3 puntos" es la parte de las semanas con filas que la vara descarta. El catálogo del sitio tiene hoy 121 productos, no 120.

Tipos de punto en las filas de 2026: supermercado entre 39% (Arica) y 64% (Los Lagos), feria libre entre 16% (Los Lagos) y 36% (Valparaíso), carnicería entre 11% y 17%, panadería 1% a 3%. Supermercado en línea solo existe en la RM (8%). Mercado mayorista aparece como punto solo en la RM y La Araucanía (2% cada una), y mercado minorista solo en Arica (27%) y La Araucanía (10%).

**Mayoristas de frutas y hortalizas.** Hay 9 mercados fuera de Santiago, con precio diario desde 2013 o 2014. Vara de `mayoristas.py` (unidad con factor, limpieza, 52 semanas con precio), aplicada a cada mercado por separado.

| Mercado | Desde | Productos y días por semana, 2026 | Series por kilo con la vara | Con precio en las últimas 4 semanas | De los 45 del sitio, con precio reciente | Mediana sobre Lo Valledor (productos) | Mismo signo de 2022 a 2026 |
|---|---|---|---|---|---|---|---|
| Agrícola del Norte, Arica | 10-11-2014 | 64 y 4,8 | 38 | 31 | 26 | +14,6% (14) | 11 |
| La Palmera, La Serena | 04-06-2014 | 58 y 4,7 | 38 | 31 | 28 | +10,2% (20) | 15 |
| Agro de Limarí, Ovalle | 08-07-2014 | 26 y 2,0 | 23 | 20 | 19 | -16,9% (13) | 12 |
| Femacal, La Calera | 06-06-2014 | 60 y 4,8 | 46 | 37 | 33 | +12,2% (23) | 16 |
| Macroferia, Talca | 30-07-2013 | 50 y 4,8 | 43 | 31 | 29 | +8,4% (19) | 10 |
| Agro Chillán | 10-11-2014 | 62 y 4,7 | 41 | 34 | 32 | +12,9% (20) | 14 |
| Vega Monumental, Concepción | 30-07-2013 | 61 y 3,8 | 37 | 32 | 31 | +11,0% (20) | 12 |
| Vega Modelo, Temuco | 15-09-2014 | 74 y 4,8 | 53 | 42 | 32 | +37,8% (21) | 20 |
| Lagunitas, Puerto Montt | 15-09-2014 | 55 y 4,7 | 42 | 36 | 31 | +55,4% (21) | 21 |
| Lo Valledor, Santiago (referencia) | 01-03-1994 | 68 y 4,8 | 50 | 38 | 34 | | |

La mediana sobre Lo Valledor compara el promedio simple semanal por kilo de las últimas 52 semanas, en los productos con 26 o más semanas comunes. Mezcla variedades, calidades y orígenes: es una primera mirada, no una comparación de producto idéntico.

## Lo que encontré

**1. Siete regiones pasan la vara, con historia más corta. Arica no.** Entre 83 y 98 productos tienen serie continua y vigente en cada región (la RM, con la misma medida, 100). La historia utilizable parte en 2014 (Maule, Biobío), 2015 (Coquimbo, Valparaíso, Los Lagos), 2016 (La Araucanía) y 2019 (Ñuble): 8 a 13 años contra los 19 de la RM. Arica tiene un solo sector y cinco puntos, así que la vara de 3 puntos descarta el 83,7% de sus semanas y deja fuera todas sus carnes, lácteos, pan y abarrotes.

**2. El quiebre de marzo de 2013 no existe en regiones, pero cada una tiene los suyos, y el método por tipo no deja comparar con la RM tal cual.**
- Ninguna región tiene filas antes del corte, así que la regla de tipos estables usa ahí su rama simple (80% de todas las semanas). La participación de los tipos en las filas no salta más de 15 puntos entre años en ninguna región, salvo el Biobío en 2022.
- Los quiebres propios son de sectores. Biobío: Chillán, Chillán Viejo, Bulnes y San Carlos salen entre agosto y septiembre de 2018 (pasan a Ñuble) y Los Ángeles en marzo de 2020; esos sectores eran el 54,6% de las filas de 2016 a agosto de 2018 y en carnicerías cotizaban 7% más barato que el Gran Concepción (en supermercados, igual). Además, entre abril de 2020 y septiembre de 2021 sus ferias traen menos de la cuarta parte de las filas de 2019 (62 en el segundo trimestre de 2020, contra unas 3.000). Valparaíso suma Calera, Quillota y Villa Alemana en agosto de 2015; La Araucanía pasa de 2 a 6 sectores en diciembre de 2015 y a 8 en 2018; Los Lagos pierde Frutillar en noviembre de 2021. Una serie regional larga cruza esos cambios sin que el método los vea, porque estratifica por tipo y no por sector.
- El método corre, pero con menos apoyo: la mediana de puntos por tipo estable y semana es 5 en la RM, Valparaíso y La Araucanía, 3 en Coquimbo, Maule y Biobío, 2 en Ñuble y Los Lagos y 1 en Arica. Un tipo estable descansa en un solo punto en el 4,2% de las semanas en la RM y en el 22,4% en Los Lagos.
- Sin contar Arica, los tipos estables de una región no son los de la RM en 158 de 831 productos (19%; en el Biobío, 33 de 119). Comparar las dos series tal como salen compara, por ejemplo, feria con supermercado: la frutilla de Valparaíso sale 60,1% más barata que en la RM con el método actual y 32,1% más cara comparando feria con feria. En 48 de 693 pares la diferencia entre las dos formas pasa de 5 puntos.

**3. Al consumidor, la diferencia con la RM es chica y la mitad de las veces cambia de signo.** Con los mismos tipos de punto en los dos lados y en pesos de noviembre de 2026, últimas 52 semanas: la mediana por región va de -1,2% (Ñuble) a +2,8% (Los Lagos), con Arica aparte (+12,1%, solo 21 frutas y hortalizas); 438 de 693 pares quedan dentro de 5% y 96 pasan de 10%. De 2022 a 2026, 344 pares mantienen el signo todos los años y 320 lo cambian (en el Biobío, 24 lo mantienen y 59 lo cambian). Lo que sí se repite: la carne bovina va 4% a 7% más cara en Coquimbo, Valparaíso, Maule y La Araucanía y 4,9% más barata en el Biobío, y las frutas y hortalizas van 23% más caras en Los Lagos. Esa brecha de Los Lagos está entera en las ferias: supermercado contra supermercado es +0,8% y feria contra feria +61,9% (24 productos), justo donde la región tiene menos puntos.

Los 10 productos con la brecha más grande que se mantiene (mismo signo en 90% de las semanas del último año y en cada año de 2022 a 2026, una fila por producto):

| Producto | Región | Tipos comparados | Región | RM | Brecha | De 2022 a 2026 |
|---|---|---|---|---|---|---|
| Ajo (unidad) | Arica y Parinacota | feria | $380 | $234 | +62,6% | +55,1% a +76,4% (sin 2022) |
| Brócoli (unidad) | Los Lagos | feria y supermercado | $2.110 | $1.395 | +51,3% | +46,3% a +53,9% |
| Coliflor (unidad) | Los Lagos | feria y supermercado | $2.177 | $1.470 | +48,0% | +42,8% a +49,0% |
| Apio (unidad) | Los Lagos | feria y supermercado | $1.893 | $1.397 | +35,5% | +33,7% a +49,6% |
| Plátano (kilo) | Los Lagos | feria y supermercado | $1.770 | $1.327 | +33,4% | +27,4% a +35,0% |
| Frutilla (kilo) | Valparaíso | feria | $2.394 | $1.813 | +32,1% | +16,8% a +32,6% |
| Repollo (unidad) | Los Lagos | feria y supermercado | $2.541 | $1.964 | +29,4% | +23,6% a +48,8% |
| Pimiento (unidad) | Los Lagos | feria y supermercado | $1.266 | $983 | +28,8% | +24,5% a +29,1% |
| Pera (kilo) | Los Lagos | feria y supermercado | $2.178 | $1.697 | +28,4% | +25,9% a +31,2% |
| Lechuga (unidad) | Los Lagos | feria y supermercado | $1.555 | $1.213 | +28,2% | +26,9% a +33,3% |

Ocho de los diez son de Los Lagos. Fuera de esa región, lo más grande que se mantiene es el asado de tira en Ñuble (-27,2%, carnicería), el osobuco en La Araucanía (-23,0%, carnicería) y el repollo en Coquimbo (-21,9%). ODEPA no asegura que la variedad y la calidad sean las mismas entre regiones, y el ajo y las hortalizas por unidad no tienen calibre.

**4. Donde hay diferencia grande y estable es entre mercados mayoristas.** Contra Lo Valledor, la mediana del valor absoluto de la brecha es 16,9% y 131 de 171 pares mantienen el signo de 2022 a 2026. Puerto Montt (+55,4%) y Temuco (+37,8%) van sobre Santiago en casi todos sus productos; Ovalle va debajo (-16,9%). Son 9 mercados con precio diario y volumen, 20 a 42 series por kilo con precio reciente en cada uno, y hoy `mayoristas.py` los descarta al filtrar la RM.

## Inventario de ODEPA

El portal datos.odepa.gob.cl publica 6 conjuntos (API `package_list`, 18-12-2026), todos con licencia "Creative Commons Attribution" (`cc-by`):

| Conjunto | Frecuencia e historia | Geografía | ¿Lo usamos? |
|---|---|---|---|
| Precios al consumidor | semanal, un CSV por año, 2008 a 2026 | 9 regiones (8 fuera de la RM desde 2013 o 2014, Ñuble desde 2018) | solo la RM |
| Precios mayoristas de frutas y hortalizas | diario (días hábiles), 1994 a 2026, con volumen | 13 mercados, 9 fuera de Santiago | solo la RM, en `mayoristas.py`, sin publicar |
| Precios mayoristas de flores y follajes | martes y jueves en Santiago, jueves en Temuco, 1999 a 2026 | 2 mercados | no (no es alimento) |
| Comercio exterior | mensual, un CSV de exportaciones y uno de importaciones por año, 1998 a 2026; fuente Aduanas | región de origen y país | no |
| Precios de uva para vinificación | en la vendimia, 2020 a 2026, precio por poder comprador | Coquimbo a Biobío | no |
| Catastro frutícola CIREN | anual, 1999 a 2025, superficie plantada | comuna | no |

El comercio exterior de alimentos existe y sirve como contexto (volumen y valor FOB por producto, mes y región), no como precio interno. Trigo y otros granos, huevos y carnes al por mayor, insumos, ganado en ferias (Afech), Boletín de carne bovina y leche a productor **no están en el portal de datos abiertos**. Si existen, están en www.odepa.gob.cl o en sus consultas en línea, que no pude abrir (ver abajo).

Columnas del CSV de precios al consumidor que no aprovechamos:
- **Región.** Todo lo de este informe.
- **Variedad y calidad.** En frutas y hortalizas el campo `Producto` viene como "Palta|Hass|Primera" (45% de las filas) y `indices.py` se queda con lo que va antes de la primera barra: promedia Hass con otras variedades y primera con segunda.
- **Sector.** Se usa solo para contar puntos. Es la comuna o el barrio en regiones, y en la RM incluye "Internet", "Mercado Lo Valledor" y "Mercado Vega Mapocho".
- **Tipo de punto.** Se usa para el promedio, pero no se muestra: el precio por tipo (supermercado, feria, carnicería) ya está calculado y nadie lo ve.
- **Mínimo y máximo.** Se usan como mecha de las velas. En la RM de 2026, el 19% de las filas trae mínimo igual a máximo.

Del CSV mayorista no se usan variedad, calidad, origen (la provincia de donde viene el producto) ni mínimo y máximo.

## Lo que no pude verificar

1. **Las series de ODEPA fuera del portal.** Esta sesión no alcanza www.odepa.gob.cl, apps.odepa.gob.cl, aplicativos.odepa.gob.cl, reportes.odepa.gob.cl ni bibliotecadigital.odepa.gob.cl, y la lectura por otra vía quedó bloqueada. No confirmé ni descarté el boletín semanal de ganado en ferias (Afech), el Boletín de carne bovina con novillo gordo por región, ganado en pie y leche a productor por consulta, granos, huevos y carnes al por mayor ni insumos. No lo infiero: hay que permitir esos hosts y hacer esa parte de nuevo.
2. **Tres frutas de la RM.** La réplica del catálogo da los 121 productos del sitio; 118 calzan semana por semana con diferencia máxima de $15 (0,96% en el peor caso, por el redondeo del IPC). En ciruela, durazno y nectarín, el CSV de hoy trae semanas que el sitio del 12-12-2026 no tiene: el nectarín del sitio termina el 03-02-2025 y el CSV lo trae con 10 u 11 puntos por semana del 29-12-2025 a abril de 2026 y desde el 23-11-2026. No sé si ODEPA cargó esas filas después o si el build las perdió. Hay que mirarlo después de la corrida de hoy.
3. **El IPC.** No tengo las credenciales del Banco Central en este entorno. Lo leí del propio sitio (índice ajustado sobre índice a precio de la época, por mes), que es el mismo IPC por construcción, pero parte en mayo de 2008.
4. **Cuántos locales hay detrás de cada punto.** El CSV no lo trae.
5. **Qué mide la compuerta del 15-01-2027.** No está en el repo. Más abajo supongo que mide el interés de empresas por la capa pagada; si mide otra cosa, la clasificación cambia.
6. **Que el producto sea el mismo entre regiones.** Mismo nombre no asegura misma variedad, calidad ni calibre.

## Medidas para la opción (c)

Build con el `indices.json` del sitio, en un contenedor de 4 núcleos:

| | Hoy | Con las 8 regiones |
|---|---|---|
| Series | 121 | 995 (874 más) |
| `datos/` | 1.645.720 bytes | 9,4 MB (5,7 veces) |
| `catalogo.json` | 67.490 bytes | 555 KB si van en el mismo archivo |
| `index.html` | 182.337 bytes, con tope de 200 KB | sin margen: las regiones no pueden entrar a la portada |
| `series_productos` en `indices.py` | 40 s | 193 s más |
| `build_site.py` | 7,3 s | sin medir: depende de si llevan ficha y tarjeta |

No hay descarga adicional: son los mismos CSV.

## Recomendación: (a)

**(a) Nada en el sitio, regiones solo en la capa para empresas. Unas 24 horas.** Es lo que recomiendo. Un comprador de regiones necesita su nivel y su tendencia, y eso los datos lo dan hoy en siete regiones, por tipo de punto. Y lo que distingue a una región de otra está en los mayoristas, que ya bajamos y botamos. Desglose: módulo aparte que arma el precio al consumidor por región y tipo de punto con las reglas de `indices.py` sin modificarlo (6 h), `mayoristas.py` por mercado en vez de solo la RM (4 h), tests sin red (4 h), una plantilla de informe privado con Lightweight Charts (7 h) y un workflow que lo arme cada semana como artefacto privado, fuera de Pages (3 h). No cambia LOCKED #6 ni la metodología publicada.

**(b) Página pública "precios en regiones". Unas 36 horas, más dos decisiones tuyas.** No la recomiendo ahora. La tabla diría que casi todo cuesta parecido a Santiago y que la mitad de las diferencias cambia de signo de un año a otro, y lo que más llamaría la atención (Los Lagos) descansa en dos puntos por semana. Para ser correcta necesita una regla nueva de comparación (tipos comunes), que es metodología y requiere tu autorización, además de cambiar LOCKED #6.

**(c) Series regionales en el buscador de los gráficos. Unas 70 horas.** No. Multiplica `datos/` por 5,7 y el cálculo por 6, obliga a tocar `validar.py`, el datafeed, Comparar y Arma tu canasta, y pone en un gráfico de 12 años series que cambian de sectores a mitad de camino (Biobío en 2018 y 2020) y pierden las ferias en la pandemia.

**Qué acerca la compuerta y qué es vitrina.** Suponiendo que la compuerta mide el interés de empresas: la acerca (a), y dentro de (a), primero los mayoristas por mercado y después el consumidor por región y tipo de punto. También la acerca confirmar las series de ganado y carne, porque un comprador de carne pregunta por el novillo antes que por el precio de góndola. (b) y (c) son vitrina: no le sirven a un comprador y gastan el mes que queda. Si después del 15-01 quieres algo público, lo más barato y defendible es una nota en Novedades con dos o tres diferencias que se mantienen, no una sección.

El entregable del punto 6 se entrega fuera del repo.
