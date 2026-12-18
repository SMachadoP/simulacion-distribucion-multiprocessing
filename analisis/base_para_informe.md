# Base para el informe técnico (material de apoyo, no es el informe final)

Este documento reúne evidencia y respuestas preliminares a las seis preguntas de la sección 9 del enunciado. El informe PDF lo redacta otro integrante.

**Fuentes de los números.** Todos los tiempos e indicadores salen de:

- `resultados/mediciones.csv` (serie oficial `serie_20261216_161839`);
- `resultados/resumen.csv` y `resultados/tabla_resumen.md`, generados por `python -m analisis.resumen`.

Si se vuelve a ejecutar la serie, hay que **regenerar** las tablas y revisar las cifras citadas aquí.

**Material de contexto no oficial**, señalado como tal cuando se usa:

- `evidencias/diagnostico_gui.txt`;
- `evidencias/referencia_terminal.txt`;
- las series reemplazadas descritas en `resultados/series/LEEME.md`.

**Pendiente de completar por el equipo:** integrantes, contribución de cada integrante y el hash del commit final (`git rev-parse HEAD`).

---

## 1. ¿Se alcanza la meta del 95 %? ¿Qué ruta concentra los incumplimientos? Limitaciones

**Respuesta: no.** Con N = 100 000 jornadas, solo el **84,838 %** de las jornadas tuvo las 12 entregas puntuales; con N = 10 000, el 85,000 %. La meta del 95 % está unos 10 puntos por encima.

| Indicador (N = 100 000) | Valor |
|---|---|
| Entregas puntuales | 1 184 044 de 1 200 000 (98,6703 %) |
| Entregas tardías | 15 956 |
| Jornadas completamente puntuales | 84 838 (84,838 %) |
| Retraso promedio por entrega (incluye ceros) | 0,151 min |
| Costo promedio diario | USD 122,3934 (120 fijos + 15 × 0,15956 tardías por día) |
| V1: puntualidad y tardías | 99,1808 %, 4 915 tardías |
| V2: puntualidad y tardías | 98,1598 %, **11 041 tardías** |

- **El porcentaje alto de entregas oculta el problema.** El 98,7 % de entregas puntuales no implica jornadas puntuales: basta una tardía entre las 12 para que la jornada no cuente. Por eso la meta se evalúa por jornada.
- **La ruta más problemática es V2.** Concentra el 69 % de las tardías (11 041 de 15 956). El JSON lo explica, con este cálculo hecho sobre los rangos y no simulado:
  - La suma de los viajes medios es 105 min en V1 (75–135) y **115 min en V2** (85–145).
  - Las descargas suman 90 min de media en ambas (60–120).
  - El valor esperado de los incidentes es 6 × 0,10 × 20 = 12 min.
  - La última entrega esperada cae hacia las 11:27 en V1 y las **11:37 en V2**, lo que deja 33 y 23 min de holgura.
  - Sin ningún incidente, el peor caso ya supera las 12:00 en ambas rutas: 735 min en V1 y 745 min en V2.
- **Precisión de la estimación** (cálculo estadístico, no simulado). El error estándar de la proporción es √(0,848 × 0,152 / 100 000) ≈ 0,0011, de modo que el intervalo aproximado del 95 % es 84,84 % ± 0,22 puntos. La conclusión de que no se alcanza la meta no depende del azar del muestreo.
- **Limitaciones:**
  - El caso es ficticio y los tiempos son didácticos.
  - Los viajes y descargas son uniformes e independientes.
  - Hay como máximo un incidente por tramo, con demora fija.
  - No se modela el tráfico correlacionado entre tramos o días, ni el retorno al depósito.
  - Se evalúa un único plan.
  - El resultado es una estimación **bajo los supuestos del modelo**, no un pronóstico de la operación real.

## 2. ¿Por qué los escenarios se pueden paralelizar? Vehículo, jornada, lote y proceso

