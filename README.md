# Simulación de distribución urbana en Cuenca (Práctica 04)

> **Estado: HITO 1 de 3** — modelo orientado a objetos y simulación **secuencial** validada por terminal.
> Aún no hay multiproceso ni GUI.

Dos vehículos (V1 y V2) salen a las 08:00 y entregan a seis restaurantes cada uno; las entregas deben terminar a las 12:00 (inclusive). Se simulan miles de jornadas para estimar el porcentaje de entregas puntuales, la frecuencia de jornadas completamente puntuales y el costo diario. La meta del 95 % se evalúa sobre **jornadas con las 12 entregas puntuales**, no sobre entregas individuales.

## Entorno

- Python **3.14.0** (el usado para desarrollar y probar). Solo biblioteca estándar: **no hay dependencias externas**.
- Windows 11; los comandos son equivalentes en otros sistemas.

## Instalación

```bash
git clone <url-del-repositorio>
cd simulacion-distribucion-multiprocessing
python -m venv .venv
.venv\Scripts\activate        # Linux/macOS: source .venv/bin/activate
```

No hay `pip install` que ejecutar.

## Ejecución

Desde la raíz del repositorio:

```bash
python -m distribucion --dias 10000 --semilla 2026 --probabilidad 0.10 --demora 20
```

Opciones (todas opcionales; sustituyen valores **solo en memoria**, el JSON no se modifica):

| Opción | Significado | Valor predeterminado |
|---|---|---|
| `--config` | archivo JSON del caso | `caso_distribucion.json` |
| `--dias` | cantidad de jornadas | del JSON |
| `--semilla` | semilla base | del JSON |
| `--probabilidad` | probabilidad de incidente por tramo (0 a 1) | del JSON |
| `--demora` | demora por incidente (minutos enteros) | del JSON |

El tiempo que se muestra es una **medición preliminar por terminal** (preparación, cálculo y consolidación; excluye la carga del JSON y la impresión). **No** forma parte de los 18 experimentos finales, que se harán con la GUI.

## Pruebas

```bash
python -m unittest discover -v
```

Cubren: caso manual con reloj/retraso/penalización, entrega exacta a las 12:00 y posterior, reinicio del reloj por vehículo, reproducibilidad, independencia del orden entre jornadas, probabilidades 0 y 1 (orden y presencia de los 36 sorteos), 23 jornadas = 276 entregas, consistencia global/por ruta, "sin datos", y errores de archivo ausente, JSON mal formado y configuración inválida.

### Caso manual (valores controlados)

`tests/test_jornada.py::CasoManualTest` inyecta un generador guionado (`GeneradorGuionado`) que devuelve valores preestablecidos y **falla si el orden o los argumentos de los sorteos cambian**. Con salida 480 min (08:00), límite 720 (12:00), descarga 10–20, p = 0,10, demora 20:

| Parada | viaje | random | descarga | cálculo | fin | retraso |
|---|---|---|---|---|---|---|
| V1 R01 | 100 | 0,50 | 20 | 480+100+20 | 600 (10:00) | 0 |
| V1 R02 | 80 | 0,05 (incidente) | 20 | 600+80+20+20 | **720 (12:00)** | 0 (puntual) |
| V1 R03 | 15 | 0,90 | 10 | 720+15+10 | 745 (12:25) | 25 |
| V1 R04 | 10 | 0,99 | 10 | 745+10+10 | 765 (12:45) | 45 (la ruta continúa) |
| V2 R05 | 30 | 0,50 | 12 | 480+30+12 | 522 (08:42) | 0 (reloj reiniciado) |

Totales esperados: 3 puntuales, 2 tardías, retraso 70 min, costo = 2×60 + 2×15 = **150 USD**.

## Diseño

