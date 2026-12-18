# Simulación de distribución urbana en Cuenca (Práctica 04)

Dos vehículos (V1 y V2) salen a las 08:00 y cada uno entrega a seis restaurantes. Las entregas deben terminar a las 12:00 (límite inclusivo). Se simulan miles de jornadas para estimar:

- el porcentaje de entregas puntuales;
- la frecuencia de jornadas completamente puntuales;
- el costo diario.

La meta del 95 % se evalúa sobre las **jornadas con las 12 entregas puntuales**, no sobre las entregas individuales.

## Entorno y dependencias

- **Aplicación y pruebas:** Python **3.14.0** y solo la biblioteca estándar, con **Tkinter (Tcl/Tk 8.6.15)**. No hay dependencias externas de ejecución.
- **Gráficas (opcional):** `matplotlib` 3.10.8 y sus dependencias, con las versiones fijadas en [`requirements-analisis.txt`](requirements-analisis.txt). La verificación y el resumen (`analisis.resumen`) no las necesitan.
- **Equipo de los experimentos:** Windows 11 (10.0.26300), Intel Core i7-12700H, 14 núcleos físicos y 20 lógicos, 16 GB de RAM. El método de inicio es `spawn`. El registro completo, generado automáticamente, está en [`resultados/entorno.json`](resultados/entorno.json).

## Instalación

```bash
git clone https://github.com/SMachadoP/simulacion-distribucion-multiprocessing.git
cd simulacion-distribucion-multiprocessing
python -m venv .venv
.venv\Scripts\activate                      # Linux/macOS: source .venv/bin/activate
pip install -r requirements-analisis.txt    # solo para regenerar las gráficas
```

En Linux puede requerirse el paquete del sistema `python3-tk`. Ejecuta todos los comandos desde la raíz del repositorio.

## Ejecución

### Interfaz gráfica

```bash
python -m distribucion.gui
python -m distribucion.gui --config otro_caso.json
```

- **Entradas:** jornadas (≥ 1), semilla (≥ 0), trabajadores (≥ 1), lote (≥ 1), probabilidad de incidente (0 a 1) y demora (minutos enteros, ≥ 0).
  - Los valores iniciales se leen del JSON.
  - En modo secuencial, el campo de trabajadores no aplica y no se valida.
- **Datos fijos:** las rutas, horarios, costos y rangos no se editan; siempre provienen del JSON.
- **Validación previa:** el JSON se vuelve a validar antes de cada ejecución.
- **Controles:** *Ejecutar secuencial*, *Ejecutar multiproceso* y *Cancelar*.
  - Durante el procesamiento se bloquean los parámetros y los botones de ejecución, así que no puede haber ejecuciones superpuestas.
- **Seguimiento:** estado, modo, trabajadores y lote; barra de progreso basada en las jornadas completadas; y lista de procesos con su **PID real**, los lotes procesados y su estado o `exitcode`.
- **Resultados:**
  - el reporte completo de la última ejecución;
  - la comparación del último resultado **completo** de cada modo, con S y E solo si las configuraciones son equivalentes;
  - las ejecuciones canceladas o fallidas se marcan como *RESULTADO PARCIAL* y no se usan para la meta ni para el aceleramiento.

### Terminal

```bash
python -m distribucion --dias 10000 --semilla 2026 --probabilidad 0.10 --demora 20
python -m distribucion --modo multiproceso --trabajadores 2 --lote 100 --dias 10000
```

| Opción | Significado | Valor predeterminado |
|---|---|---|
| `--config` | archivo JSON del caso | `caso_distribucion.json` |
| `--modo` | `secuencial` o `multiproceso` | `secuencial` |
| `--dias`, `--semilla` | jornadas y semilla base | del JSON |
| `--probabilidad`, `--demora` | probabilidad de incidente (0 a 1) y demora en minutos | del JSON |
| `--trabajadores`, `--lote` | procesos y jornadas por lote (solo multiproceso) | del JSON |

- Las opciones sustituyen valores solo en memoria; el JSON no se modifica.
- Códigos de salida: `0` si la ejecución está completa, `1` si quedó cancelada o fallida, `2` si la configuración es inválida.
- Los tiempos de la terminal son preliminares y **no** son los experimentos oficiales.