- **La jornada es independiente.** Cada jornada usa su propio generador, `random.Random(semilla_base + id_dia)`, y no lee ni escribe nada compartido con otras jornadas. Su resultado depende solo de la configuración y de su identificador. Por eso es la **unidad de trabajo**.
  - *Evidencia:* `test_jornada_independiente_del_orden_de_ejecucion` y el recálculo exacto de las jornadas recuperadas tras una cancelación (`test_cancelacion_durante_la_ejecucion`).
- **El vehículo no es una unidad paralela.** V1 y V2 comparten el generador de la jornada, en el orden V1 y luego V2. Separarlos cambiaría los sorteos de V2. Además, el número de vehículos no determina el número de procesos.
- **El lote es la unidad de despacho y de mensaje.** Agrupa 100 jornadas consecutivas para amortizar la serialización y el uso de la cola: se envía un `Acumulador` por lote, no un mensaje por entrega. El último lote puede ser menor (23 jornadas con lotes de 10 dan 10 + 10 + 3).
- **El proceso es el ejecutor.** Hay p procesos `spawn` fijos, y cada uno toma el siguiente lote disponible de la cola compartida, lo que equivale a un reparto dinámico.
  - *Evidencia:* en la captura `gui_N100000_multiproceso_2t.png` de la serie oficial, cada trabajador procesó 500 lotes. En la serie 2 se repartieron 499 y 501: el reparto depende de cuál trabajador queda libre primero.
- **Coste de la independencia.** La consolidación consiste en sumar enteros: conmutativa y exacta, sin dependencia del orden de llegada.

## 3. ¿Los modos generan los mismos resultados?

**Sí, con igualdad exacta de todos los conteos enteros.**

- **Serie oficial:** en las 9 ejecuciones de cada N (3 secuenciales, 3 con p = 1 y 3 con p = 2), los acumuladores enteros son idénticos. Esto incluye entregas, jornadas puntuales, retraso acumulado, costo acumulado y los valores por ruta (`resultados/verificacion.md`, 126 comprobaciones superadas).
- **Valores de referencia:** coinciden en ambos tamaños. Con N = 10 000: 118 416 / 1 584, 8 500 jornadas puntuales, 17 842 min y USD 1 223 760. Con N = 100 000: 1 184 044 / 15 956, V1 4 915 y V2 11 041.
- **Por qué coinciden:**
  - La semilla depende de la jornada, no del PID, del trabajador ni del lote.
  - El orden de los sorteos es fijo: por parada, viaje, `random()` y descarga, siempre los tres, incluso con p = 0 o p = 1.
  - Los vehículos se recorren en el orden del JSON.
  - Se usa la misma versión de Python (3.14.0). La documentación de `random` solo garantiza la reproducibilidad de `random()` entre versiones, no la de `randint`.
- **Pruebas automáticas:**
  - igualdad exacta secuencial ↔ p = 1 y 2, con lotes no divisibles (503 jornadas con lotes de 37);
  - probabilidades 0 y 1;
  - presencia y orden de los 36 sorteos (`GeneradorRegistrado`);
  - caso manual con un generador guionado (README);
  - detección de duplicados y faltantes (`ConsolidadorLotes`).
- **Medias:** se derivan de enteros idénticos. Se comparan con una tolerancia explícita de 1e-12, solo para cubrir el redondeo de punto flotante.

## 4. Tiempo, rendimiento, aceleramiento y eficiencia

Los datos oficiales provienen de la serie con la GUI y 3 repeticiones (`resultados/tabla_resumen.md`, `resultados/graficas/`).

| N | Modalidad | Promedio (s) | Mín.–Máx. (s) | Rendimiento (jornadas/s) | S | E |
|---:|---|---:|---:|---:|---:|---:|
| 10 000 | Secuencial | 0,401 | 0,339–0,437 | 24 961 | — | — |
| 10 000 | p = 1 | 0,452 | 0,440–0,465 | 22 108 | 0,886 | 0,886 |
| 10 000 | p = 2 | 0,332 | 0,313–0,368 | 30 129 | 1,207 | 0,604 |
| 100 000 | Secuencial | 4,387 | 4,352–4,405 | 22 796 | — | — |
| 100 000 | p = 1 | 3,062 | 2,998–3,113 | 32 663 | 1,433 | 1,433 |
| 100 000 | p = 2 | 1,824 | 1,796–1,846 | 54 829 | 2,405 | 1,203 |

