# Simulación de distribución urbana en Cuenca (Práctica 04)

> **Estado: HITO 2 de 3.** La simulación secuencial y el multiproceso explícito (`Process`, dos `Queue`, `Event`, `spawn`) están implementados y probados, junto con la interfaz gráfica Tkinter.
> Faltan los 18 experimentos oficiales, el CSV, las gráficas y el informe (hito 3).

Dos vehículos (V1 y V2) salen a las 08:00 y cada uno entrega a seis restaurantes. Las entregas deben terminar a las 12:00 (límite inclusivo). Se simulan miles de jornadas para estimar:

- el porcentaje de entregas puntuales;
- la frecuencia de jornadas completamente puntuales;
- el costo diario.

La meta del 95 % se evalúa sobre las **jornadas con las 12 entregas puntuales**, no sobre las entregas individuales.

## Entorno

- **Python 3.14.0**, que es la versión usada para desarrollar y probar.
- Solo biblioteca estándar, incluida la interfaz gráfica: **Tkinter 8.6**, que viene con Python. **No hay dependencias externas.**
- Windows 11. El método de inicio de procesos es `spawn`, fijado explícitamente con `multiprocessing.get_context("spawn")`.

## Instalación

```bash
git clone <url-del-repositorio>
cd simulacion-distribucion-multiprocessing
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
```

No hay `pip install` que ejecutar. En Linux puede requerirse el paquete del sistema `python3-tk`.

## Ejecución

Ejecuta todos los comandos desde la raíz del repositorio.

### Interfaz gráfica

```bash
python -m distribucion.gui
python -m distribucion.gui --config otro_caso.json   # JSON alternativo
```

- **Entradas:** jornadas (≥ 1), semilla (≥ 0), trabajadores (≥ 1), lote (≥ 1), probabilidad de incidente (0 a 1) y demora (minutos enteros, ≥ 0). Los valores iniciales se leen del JSON. En modo secuencial, el campo de trabajadores no aplica y no se valida.
- **Datos fijos:** las rutas, horarios, costos y rangos no se editan; siempre provienen del JSON.
- **Validación previa:** el JSON se vuelve a cargar y validar antes de cada ejecución. Si el archivo falta o es inválido, se muestra un mensaje y la ejecución no se inicia.
- **Controles:** *Ejecutar secuencial*, *Ejecutar multiproceso* y *Cancelar*. Durante el procesamiento se bloquean los parámetros y los botones de ejecución, así que no puede haber ejecuciones superpuestas.
- **Seguimiento:** estado, modo, trabajadores y lote, barra de progreso con las jornadas completadas, y la lista de procesos con su **PID real**, los lotes procesados y su estado o `exitcode`.
- **Resultados:** se muestra el reporte completo de la última ejecución. Para comparar tiempos se conserva el **último resultado completo** de cada modo.

### Terminal

```bash
python -m distribucion --dias 10000 --semilla 2026 --probabilidad 0.10 --demora 20
python -m distribucion --modo multiproceso --trabajadores 2 --lote 100 --dias 10000
```

| Opción | Significado | Valor predeterminado |
|---|---|---|
| `--config` | archivo JSON del caso | `caso_distribucion.json` |
| `--modo` | `secuencial` o `multiproceso` | `secuencial` |
| `--dias` | cantidad de jornadas | del JSON |
| `--semilla` | semilla base | del JSON |
| `--probabilidad` | probabilidad de incidente por tramo (0 a 1) | del JSON |
| `--demora` | demora por incidente (minutos enteros) | del JSON |
| `--trabajadores` | procesos trabajadores (solo multiproceso) | del JSON |
| `--lote` | jornadas por lote (solo multiproceso) | del JSON |

Las opciones sustituyen valores **solo en memoria**; el JSON no se modifica.

Códigos de salida: `0` si la ejecución está completa, `1` si quedó cancelada o fallida, `2` si la configuración es inválida. En multiproceso, Ctrl+C cancela de forma cooperativa.

## Diseño

