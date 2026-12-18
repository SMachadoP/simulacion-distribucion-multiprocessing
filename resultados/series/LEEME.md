# Series experimentales registradas

`python -m distribucion.experimentos` crea una carpeta por serie. Cada carpeta contiene:

- `mediciones.csv`: todas las mediciones de la serie, completas o no;
- `serie.json`: el estado de la serie, el orden de ejecución y los parámetros;
- `entorno.json`: el entorno del equipo;
- capturas de la GUI, si se usó `--capturas`.

Ninguna serie se borra. Solo la serie **oficial** se copia a `resultados/mediciones.csv`.

| Serie | Estado | Uso | Motivo |
|---|---|---|---|
| `serie_20261216_160707` | completa (18/18) | **Reemplazada. No usar para promedios.** | Puso en evidencia un defecto de coordinación: el despacho de lotes se hacía antes de recibir resultados, con solo 2 lotes en vuelo por trabajador, y los trabajadores quedaban ociosos entre callbacks de la GUI. Con N = 100 000, p = 1 tardó 16,8 s frente a 3,0 s después de la corrección. Se conserva como evidencia del defecto. |
| `serie_20261216_161449` | completa (18/18) | Reemplazada. Datos válidos, pero de una versión intermedia del código. | Se ejecutó con el defecto ya corregido. Después cambió `experimentos.py` (posición de la ventana de la serie y restauración de la etiqueta de tiempo), sin afectar al cálculo ni a la medición. Se repitió la serie para que el código publicado sea el que se midió. Sirve para comparar la variabilidad entre series. |
| `serie_20261216_161839` | completa (18/18) | **OFICIAL** → `resultados/mediciones.csv` | Ejecutada con el código final. Pasa las 126 comprobaciones de `python -m analisis.resumen`. |

Entre las series 2 y 3, los tiempos multiproceso son casi iguales: con N = 100 000, 3,00 y 3,06 s con p = 1, y 1,79 y 1,82 s con p = 2. En cambio, el secuencial con la GUI pasó de 3,07 s a 4,39 s. El análisis de esta diferencia está en `analisis/base_para_informe.md`, pregunta 4.

Otras evidencias que no son experimentos oficiales:

- `evidencias/serie_detenida_demostracion/`: una serie de prueba que se detuvo a propósito. La medición cancelada quedó registrada con `estado = cancelada` y la serie con `estado = detenida`.
