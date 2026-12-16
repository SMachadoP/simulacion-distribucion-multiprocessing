"""Entrada por línea de comandos y presentación de resultados."""

import argparse
import sys
from pathlib import Path

from .configuracion import CargadorConfiguracion, ErrorConfiguracion
from .paralelo import CoordinadorMultiproceso
from .secuencial import EjecutorSecuencial

ARCHIVO_PREDETERMINADO = Path(__file__).resolve().parent.parent / "caso_distribucion.json"
SIN_DATOS = "sin datos"
NOTA_TIEMPO_TERMINAL = (
    "medición preliminar por terminal; no es parte de los 18 experimentos finales"
)


def crear_parser():
    parser = argparse.ArgumentParser(
        prog="python -m distribucion",
        description="Simulación de distribución urbana (secuencial o multiproceso).",
    )
    parser.add_argument("--config", default=str(ARCHIVO_PREDETERMINADO),
                        help="archivo JSON del caso")
    parser.add_argument("--modo", choices=("secuencial", "multiproceso"),
                        default="secuencial", help="modo de ejecución")
    parser.add_argument("--dias", type=int, help="cantidad de jornadas")
    parser.add_argument("--semilla", type=int, help="semilla base")
    parser.add_argument("--probabilidad", type=float,
                        help="probabilidad de incidente por tramo (0 a 1)")
    parser.add_argument("--demora", type=int,
                        help="demora por incidente en minutos enteros")
    parser.add_argument("--trabajadores", type=int,
                        help="procesos trabajadores (solo multiproceso)")
    parser.add_argument("--lote", type=int,
                        help="jornadas por lote (solo multiproceso)")
    return parser


def _formato(valor, sufijo="", decimales=2):
    return SIN_DATOS if valor is None else f"{valor:.{decimales}f}{sufijo}"


def _texto_meta(ejecucion):
    meta = ejecucion.acumulador.alcanza_meta(ejecucion.configuracion.meta_jornadas_puntuales)
    if meta is None:
        return SIN_DATOS
    if not ejecucion.completa:
        return "no se concluye (resultado parcial)"
    return "ALCANZA" if meta else "NO ALCANZA"


def formatear_reporte(ejecucion, nota_tiempo=NOTA_TIEMPO_TERMINAL):
    config = ejecucion.configuracion
    acum = ejecucion.acumulador
    paralelo = ejecucion.modo == "multiproceso"
    lineas = [f"== Simulación de distribución: {ejecucion.modo} =="]
    if not ejecucion.completa:
        lineas.append(f"*** RESULTADO PARCIAL ({ejecucion.estado.upper()}): "
                      "no usar para concluir la meta ni calcular aceleramiento ***")
    lineas += [
        f"Estado: {ejecucion.estado}",
        f"Modo: {ejecucion.modo}",
        f"Procesos trabajadores: {ejecucion.trabajadores if paralelo else 'no aplica'}",
        f"Tamaño de lote: {config.tamano_lote if paralelo else 'no aplica'}",
        f"Semilla base: {config.semilla_base}",
        f"Probabilidad de incidente: {config.probabilidad_incidente}",
        f"Demora por incidente: {config.demora_incidente} min",
        f"Jornadas solicitadas: {ejecucion.jornadas_solicitadas}",
        f"Jornadas completadas: {acum.jornadas_completadas}",
        f"Entregas puntuales: {acum.entregas_puntuales}",
        f"Entregas tardías: {acum.entregas_tardias}",
        f"Entregas puntuales (%): {_formato(acum.porcentaje_entregas_puntuales, ' %')}",
        "Jornadas con todas las entregas puntuales (%): "
        f"{_formato(acum.porcentaje_jornadas_puntuales, ' %')}",
        "Retraso promedio por entrega: "
        f"{_formato(acum.retraso_promedio_por_entrega, ' min')}",
        f"Costo promedio diario: {_formato(acum.costo_promedio_diario, ' USD')}",
        "Resultados por ruta:",
    ]
    for ruta in acum.rutas.values():
        lineas.append(
            f"  {ruta.vehiculo_id}: puntuales "
            f"{_formato(ruta.porcentaje_puntuales, ' %')}, "
            f"tardías {ruta.entregas_tardias}"
        )
    if not acum.rutas:
        lineas.append(f"  {SIN_DATOS}")
    lineas += [
        f"Meta de jornadas completamente puntuales "
        f"({config.meta_jornadas_puntuales * 100:g} %): {_texto_meta(ejecucion)}",
        f"Tiempo: {ejecucion.segundos:.3f} s ({nota_tiempo})",
    ]
    if ejecucion.pids:
        lineas.append("PID de trabajadores: " + ", ".join(map(str, ejecucion.pids)))
    for problema in ejecucion.detalle:
        lineas.append(f"Problema: {problema}")
    return "\n".join(lineas)


def main(argv=None):
    args = crear_parser().parse_args(argv)
    try:
        base = CargadorConfiguracion.cargar(args.config)
        config = base.con_parametros(
            dias=args.dias,
            semilla_base=args.semilla,
            probabilidad_incidente=args.probabilidad,
            demora_incidente=args.demora,
            trabajadores=args.trabajadores,
            tamano_lote=args.lote,
        )
    except ErrorConfiguracion as error:
        print(f"Error de configuración: {error}", file=sys.stderr)
        return 2
    if args.modo == "multiproceso":
        ejecucion = CoordinadorMultiproceso(config).ejecutar()
    else:
        ejecucion = EjecutorSecuencial(config).ejecutar()
    print(formatear_reporte(ejecucion))
    return 0 if ejecucion.completa else 1