```mermaid
classDiagram
    class CargadorConfiguracion {
        +cargar(archivo) Configuracion
    }
    class Configuracion {
        +dias, semilla_base, trabajadores, tamano_lote
        +probabilidad_incidente, demora_incidente
        +rutas
        +con_parametros(...) Configuracion
    }
    class Ruta { +vehiculo_id }
    class Parada { +cliente_id, origen_id, viaje_min, viaje_max }
    class SimuladorJornada { +simular(id_dia, rng) ResultadoJornada }
    class ResultadoJornada { +costo +todas_puntuales }
    class ResultadoRuta { +horas_fin +retrasos }
    class Acumulador { +agregar(jornada) +combinar(otro) +alcanza_meta(meta) }
    class AcumuladorRuta
    class ResultadoEjecucion { +estado +segundos +completa +es_comparable_con(otro) }
    class EjecutorSecuencial { +iniciar() +avanzar() +cancelar() +ejecutar() }
    class CoordinadorMultiproceso { +iniciar() +avanzar() +cancelar() +ejecutar() }
    class ConsolidadorLotes { +registrar_despacho() +registrar_resultado() +problemas_de_completitud() }
    class InfoTrabajador { +pid +lotes +exitcode }
    class ejecutar_trabajador { <<función de proceso>> }
    class Mensajes { <<Tarea, FinTareas, ResultadoLote, ErrorTrabajador, SalidaTrabajador>> }
    class AplicacionGUI { +ejecutar(modo) +cancelar() +solicitar_cierre() }
    class terminal { +main() +formatear_reporte() }

    CargadorConfiguracion ..> Configuracion : crea
    Configuracion "1" *-- "2" Ruta
    Ruta "1" *-- "6" Parada
    SimuladorJornada --> Configuracion
    SimuladorJornada ..> ResultadoJornada : produce
    ResultadoJornada *-- ResultadoRuta
    Acumulador *-- AcumuladorRuta
    EjecutorSecuencial --> SimuladorJornada
    EjecutorSecuencial ..> ResultadoEjecucion : devuelve
    ejecutar_trabajador --> SimuladorJornada : reutiliza
    ejecutar_trabajador ..> Mensajes : envía/recibe
    CoordinadorMultiproceso ..> ejecutar_trabajador : Process(target)
    CoordinadorMultiproceso *-- ConsolidadorLotes
    CoordinadorMultiproceso *-- InfoTrabajador
    ConsolidadorLotes *-- Acumulador
    CoordinadorMultiproceso ..> ResultadoEjecucion : devuelve
    ResultadoEjecucion --> Acumulador
    AplicacionGUI ..> EjecutorSecuencial
    AplicacionGUI ..> CoordinadorMultiproceso
    terminal ..> EjecutorSecuencial
    terminal ..> CoordinadorMultiproceso
```

| Módulo / clase | Responsabilidad |
|---|---|
| `configuracion.py` · `CargadorConfiguracion` | Lee y valida el JSON. Rechaza archivo ausente, JSON mal formado, valores no finitos, claves faltantes o desconocidas, y una estructura distinta de la del caso (2 vehículos × 6 paradas). |
| `Configuracion`, `Ruta`, `Parada` | Datos inmutables, validados y serializables, por lo que se envían tal cual a los trabajadores. Horas en minutos desde la medianoche. `con_parametros` crea una copia validada con los valores de la GUI o la terminal. |
| `jornada.py` · `SimuladorJornada` | Simula **una** jornada con `random.Random(semilla_base + id_dia)` o con un generador inyectado. Es la única lógica de simulación y la usan los dos modos. |
| `resultados.py` · `Acumulador`, `AcumuladorRuta` | Conteos y sumas enteros exactos. `combinar` suma los acumuladores de los lotes. Las medias devuelven `None` ("sin datos") cuando no hay observaciones. |
| `ResultadoEjecucion`, `aceleramiento()` | Resultado inmutable de una ejecución: estado, tiempo y PID. Decide si dos ejecuciones son comparables y calcula S y E solo con ejecuciones completas y equivalentes. |
| `secuencial.py` · `EjecutorSecuencial` | Ejecución en el proceso principal, sin procesos ni hilos. `ejecutar()` lo hace todo de una vez (terminal); `avanzar()` procesa un bloque con presupuesto de tiempo (GUI). |
| `paralelo.py` · `ejecutar_trabajador` | Función de módulo que sirve de destino de cada `Process`. Con `spawn`, el proceso hijo la importa por nombre. Recibe lotes, consulta el `Event` entre jornadas y devuelve un acumulador por lote. |
| `CoordinadorMultiproceso` | Crea el contexto `spawn`, las dos colas, el evento y los procesos. Reparte lotes, recibe y consolida resultados, detecta fallos y cierra procesos y colas. No bloquea: `avanzar()` hace un trabajo acotado. |
| `ConsolidadorLotes` | Valida cada lote (identificador conocido, sin duplicados, rango y cantidades coherentes) con un mapa de bits por jornada, y comprueba al final que no falten jornadas ni lotes. |
| `gui.py` · `AplicacionGUI`, `interpretar_parametros` | Widgets, validación de entradas, seguimiento con `after()`, cancelación, cierre y comparación. Es el único componente que toca widgets y solo se ejecuta en el proceso principal. |
| `terminal.py` | Argumentos, reporte de texto (compartido con la GUI) y códigos de salida. |