```mermaid
classDiagram
    class CargadorConfiguracion {
        +cargar(archivo) Configuracion
        +construir(datos) Configuracion
    }
    class Configuracion {
        +hora_salida, hora_limite
        +probabilidad_incidente, demora_incidente
        +dias, semilla_base
        +rutas
        +con_parametros(...) Configuracion
    }
    class Ruta { +vehiculo_id }
    class Parada { +cliente_id, origen_id, viaje_min, viaje_max }
    class SimuladorJornada {
        +simular(id_dia, rng) ResultadoJornada
    }
    class ResultadoJornada { +costo +todas_puntuales }
    class ResultadoRuta { +horas_fin +retrasos }
    class Acumulador {
        +agregar(jornada)
        +alcanza_meta(meta)
    }
    class AcumuladorRuta
    class EjecutorSecuencial { +ejecutar() EjecucionSecuencial }
    class EjecucionSecuencial { +segundos +modo }
    class terminal { +main(argv) +formatear_reporte() }

    CargadorConfiguracion ..> Configuracion : crea
    Configuracion "1" *-- "2..*" Ruta
    Ruta "1" *-- "6" Parada
    SimuladorJornada --> Configuracion
    SimuladorJornada ..> ResultadoJornada : produce
    ResultadoJornada "1" *-- "*" ResultadoRuta
    Acumulador "1" *-- "*" AcumuladorRuta
    Acumulador ..> ResultadoJornada : consolida
    EjecutorSecuencial --> SimuladorJornada
    EjecutorSecuencial --> Acumulador
    EjecutorSecuencial ..> EjecucionSecuencial : devuelve
    terminal ..> CargadorConfiguracion
    terminal ..> EjecutorSecuencial
```

| Módulo / clase | Responsabilidad |
|---|---|
| `configuracion.py` · `CargadorConfiguracion` | Lee el JSON, rechaza archivo ausente, JSON mal formado, valores no finitos, claves faltantes/desconocidas y estructura distinta del caso (2 vehículos × 6 paradas). |
| `Configuracion`, `Ruta`, `Parada` | Datos inmutables y validados (tipos estrictos, sin booleanos como enteros, rangos, horarios, continuidad `DEP→R01→…`, clientes únicos). Horas en minutos desde la medianoche. `con_parametros` crea una copia validada para las opciones de terminal. |
| `jornada.py` · `SimuladorJornada` | Simula **una** jornada con `random.Random(semilla_base + id_dia)` (o un generador inyectado). No conoce procesos, terminal ni GUI: es lo que reutilizarán los trabajadores y la GUI. |
| `ResultadoRuta`, `ResultadoJornada` | Resultado inmutable de una jornada (horas de fin, retrasos, costo). |
| `resultados.py` · `Acumulador`, `AcumuladorRuta` | Conteos y sumas enteros exactos; las medias y porcentajes se calculan al consultarlos y devuelven `None` ("sin datos") sin observaciones. |
| `secuencial.py` · `EjecutorSecuencial` | Genera cada jornada, consolida y mide con `time.perf_counter`; no guarda el detalle de las jornadas. |
| `terminal.py` | Argumentos, presentación del reporte y códigos de salida. |

Decisión de diseño: la validación genérica vive en `Configuracion`/`Ruta`/`Parada` (así las sustituciones en memoria también se validan y se pueden usar rutas pequeñas en las pruebas); la exigencia de la estructura del caso (2×6) vive solo en el cargador.

## Pendientes

**Hito 2 — multiproceso explícito y GUI**
- El enunciado **exige**: `multiprocessing.Process`, **dos `Queue`** (tareas y resultados), `multiprocessing.Event` para cancelación cooperativa, contexto **`spawn`** (procesos, colas y evento creados desde el mismo contexto), mensajes **centinela** y cierre con `join()` verificando códigos de salida. No se sustituye por `Pool` ni `ProcessPoolExecutor` (aunque aparezcan en los ejemplos de la documentación y de la materia), ni se usa `threading`.
- Protección `if __name__ == "__main__":`; no usar `Queue.empty()`/`qsize()` para decidir el fin; drenar resultados antes de `join()`; sin `terminate()` como cancelación normal.
- Reparto por lotes de identificadores (último lote menor), acumuladores por lote, detección de duplicados/faltantes, PID de trabajadores, errores por mensaje y salidas inesperadas.
- Pruebas: secuencial vs. 1 y 2 trabajadores con igualdad exacta de enteros; 23 días con lotes de 10; cancelación; entrada inválida; cierre sin procesos vivos.
- GUI (Tkinter/PyQt/PySide) con entradas validadas, progreso por temporizador, cancelar y resultados comparables.

**Hito 3**
- Validaciones finales, 18 experimentos con la GUI (10 000 y 100 000 días × secuencial/1/2 trabajadores × 3 repeticiones), CSV, métricas (rendimiento, aceleramiento, eficiencia), gráficas, capturas e informe PDF.