**Lo que muestran los datos:**

- **Promedios frente a la GUI.** S y E se calculan con los **promedios** de las 3 repeticiones. El panel de comparación de la GUI muestra S para la *última* pareja de ejecuciones: en la captura final, 2,385. No es la métrica oficial.

- **Con N = 10 000** el paralelo apenas compensa: p = 1 es más lento que el secuencial (S < 1).
- **Con N = 100 000**, p = 2 es el modo más rápido: unas 2,4 veces el rendimiento secuencial medido con la GUI y 1,68 veces el de p = 1.
- **Pasar de p = 1 a p = 2** reduce el tiempo de 3,062 s a 1,824 s (×1,68, no ×2).
- **S > 1 con p = 1 y E > 1 con p = 2 no son aceleración superlineal de la simulación.** Reflejan que la línea base secuencial se midió dentro de la GUI y paga un costo que los trabajadores no pagan. Ver la evidencia (b) y (c).

**Mecanismos conocidos** (por el diseño y la documentación; no se midieron por separado):

- `spawn` arranca un intérprete nuevo por trabajador, que importa el paquete y deserializa la configuración.
- Cada mensaje de `Queue` se serializa con `pickle` y pasa por un hilo alimentador y una tubería.
- La consolidación y el despacho ocurren en el proceso principal, dentro de callbacks de `after()`.
- El cierre (centinelas, `join` y `close`/`join_thread`) queda dentro del tiempo medido.
- En modo secuencial, el cálculo comparte el hilo con el bucle gráfico: bloques de 40 ms separados por esperas de `after()`.

**Evidencia medida que acota esos costos:**

- **(a) Coordinación en el principal.** Según `diagnostico_gui.txt` (no oficial), en multiproceso con N = 100 000 el principal pasó **menos de 0,11 s** dentro de `avanzar()`: despachar, recibir, consolidar y cerrar. El resto del tiempo esperaba a los trabajadores. Con este diseño, consolidar no es el cuello de botella.
- **(b) Costo de la GUI en el secuencial.** En el mismo diagnóstico, el secuencial pasó **≈ 0,96–1,33 s fuera de `avanzar()`**, de 3,4–4,4 s en total. Son unas 61–76 esperas de ≈ 16 ms reales, aunque se pidieron 10 ms. Además, el propio cálculo dentro de `avanzar()` varió entre **2,45 y 3,06 s** para la misma simulación en dos ejecuciones consecutivas.
- **(c) Comparación con la terminal, sin GUI** (`referencia_terminal.txt`, no oficial, N = 100 000).

  | Modalidad | Terminal (s) | GUI, serie oficial (s) |
  |---|---:|---:|
  | Secuencial | 2,42–2,45 | 4,35–4,41 |
  | p = 1 | 2,93–2,96 | 3,00–3,11 |
  | p = 2 | 1,82–1,87 | 1,80–1,85 |

  - Los modos multiproceso cuestan casi lo mismo con y sin GUI, mientras que el secuencial se encarece con la GUI.
  - Por terminal, S sería 0,83 con p = 1 y 1,32 con p = 2 (E = 0,66). Es solo contexto: el enunciado pide medir con la GUI.