Decisiones principales:

- **Una sola interfaz de ejecución.** El ejecutor secuencial y el coordinador exponen `iniciar/avanzar/cancelar/terminada/resultado`, así la GUI maneja ambos modos igual. Como alternativa se consideró ejecutar el coordinador en un hilo de la GUI, pero se descartó: añade sincronización entre hilos y el enunciado pide temporización con `after()`.
- **Solo procesos explícitos.** No se usa `Pool`, `ProcessPoolExecutor`, `threading` para los trabajadores, `Lock`, `Barrier`, `Semaphore` ni memoria compartida. Los ejemplos de la materia y de la documentación que usan `Pool`, `queue.empty()`, `sleep()` o `terminate()` no se siguieron.

## Flujo de procesos y mensajes

```mermaid
sequenceDiagram
    participant P as Principal (GUI/terminal)
    participant T as Queue de tareas
    participant W as Trabajador i (Process spawn)
    participant R as Queue de resultados
    P->>P: perf_counter() inicio, crea Queue x2, Event y Process
    loop ventana de 2 lotes por trabajador
        P->>T: Tarea(id_lote, inicio, fin)
    end
    W->>T: get(timeout=0.1) y revisa el Event
    W->>W: simula las jornadas [inicio, fin) y revisa el Event entre jornadas
    W->>R: ResultadoLote(id_lote, trabajador, pid, inicio, completadas, Acumulador)
    P->>R: get_nowait() acotado en cada after()
    P->>P: ConsolidadorLotes valida y combina
    P->>T: FinTareas() x N trabajadores (centinelas)
    W->>R: SalidaTrabajador(trabajador, pid, lotes_procesados)
    P->>W: join(timeout=0) en cada tick hasta tener exitcode
    P->>P: drena, cierra colas, comprueba completitud y perf_counter() fin
```

| Mensaje | Cola | Contenido |
|---|---|---|
| `Tarea` | tareas | `id_lote`, `inicio`, `fin` (el último lote puede tener menos jornadas) |
| `FinTareas` | tareas | centinela, uno por trabajador |
| `ResultadoLote` | resultados | lote, trabajador, PID, jornadas completadas y `Acumulador` del lote |
| `ErrorTrabajador` | resultados | trabajador, PID, lote, `Tipo: mensaje` y traza |
| `SalidaTrabajador` | resultados | confirmación de salida con la cantidad de lotes procesados |

Todos los mensajes son `dataclass` serializables con `pickle`. No se envían widgets ni generadores aleatorios: cada trabajador crea `random.Random(semilla_base + id_dia)` por jornada. La semilla depende de la jornada, no del PID ni del lote, así que el resultado no cambia con el reparto.

**Fin de una ejecución.** Nunca se decide con `empty()` ni `qsize()`. Para declarar una ejecución **completada** deben cumplirse todas estas condiciones:

1. cada trabajador envió `SalidaTrabajador` y el número de lotes que informa coincide con los recibidos;
2. todos los procesos tienen `exitcode == 0`;
3. el consolidador confirma que se recibieron todas las jornadas y lotes, sin duplicados ni lotes incompletos.

Que los procesos hayan dejado de estar vivos no basta.

## Cancelación, errores y cierre

- **Cancelar:**
  - el principal deja de despachar, activa el `Event` y envía los centinelas;
  - los trabajadores revisan el evento entre jornadas y mientras esperan tareas (`get(timeout=0.1)`), así que nunca quedan bloqueados;
  - el lote en curso se devuelve con las jornadas **completas** que alcanzó a calcular, y esas jornadas se consolidan;
  - el estado final es `cancelada`, con la cantidad realmente completada.
- **Error en un trabajador:**
  - el trabajador envía `ErrorTrabajador` y sale con `exitcode 1`;
  - el principal activa el evento para detener a los demás y marca la ejecución como `fallida`, mostrando el mensaje.
- **Salida inesperada** (un proceso muere sin mensajes):
  - se detecta con `is_alive()` y `exitcode`, pero solo después de vaciar la cola, porque un proceso escribe sus mensajes en la tubería antes de terminar;
  - la ejecución queda `fallida`.
- **Una ejecución fallida o cancelada nunca se muestra como completa:**
  - el reporte la marca como *RESULTADO PARCIAL*;
  - la meta aparece como "no se concluye";
  - no se usa para calcular el aceleramiento.
