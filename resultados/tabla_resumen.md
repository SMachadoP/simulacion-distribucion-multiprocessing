# Tabla de tiempos (generada desde resultados/mediciones.csv)

No editar a mano: regenerar con `python -m analisis.resumen`.
Serie: `serie_20261216_161839`. Tiempos en segundos, medidos con la aplicación GUI.

| N | Modalidad | t1 | t2 | t3 | Promedio | Mín. | Máx. | Rendimiento (jornadas/s) | S = Ts/Tp | E = S/p |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 000 | Secuencial | 0.339 | 0.437 | 0.426 | 0.401 | 0.339 | 0.437 | 24961 | — | — |
| 10 000 | Multiproceso p=1 | 0.465 | 0.452 | 0.440 | 0.452 | 0.440 | 0.465 | 22108 | 0.886 | 0.886 |
| 10 000 | Multiproceso p=2 | 0.368 | 0.315 | 0.313 | 0.332 | 0.313 | 0.368 | 30129 | 1.207 | 0.604 |
| 100 000 | Secuencial | 4.405 | 4.352 | 4.403 | 4.387 | 4.352 | 4.405 | 22796 | — | — |
| 100 000 | Multiproceso p=1 | 3.113 | 2.998 | 3.074 | 3.062 | 2.998 | 3.113 | 32663 | 1.433 | 1.433 |
| 100 000 | Multiproceso p=2 | 1.796 | 1.829 | 1.846 | 1.824 | 1.796 | 1.846 | 54829 | 2.405 | 1.203 |

## Indicadores empresariales (idénticos en las 9 ejecuciones de cada N)

| Indicador | N = 10 000 | N = 100 000 |
|---|---:|---:|
| Entregas puntuales | 118 416 | 1 184 044 |
| Entregas tardías | 1 584 | 15 956 |
| Entregas puntuales (%) | 98.6800 | 98.6703 |
| Jornadas completamente puntuales | 8 500 | 84 838 |
| Jornadas completamente puntuales (%) | 85.0000 | 84.8380 |
| Retraso acumulado (min) | 17 842 | 181 315 |
| Retraso promedio por entrega (min) | 0.148683 | 0.151096 |
| Costo acumulado (USD) | 1 223 760 | 12 239 340 |
| Costo promedio diario (USD) | 122.3760 | 122.3934 |
| V1: entregas puntuales (%) | 99.2033 | 99.1808 |
| V1: entregas tardías | 478 | 4 915 |
| V2: entregas puntuales (%) | 98.1567 | 98.1598 |
| V2: entregas tardías | 1 106 | 11 041 |
| ¿Alcanza la meta del 95 % de jornadas puntuales? | no | no |