### Serie experimental oficial (18 mediciones con la GUI)

```bash
python -m distribucion.experimentos --capturas --cerrar-al-final
```

**Qué hace la serie:**

- Abre la **aplicación gráfica normal** y una ventana pequeña, *Serie experimental*, que indica qué ejecución de las 18 se está realizando.
- En cada medición escribe los parámetros en los campos de la GUI y **pulsa sus botones con `invoke()`**: es el mismo camino que un clic.
- El bucle gráfico (`mainloop`) sigue activo durante toda la serie.

**Cómo se ejecuta cada medición:**

- Hay una sola medición a la vez. La siguiente empieza 1 s después de que la anterior terminó, y solo si `multiprocessing.active_children()` está vacío.
- Parámetros fijos: JSON original, semilla 2026, lote 100, p = 0,10 y demora de 20 min.
- **Orden:** primero N = 10 000 y después N = 100 000. Dentro de cada tamaño, la repetición 1 ejecuta secuencial, p = 1 y p = 2; luego la repetición 2 y luego la 3. El secuencial se ejecuta 3 veces por tamaño. El orden queda guardado en `serie.json`.
- La ventana principal se mantiene **en primer plano** (`-topmost`), como la vería un usuario que mide. Ver [Limitaciones](#limitaciones-conocidas).

**Dónde quedan los datos:**

- Cada serie se guarda en `resultados/series/serie_<fecha>/`, con `mediciones.csv`, `serie.json`, `entorno.json` y las capturas.
- Si se completan las 18 mediciones, se publica en `resultados/mediciones.csv` y `resultados/entorno.json`.
- **No se sobrescribe en silencio:** si `resultados/mediciones.csv` ya existe, hace falta `--reemplazar`. La serie anterior sigue en su carpeta.

**Para detener la serie:** pulsa *Detener serie* o cierra cualquiera de las ventanas.

- La medición en curso se cancela y se registra con `estado = cancelada`.
- La serie queda `detenida` y no se publica nada.

### Regenerar tablas y gráficas

```bash
python -m analisis.resumen     # verifica mediciones.csv y genera resumen.csv, tabla_resumen.md, verificacion.md
python -m analisis.graficas    # genera resultados/graficas/*.png y *.svg desde resumen.csv (requiere matplotlib)
```

Si alguna verificación falla, `analisis.resumen` **no** genera el resumen.

### Evidencias adicionales

```bash
python -m analisis.capturas_gui     # capturas: en curso, cancelada, entrada inválida, serie detenida, cierre
python -m analisis.diagnostico_gui  # tiempo dentro y fuera de avanzar() con la GUI (diagnóstico)
```

## Estructura de resultados y evidencias

```
resultados/
  mediciones.csv        18 mediciones oficiales (1 fila por ejecución, precisión completa)
  entorno.json          entorno del equipo, versiones, spawn, hash del JSON, política de la GUI
  resumen.csv           por N y modalidad: t1..t3, promedio, mín., máx., desv. est., rendimiento, S, E
  tabla_resumen.md      las mismas tablas e indicadores empresariales en Markdown (generada)
  verificacion.md       resultado de las 126 comprobaciones (generada)
  graficas/             tiempos.png/.svg (promedio con mín.–máx.) y aceleramiento.png/.svg
  series/               todas las series ejecutadas, sin borrar ninguna; ver series/LEEME.md
evidencias/
  capturas/             7 capturas reales de la GUI y registro.txt
  serie_detenida_demostracion/   serie de prueba detenida (registro de una medición cancelada)
  diagnostico_gui.txt   tiempo dentro y fuera de avanzar() con la GUI (no oficial)
  referencia_terminal.txt        tiempos por terminal sin GUI (no oficial, solo contexto)
analisis/
  resumen.py, graficas.py, capturas_gui.py, diagnostico_gui.py
  base_para_informe.md  evidencia y respuestas a las 6 preguntas del enunciado
```

### Columnas de `mediciones.csv`

| Grupo | Columnas |
|---|---|
| Identificación | `serie_id`, `orden` (1–18, orden real de ejecución), `inicio_local` (fecha y hora con zona), `json_sha256`, `pids` |
| Configuración | `tamano` (N), `modo`, `trabajadores`, `tamano_lote`, `semilla`, `probabilidad`, `demora_min`, `repeticion`, `meta` |
| Resultado | `estado`, `jornadas_solicitadas`, `jornadas_completadas`, `segundos`, `detalle` |
| Acumuladores exactos | `entregas_puntuales`, `entregas_tardias`, `jornadas_puntuales`, `retraso_total_min`, `costo_total_usd` |
| Indicadores | `pct_entregas_puntuales`, `pct_jornadas_puntuales`, `retraso_promedio_min`, `costo_promedio_diario_usd`, `alcanza_meta` |
| Por ruta (V1, V2) | `<V>_entregas_puntuales`, `<V>_entregas_tardias`, `<V>_retraso_total_min`, `<V>_pct_puntuales` |

Convenciones:

- **`trabajadores = 0` en secuencial:** no hay procesos trabajadores.
- **`tamano_lote = 100` en secuencial:** es el valor configurado, pero no se usa.
- **Precisión:** los reales se guardan con `repr()`, que es la representación completa de un `float`.
- **`alcanza_meta`:** vale `si` o `no` solo en ejecuciones completas; en las demás queda vacío.

## Diseño

```mermaid
classDiagram
    direction LR
    class CargadorConfiguracion { +cargar(archivo) Configuracion }
    class Configuracion {
        +dias, semilla_base, trabajadores, tamano_lote
        +probabilidad_incidente, demora_incidente, rutas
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
    class ejecutar_trabajador { <<función destino de Process>> }
    class Mensajes { <<Tarea, FinTareas, ResultadoLote, ErrorTrabajador, SalidaTrabajador>> }
    class AplicacionGUI { +ejecutar(modo) +cancelar() +solicitar_cierre() +al_terminar +nota_tiempo }
    class SerieExperimental { +iniciar() +detener() }
    class Medicion { +orden +tamano +modo +trabajadores +repeticion }
    class terminal { <<módulo>> +main() +formatear_reporte() }
    class analisis { <<paquete>> resumen, graficas }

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
    ejecutar_trabajador ..> Mensajes : recibe y envía
    CoordinadorMultiproceso ..> ejecutar_trabajador : Process(target)
    CoordinadorMultiproceso *-- ConsolidadorLotes
    CoordinadorMultiproceso *-- InfoTrabajador
    ConsolidadorLotes *-- Acumulador
    CoordinadorMultiproceso ..> ResultadoEjecucion : devuelve
    ResultadoEjecucion --> Acumulador
    AplicacionGUI ..> EjecutorSecuencial
    AplicacionGUI ..> CoordinadorMultiproceso
    SerieExperimental --> AplicacionGUI : pulsa sus botones
    SerieExperimental *-- Medicion
    terminal ..> EjecutorSecuencial
    terminal ..> CoordinadorMultiproceso
    analisis ..> SerieExperimental : lee el CSV que genera
```

| Módulo / clase | Responsabilidad |
|---|---|
| `configuracion.py` · `CargadorConfiguracion`, `Configuracion`, `Ruta`, `Parada` | Leer y validar el JSON (tipos estrictos, valores finitos, horarios, continuidad de rutas, estructura 2 × 6). Contienen datos inmutables y serializables que se envían a los trabajadores. |
| `jornada.py` · `SimuladorJornada` | Simular **una** jornada con `random.Random(semilla_base + id_dia)`. Es la única lógica de simulación y la usan ambos modos. |
| `resultados.py` · `Acumulador`, `ResultadoEjecucion`, `aceleramiento()` | Conteos exactos, combinación de lotes, indicadores ("sin datos" con 0 jornadas), comparabilidad y cálculo de S y E. |
| `secuencial.py` · `EjecutorSecuencial` | Ejecutar en el proceso principal: todo de una vez (terminal) o por bloques de 40 ms (GUI). |
| `paralelo.py` · `ejecutar_trabajador`, `CoordinadorMultiproceso`, `ConsolidadorLotes` | Coordinación explícita: crear los procesos, despachar lotes, consolidar, detectar errores y cerrar. Los detalles están en las secciones siguientes. |
| `gui.py` · `AplicacionGUI` | Widgets, validación, seguimiento con `after()`, cancelación y cierre. Es el único componente que toca widgets. |
| `experimentos.py` · `SerieExperimental`, `Medicion` | Conducir la GUI durante la serie oficial, registrar el CSV y el entorno, y publicar los resultados sin sobrescribir. |
| `terminal.py` | Argumentos, reporte de texto compartido con la GUI y códigos de salida. |
| `analisis/` | Verificación, resumen, gráficas, capturas y diagnóstico. No forma parte de la aplicación. |

## Flujo de procesos y mensajes

```mermaid
sequenceDiagram
    participant G as Principal (GUI, after cada 10 ms)
    participant T as Queue tareas
    participant W as Trabajador i (Process spawn)
    participant R as Queue resultados
    G->>G: perf_counter() inicio; contexto spawn: 2 Queue, Event y p Process
    loop mientras haya lotes (ventana de 8 lotes en vuelo por trabajador)
        G->>T: Tarea(id_lote, inicio, fin)
        W->>T: get(timeout=0.1) y revisa el Event
        W->>W: simula las jornadas [inicio, fin) y revisa el Event entre jornadas
        W->>R: ResultadoLote(id, trabajador, pid, inicio, completadas, Acumulador)
        G->>R: get_nowait() (máx. 100 por callback); ConsolidadorLotes valida y combina
        G->>T: repone los lotes de inmediato
    end
    G->>T: FinTareas() x p (centinelas)
    W->>R: SalidaTrabajador(trabajador, pid, lotes)
    G->>W: join(timeout=0) en cada tick hasta que haya exitcode
    G->>G: drenaje final, close() y join_thread() de ambas colas; completitud; perf_counter() fin
    alt Cancelar (botón, cierre de ventana o Detener serie)
        G->>G: deja de despachar y llama a Event.set()
        G->>T: FinTareas() x p
        W->>R: ResultadoLote parcial (solo jornadas completas)
        W->>R: SalidaTrabajador
        G->>G: cancel_join_thread() en la cola de tareas (lotes sin leer); estado "cancelada"
    else Excepción en un trabajador
        W->>R: ErrorTrabajador(tipo, mensaje, traza) y exitcode 1
        G->>G: Event.set() para detener a los demás; estado "fallida" con el mensaje
    else Muerte sin mensajes
        G->>G: is_alive()==False y exitcode != 0 tras vaciar la cola; estado "fallida"
    end
```

**Mensajes:**

| Mensaje | Cola | Contenido |
|---|---|---|
| `Tarea` | tareas | `id_lote`, `inicio`, `fin`; el último lote puede tener menos jornadas |
| `FinTareas` | tareas | centinela, uno por trabajador |
| `ResultadoLote` | resultados | lote, trabajador, PID, jornadas completadas y `Acumulador` del lote |
| `ErrorTrabajador` | resultados | trabajador, PID, lote, `Tipo: mensaje` y traza |
| `SalidaTrabajador` | resultados | confirmación final con la cantidad de lotes procesados |

- **Serialización:** todos los mensajes son `dataclass` serializables con `pickle`. No se envían widgets ni generadores aleatorios.
- **Fin de una ejecución completa.** Nunca se decide con `empty()` ni `qsize()`. Deben cumplirse todas estas condiciones:
  1. cada trabajador envió `SalidaTrabajador` y su conteo de lotes coincide con los recibidos;
  2. todos los procesos tienen `exitcode == 0`;
  3. `ConsolidadorLotes` confirma que no hay jornadas faltantes, duplicadas ni lotes incompletos.

## Cancelación, errores y cierre

- **Cancelar:**
  - deja de despachar, activa el `Event` y envía los centinelas;
  - los trabajadores revisan el evento entre jornadas y mientras esperan tareas, cada 0,1 s;
  - las jornadas **completas** del lote en curso se devuelven y se consolidan;
  - el estado final es `cancelada`, con la cantidad real de jornadas completadas.
- **Error o muerte de un trabajador:** la ejecución queda `fallida` con un mensaje comprensible, y se detiene a los demás trabajadores. Nunca se muestra como completa.
- **Cierre de procesos y colas:** `join(timeout=0)` en cada tick, siempre **después** de drenar los resultados; nunca un `join()` bloqueante. Después, `Process.close()` y el cierre de las colas:
  - **Ejecución completa:** `close()` + `join_thread()` en **ambas** colas. Esa espera queda dentro del tiempo medido.
  - **Ejecución cancelada o fallida:** la cola de tareas puede conservar lotes o centinelas que ya nadie leerá. Se usa `cancel_join_thread()` para no bloquear en su hilo alimentador. Esa cola nunca lleva resultados, así que no se pierden jornadas.
- **`terminate()`:** solo como último recurso, si un trabajador no responde en 30 s **después** de pedirle terminar. El plazo empieza al cancelar o fallar, o cuando todos confirmaron su salida, así que una simulación larga nunca se considera fallida por su duración.
- **Cerrar la ventana con trabajadores activos:** la GUI cancela, muestra "cerrando…" y sigue respondiendo. Solo se destruye cuando los procesos terminaron y las colas están cerradas.

## Frecuencia de actualización y bloques

| Parámetro | Valor | Dónde |
|---|---|---|
| Intervalo solicitado a `after()` (ambos modos) | 10 ms; en Windows se midió ≈ 16 ms reales (ver `evidencias/diagnostico_gui.txt`) | `gui.INTERVALO_MS` |
| Refresco de los widgets de progreso | como máximo cada 100 ms | `gui.REFRESCO_S` |
| Bloque secuencial por callback | hasta 40 ms de cálculo; el reloj se consulta cada 50 jornadas | `secuencial.PRESUPUESTO_BLOQUE_S` |
| Mensajes leídos por callback (multiproceso) | hasta 100 | `CoordinadorMultiproceso.avanzar` |
| Lotes en vuelo por trabajador | 8; se reponen en el mismo callback en que llegan los resultados | `paralelo.LOTES_EN_VUELO_POR_TRABAJADOR` |
| Espera de un trabajador por tarea | 0,1 s antes de revisar el evento | `paralelo.ESPERA_TAREA_S` |
| Pausa entre mediciones de la serie | 1 s, fuera del tiempo medido | `experimentos.PAUSA_ENTRE_MEDICIONES_MS` |

El progreso avanza por lotes consolidados.

## Medición del tiempo

- Se usa `time.perf_counter()`.
- **Multiproceso:** se inicia antes de crear colas, evento y procesos y de planificar y despachar. Se detiene después de consolidar, hacer `join` de todos los procesos y cerrar ambas colas.
- **Secuencial:** incluye la preparación, el cálculo y la consolidación.
- **Excluido:** la carga del JSON, la escritura del CSV, las capturas, las gráficas y la presentación final.
- Las esperas reales del bucle gráfico **quedan dentro** del tiempo y no se restan.

## Resultados experimentales oficiales

Serie `serie_20261216_161839`, medida con la GUI. Las tablas completas, generadas desde el CSV, están en [`resultados/tabla_resumen.md`](resultados/tabla_resumen.md). Las gráficas están en `resultados/graficas/`.

- **Indicadores empresariales:** son idénticos en las 9 ejecuciones de cada N. Con N = 100 000:
  - 98,67 % de entregas puntuales;
  - **84,84 % de jornadas completamente puntuales: no alcanza la meta del 95 %**;
  - costo promedio de USD 122,39 por día;
  - V2 concentra las tardías (11 041 frente a 4 915 de V1).
- **Tiempos:** no se asume que el paralelo sea más rápido.
  - Con N = 10 000, p = 1 es más lento que el secuencial.
  - Con N = 100 000, p = 2 es el más rápido.
  - El secuencial dentro de la GUI paga un costo propio, por lo que S y E deben leerse junto con `analisis/base_para_informe.md`, pregunta 4.
  
## Pruebas

```bash
python -m unittest discover -v
```

Son **85 pruebas** con procesos y ventanas Tk reales. Las esperas usan condiciones con un límite de tiempo, de modo que una prueba bloqueada falla en vez de colgarse. Las pruebas de procesos verifican al final que `multiprocessing.active_children()` esté vacío.

| Archivo | Qué comprueba |
|---|---|
| `test_jornada.py` | caso manual (tabla siguiente), entrega a las 12:00 y después, reinicio del reloj, probabilidades 0 y 1, 36 sorteos en orden, reproducibilidad, independencia del orden |
| `test_configuracion.py` | carga válida, archivo ausente, JSON mal formado, NaN, 31 configuraciones inválidas |
| `test_secuencial.py` | 23 jornadas = 276 entregas, consistencia global y por ruta, "sin datos", terminal |
| `test_paralelo.py` | ver la lista siguiente |
| `test_gui.py` | validación de entradas, valores del JSON, bloqueo de controles, comparación y PID visibles, cancelación y nueva ejecución, ejecución superpuesta ignorada, cierre con trabajadores activos |
| `test_experimentos.py` | plan oficial de 18, serie de prueba completa sobre la GUI, detención durante una medición, publicación sin sobrescribir |
| `test_analisis.py` | la verificación detecta registros faltantes o repetidos, ejecuciones incompletas, configuración o JSON distintos y acumuladores distintos; cálculo de S y E |

`test_paralelo.py` comprueba:

- equivalencia secuencial ↔ p = 1 y 2, con enteros idénticos y medias con tolerancia de 1e-12;
- el caso original de 10 000 jornadas contra la referencia;
- probabilidades 0 y 1;
- 23 jornadas con lotes de 10 y un lote mayor que N;
- PID y `exitcode`;
- ejecuciones consecutivas;
- cancelación, donde las jornadas recuperadas coinciden con recalcularlas;
- error controlado y muerte inesperada;
- detección de duplicados y faltantes.

### Caso manual (valores controlados)

`tests/test_jornada.py::CasoManualTest` inyecta un generador guionado que devuelve valores fijos y **falla si cambia el orden o los argumentos de los sorteos**. Parámetros: salida 480 min (08:00), límite 720 (12:00), descarga 10–20, p = 0,10, demora 20.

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
2. Pulsa *Ejecutar secuencial* y luego *Ejecutar multiproceso*. Debes ver los parámetros bloqueados, dos PID "activo" que pasan a "terminó (exitcode 0)", y en la comparación S, E y "Acumuladores enteros idénticos: sí".
3. Escribe 3000000 en Jornadas, pulsa *Ejecutar multiproceso* y luego *Cancelar*. El estado debe pasar a "cancelada", el reporte se marca *RESULTADO PARCIAL* y la comparación excluye esa ejecución.
4. Vuelve a lanzarla y cierra la ventana con la X. Debe aparecer "cerrando…" y la ventana se cierra sola. Comprueba con `tasklist /FI "IMAGENAME eq python.exe"` que no quedan procesos.
5. Escribe `abc` en Jornadas o `1.5` en Probabilidad: aparece un mensaje en rojo y no se inicia nada.

## Limitaciones conocidas

- **Variabilidad del secuencial con GUI:**
  - El cálculo secuencial comparte el proceso con el bucle gráfico. Entre bloques de 40 ms hay esperas de `after()` de unos 16 ms reales en Windows.
  - En el diagnóstico, la misma simulación pasó de 2,45 s a 3,06 s de cálculo entre dos ejecuciones consecutivas.
  - Entre las series 2 y 3, el secuencial de N = 100 000 midió 3,07 s y 4,39 s; los modos multiproceso apenas cambiaron.
  - S y E dependen de esa línea base y no deben interpretarse como aceleración "pura" de la simulación.
- **Primer plano:** durante el desarrollo se observó que la GUI en segundo plano llegó a tardar el doble. Ese efecto no se reprodujo en `evidencias/diagnostico_gui.txt`, así que la causa (planificación de energía de Windows en una CPU híbrida) es una **hipótesis no confirmada**. Por eso la serie mantiene la ventana al frente.
- **Plataforma:** las capturas automáticas (`analisis.capturas_gui`, `--capturas`) solo funcionan en Windows, mediante PowerShell. En otros sistemas, la serie y el análisis funcionan sin capturas.
- **Alcance de la prueba de la GUI:** las pruebas automáticas usan `invoke()` y no un clic físico. El usuario verificó los botones manualmente.
- **Primera serie defectuosa:** la primera serie se ejecutó con un defecto de coordinación, que ya está corregido y descrito en `resultados/series/LEEME.md`. Se conserva, marcada como reemplazada.