- **Cierre de procesos y colas:**
  - `join(timeout=0)` en cada tick, siempre después de drenar resultados, nunca un `join()` bloqueante;
  - después, un drenaje final y `Process.close()`;
  - la cola de resultados se cierra con `close()` + `join_thread()`;
  - en la cola de tareas se usa `cancel_join_thread()` antes de `close()`. Tras una cancelación puede contener lotes o centinelas que ya nadie leerá, y esperar a su hilo alimentador podría bloquear; los resultados no corren riesgo porque esa cola solo lleva tareas.
- **`terminate()`** no se usa para cancelar. Queda únicamente como último recurso si un trabajador no responde en 30 s (`LIMITE_CIERRE_S`), y en ese caso la ejecución se marca como fallida.
- **Cerrar la ventana durante una ejecución:**
  - la GUI cancela y muestra "cerrando…";
  - mientras tanto sigue respondiendo y coordinando la salida;
  - solo destruye la ventana cuando todos los trabajadores terminaron y las colas están cerradas.
- **Ejecuciones nuevas:** cada ejecución crea sus propias colas, evento y procesos, así que no quedan mensajes de ejecuciones anteriores.

## Frecuencia de actualización

| Parámetro | Valor | Dónde |
|---|---|---|
| Intervalo de `after()` (ambos modos) | 10 ms | `gui.INTERVALO_MS` |
| Refresco de widgets de progreso | como máximo cada 100 ms | `gui.REFRESCO_S` |
| Bloque secuencial por callback | hasta 40 ms de cálculo; el reloj se consulta cada 50 jornadas | `secuencial.PRESUPUESTO_BLOQUE_S` |
| Mensajes leídos por callback (multiproceso) | hasta 100 | `CoordinadorMultiproceso.avanzar(max_mensajes)` |
| Lotes en vuelo | 2 por trabajador | `paralelo.LOTES_EN_VUELO_POR_TRABAJADOR` |
| Espera de un trabajador por tarea | 0,1 s antes de revisar el evento | `paralelo.ESPERA_TAREA_S` |

El progreso se basa en jornadas consolidadas, es decir, avanza por lotes completos.

## Medición del tiempo (límites)

- Se usa `time.perf_counter()`.
- **Multiproceso:** se inicia antes de crear colas, evento y procesos y de planificar y despachar lotes. Se detiene después de consolidar, hacer `join` de todos los procesos y cerrar las colas.
- **Secuencial:** incluye la preparación, el cálculo y la consolidación.
- Se excluyen la carga del JSON y la presentación final.
- **En la GUI**, el tiempo incluye las pausas de `after()` entre callbacks y el refresco de widgets. Es el mismo criterio para ambos modos, pero hace que la GUI sea más lenta que la terminal.
- Con pocos datos, crear procesos `spawn` (un intérprete nuevo por trabajador) puede costar más que el cálculo, así que **no se asume que el paralelo sea más rápido**.
- Los tiempos de este hito son **verificaciones de funcionamiento**, no los 18 experimentos oficiales (hito 3).

## Pruebas

```bash
python -m unittest discover -v
```

Son 70 pruebas con procesos y ventanas Tk reales. Las esperas usan condiciones con un límite de tiempo (60 s), de modo que una prueba bloqueada falla en vez de colgarse. Cada prueba de procesos verifica al final que `multiprocessing.active_children()` esté vacío.

| Archivo | Qué comprueba |
|---|---|
| `test_jornada.py` | caso manual, entrega a las 12:00 y después, reinicio del reloj, probabilidades 0 y 1, orden de los 36 sorteos, reproducibilidad, independencia del orden |
| `test_configuracion.py` | carga válida, archivo ausente, JSON mal formado, NaN y 31 configuraciones inválidas |
| `test_secuencial.py` | 23 jornadas = 276 entregas, consistencia global y por ruta, indicadores "sin datos", terminal |
| `test_paralelo.py` | ver la lista siguiente |
| `test_gui.py` | ver la lista siguiente |

`test_paralelo.py` comprueba:

- equivalencia secuencial ↔ 1 y 2 trabajadores, con enteros idénticos y medias con tolerancia de 1e-12;
- el caso original de 10 000 jornadas contra la referencia del hito 1;
- probabilidades 0 y 1;
- 23 jornadas con lotes de 10 (lotes 10 + 10 + 3) y un lote mayor que la cantidad de jornadas;
- PID reales y `exitcode 0`;
- ejecuciones consecutivas;
- cancelación, donde las jornadas recuperadas coinciden con recalcularlas;
- error controlado y salida inesperada;
- detección de duplicados, faltantes, lotes desconocidos e inconsistencias;
- comparabilidad y aceleramiento.