- **(d) Costo fijo del modo paralelo.** Por terminal, p = 1 tarda unos 0,5 s más que el secuencial con N = 100 000. Esa diferencia incluye crear el proceso, serializar, usar las colas, consultar el `Event` en cada jornada y cerrar, pero no se separó por componente. Con N = 10 000 ese costo pesa proporcionalmente más, lo que explica S < 1 con p = 1.
- **(e) El diseño de la coordinación pesa mucho.** La primera serie (reemplazada) se ejecutó con una ventana de 2 lotes en vuelo, y los lotes solo se reponían en el callback siguiente. Con N = 100 000, p = 1 tardó **16,8 s**. Al corregir el defecto (8 lotes en vuelo, reposición inmediata) bajó a ≈ 3,0 s. Durante el desarrollo, un diagnóstico de esa versión contó ≈ 1 022 llamadas a `avanzar()` para 1 000 lotes con p = 1, es decir, un lote por callback: el trabajador esperaba al bucle gráfico. Ese diagnóstico no se guardó; la evidencia conservada es la serie 1.
- **(f) Variabilidad entre series.** Las series 2 y 3 se ejecutaron con el mismo cálculo. Los tiempos multiproceso coincidieron (p = 1: 3,00 frente a 3,06 s; p = 2: 1,79 frente a 1,82 s), pero el secuencial con la GUI midió 3,07 frente a 4,39 s. Ver `resultados/series/LEEME.md`.

**Hipótesis no confirmadas:**

- El secuencial con la GUI puede verse afectado por la planificación de Windows sobre un proceso que alterna cálculo y espera en una CPU híbrida (núcleos P y E, i7-12700H). Durante el desarrollo se observaron ejecuciones hasta 2 veces más lentas con la ventana en segundo plano, pero el diagnóstico guardado no lo reprodujo.
- La fracción exacta de spawn, pickle y colas en el costo de (d) no se midió.
- **No se atribuyen porcentajes a cada componente.**

## 5. Cancelación, errores y cierre

**Cancelación.** Puede iniciarse con el botón, al cerrar la ventana o con *Detener serie*.

- El principal deja de despachar, activa el `Event` y envía un centinela por trabajador.
- Los trabajadores consultan el evento **entre jornadas** y mientras esperan tareas, cada 0,1 s.
- El lote en curso se devuelve con sus jornadas **completas**. El estado final es `cancelada`, con la cantidad real de jornadas.

**Evidencia de la cancelación:**

- `test_cancelacion_durante_la_ejecucion`: el resultado parcial coincide exactamente con recalcular esas jornadas.
- La captura `02_cancelada_resultado_parcial.png` y `registro.txt`: 301 800 jornadas, sin procesos hijos vivos.
- La serie de demostración detenida, con su fila `cancelada` registrada (`evidencias/serie_detenida_demostracion/`).

**Errores:**

- **Excepción en un trabajador:** se envía `ErrorTrabajador` con el tipo, el mensaje y la traza, y el proceso sale con exitcode 1. El principal activa el evento para detener al resto y marca la ejecución como `fallida`, mostrando el mensaje (`test_error_controlado_de_un_trabajador`).
- **Muerte sin mensajes:** se detecta con `is_alive()` y `exitcode` **después de vaciar la cola**, porque un proceso escribe sus mensajes en la tubería antes de terminar (`test_salida_inesperada_sin_mensaje`, exitcode 3).

**Decisiones que evitan bloqueos y resultados incompletos:**

- No se hace `join()` bloqueante antes de drenar: se usa `join(timeout=0)` en cada tick.
- El fin no se decide con `empty()` ni `qsize()`, sino con las confirmaciones `SalidaTrabajador`, `exitcode == 0` y la cobertura completa de jornadas en `ConsolidadorLotes`, que detecta lotes duplicados, desconocidos e incompletos y jornadas repetidas.
- Los trabajadores usan `get(timeout)`, así que nunca quedan bloqueados indefinidamente.
- **Cola de tareas:**
  - Tras una cancelación o un fallo se abandona con `cancel_join_thread()`, porque puede contener lotes que nadie leerá.
  - En una ejecución completa se espera su hilo con `join_thread()`, dentro del tiempo medido.
  - Nunca transporta resultados.