`test_gui.py` comprueba:

- validación de entradas;
- valores iniciales tomados del JSON;
- bloqueo de controles durante la ejecución;
- secuencial seguido de multiproceso, con la comparación de tiempos;
- PID visibles en la lista de procesos;
- cancelación y nueva ejecución;
- ejecución superpuesta ignorada;
- cancelación secuencial;
- cierre de la ventana con trabajadores activos.

Comprobación con el JSON original (10 000 jornadas, semilla 2026, lote 100, probabilidad 0,10, demora 20): el modo secuencial y el multiproceso con 1 y 2 trabajadores producen los mismos valores.

| Indicador | Valor |
|---|---|
| Entregas puntuales / tardías | 118 416 / 1 584 |
| Jornadas completamente puntuales | 8 500 |
| Retraso acumulado | 17 842 min |
| Costo acumulado | USD 1 223 760 |
| Entregas tardías por ruta | V1 478, V2 1 106 |

### Caso manual (valores controlados)

`tests/test_jornada.py::CasoManualTest` inyecta un generador guionado (`GeneradorGuionado`). Este generador devuelve valores preestablecidos y **falla si cambia el orden o los argumentos de los sorteos**. Parámetros: salida 480 min (08:00), límite 720 (12:00), descarga 10–20, p = 0,10, demora 20.

| Parada | viaje | random | descarga | cálculo | fin | retraso |
|---|---|---|---|---|---|---|
| V1 R01 | 100 | 0,50 | 20 | 480+100+20 | 600 (10:00) | 0 |
| V1 R02 | 80 | 0,05 (incidente) | 20 | 600+80+20+20 | **720 (12:00)** | 0 (puntual) |
| V1 R03 | 15 | 0,90 | 10 | 720+15+10 | 745 (12:25) | 25 |
| V1 R04 | 10 | 0,99 | 10 | 745+10+10 | 765 (12:45) | 45 (la ruta continúa) |
| V2 R05 | 30 | 0,50 | 12 | 480+30+12 | 522 (08:42) | 0 (reloj reiniciado) |

Totales esperados: 3 puntuales, 2 tardías, retraso de 70 min y costo de 2×60 + 2×15 = **150 USD**.

### Procedimiento manual de la GUI

1. Ejecuta `python -m distribucion.gui`. Los campos deben mostrar 10000, 2026, 2, 100, 0.1 y 20.
2. Pulsa *Ejecutar secuencial* y luego *Ejecutar multiproceso*.
   - Durante cada ejecución, los campos y los botones de ejecución deben verse deshabilitados.
   - En multiproceso, la lista *Procesos* muestra dos PID distintos y "activo", y al final "terminó (exitcode 0)".
   - El reporte multiproceso debe coincidir con la tabla de referencia.
   - La comparación muestra S y E, y la línea "Acumuladores enteros idénticos: sí".
3. Escribe 3000000 en Jornadas, pulsa *Ejecutar multiproceso* y, tras unos segundos, pulsa *Cancelar*.
   - El estado debe pasar a "cancelada".
   - El reporte se marca como *RESULTADO PARCIAL* y la meta como "no se concluye".
   - La comparación excluye la ejecución cancelada.
4. Vuelve a lanzar la ejecución de 3 000 000 de jornadas y cierra la ventana con la X mientras se procesa.
   - El estado pasa a "cerrando…" y la ventana se cierra sola en pocos segundos.
   - Luego verifica en el Administrador de tareas, o con `tasklist /FI "IMAGENAME eq python.exe"`, que no quedan procesos de los trabajadores.
5. Escribe `abc` en Jornadas o `1.5` en Probabilidad y pulsa ejecutar. Aparece un mensaje en rojo y no se inicia nada.

## Pendientes (hito 3)

- Ejecutar los 18 experimentos oficiales con la GUI: 10 000 y 100 000 jornadas × (secuencial, 1 trabajador, 2 trabajadores) × 3 repeticiones, con semilla 2026, lote 100, p = 0,10, demora 20 y el JSON original.
- Guardar el CSV de mediciones individuales: tamaño, modo, trabajadores, lote, semilla, probabilidad, demora, repetición, jornadas completadas, segundos, estado e indicadores.
- Calcular promedio, mínimo y máximo; rendimiento N/t; aceleramiento S = Ts/Tp; eficiencia E = S/p.
- Registrar el entorno: SO, CPU, núcleos físicos y lógicos, RAM, versiones de Python y Tk, y método de inicio.
- Generar las gráficas de tiempos, tomar capturas de la GUI y redactar el informe técnico en PDF con el análisis requerido.