- `terminate()` solo se usa como último recurso, a los 30 s de haber pedido el cierre, y la ejecución se marca como fallida.
- Una ejecución cancelada o fallida nunca se muestra como completa: se marca *RESULTADO PARCIAL*, no se concluye sobre la meta y no se usa para el aceleramiento.

**Cierre con trabajadores activos.** La GUI cancela, muestra "cerrando…" y sigue respondiendo. Solo se destruye cuando todo está cerrado.

- *Evidencia:* `test_cierre_con_trabajadores_activos`, la captura `07_cerrando_con_trabajadores.png` y `registro.txt` (`exitcodes=[0, 0]`, sin hijos vivos).
- La serie oficial terminó con `tasklist` sin procesos `python.exe`.

## 6. Responsabilidades de las clases y alternativa considerada

**Separación de responsabilidades:**

| Responsabilidad | Componentes |
|---|---|
| Configuración | `CargadorConfiguracion`, `Configuracion`, `Ruta`, `Parada` |
| Simulación | `SimuladorJornada`, que es el único código de simulación y lo usan ambos modos y los trabajadores |
| Resultados | `Acumulador`, `ResultadoEjecucion`, `aceleramiento` |
| Coordinación | `EjecutorSecuencial`, `CoordinadorMultiproceso`, `ConsolidadorLotes`, `ejecutar_trabajador` |
| Presentación | `AplicacionGUI`, `terminal` |
| Experimentación | `SerieExperimental` y el paquete `analisis` |

El diagrama de clases y el de secuencia están en el README.

**Decisiones principales:**

- **Interfaz común.** `EjecutorSecuencial` y `CoordinadorMultiproceso` comparten `iniciar/avanzar/cancelar/terminada/resultado`, así la GUI y la serie experimental manejan ambos modos con el mismo código. `avanzar()` hace un trabajo acotado, por lo que encaja en `after()` sin congelar la ventana.
- **El trabajador es una función de módulo**, no una subclase de `Process` como en los ejemplos de la materia, porque `spawn` importa el destino por nombre. Recibe todo por argumentos: configuración, colas, evento y la clase de simulador (inyectable en las pruebas).
- **Mensajes `dataclass` explícitos**, uno por tipo, y acumuladores por lote, para no enviar un mensaje por jornada.

**Alternativa considerada: ejecutar el coordinador en un hilo dentro de la GUI**, con `get()` bloqueantes y notificando a Tk.

- Habría simplificado las esperas.
- Pero añade sincronización entre hilos para tocar widgets, que solo puede hacer el hilo principal.
- Y el enunciado pide consultar mediante temporización o eventos sin bloquear el bucle gráfico.

Se eligió una máquina de estados no bloqueante, que se avanza desde `after()`.

**Costo de esa decisión.** La cadencia del bucle gráfico entra en el rendimiento. Lo demostró el defecto de la primera serie (respuesta 4, (e)): con una ventana de despacho pequeña, los trabajadores quedaban ociosos entre callbacks. Se corrigió reponiendo los lotes en el mismo callback y ampliando la ventana a 8 lotes por trabajador.

---

## Material disponible para el informe

| Necesidad del informe | Archivo |
|---|---|
| Diagrama de clases y flujo de procesos y mensajes | `README.md`, secciones *Diseño* y *Flujo de procesos y mensajes* (Mermaid) |
| Entorno | `resultados/entorno.json` |
| Validaciones | `resultados/verificacion.md`, README (*Pruebas* y caso manual) |
| Tabla de tiempos e indicadores | `resultados/tabla_resumen.md`, `resultados/resumen.csv` |
| Gráficas | `resultados/graficas/tiempos.png` y `.svg`, `aceleramiento.png` y `.svg` |
| Capturas | `evidencias/capturas/*.png` (demostración) y `resultados/series/serie_20261216_161839/*.png` (serie oficial) |
| Mediciones individuales | `resultados/mediciones.csv` |
| Frecuencia de actualización de la GUI | README, *Frecuencia de actualización y bloques*; `entorno.json` → `politica_gui` |
