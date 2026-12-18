"""Gráficas a partir de resultados/resumen.csv (requiere matplotlib).

Uso:  python -m analisis.graficas [--resultados resultados]

Genera en resultados/graficas/ (PNG a 200 ppp y SVG vectorial):
- tiempos.*        tiempo promedio por N y modalidad, barra de mínimo a máximo
                   y los tres tiempos individuales como puntos;
- aceleramiento.*  S = Ts/Tp con 1 y 2 trabajadores para cada N, con S = 1 de referencia.
"""

import argparse
import csv
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
COLORES = {"Secuencial": "#4C72B0", "Multiproceso p=1": "#DD8452", "Multiproceso p=2": "#55A868"}


def leer_resumen(ruta):
    with Path(ruta).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _n(texto):
    return f"{int(texto):,}".replace(",", " ")


def grafica_tiempos(resumen, destino):
    tamanos = sorted({int(r["tamano"]) for r in resumen})
    figura, ejes = plt.subplots(1, len(tamanos), figsize=(11, 4.6))
    for eje, n in zip(ejes, tamanos):
        filas = [r for r in resumen if int(r["tamano"]) == n]
        for x, r in enumerate(filas):
            promedio = float(r["promedio_s"])
            minimo, maximo = float(r["minimo_s"]), float(r["maximo_s"])
            eje.bar(x, promedio, color=COLORES[r["modalidad"]], width=0.6,
                    label=r["modalidad"])
            eje.errorbar(x, promedio, yerr=[[promedio - minimo], [maximo - promedio]],
                         fmt="none", ecolor="black", capsize=6, linewidth=1.2)
            individuales = [float(r[f"t{i}_s"]) for i in (1, 2, 3)]
            eje.scatter([x] * 3, individuales, color="black", s=12, zorder=3)
            eje.annotate(f"{promedio:.3f} s", (x, maximo), textcoords="offset points",
                         xytext=(0, 6), ha="center", fontsize=9)
        eje.set_xticks(range(len(filas)), [r["modalidad"] for r in filas], fontsize=9)
        eje.set_title(f"N = {_n(n)} jornadas")
        eje.set_ylabel("Tiempo (s)")
        eje.set_ylim(0, max(float(r["maximo_s"]) for r in filas) * 1.18)
        eje.grid(axis="y", alpha=0.3)
    figura.suptitle("Tiempo promedio de 3 repeticiones (barra: mínimo–máximo; puntos: "
                    "cada repetición)\nMedido con la aplicación GUI", fontsize=11)
    figura.tight_layout()
    _guardar(figura, destino / "tiempos")


def grafica_aceleramiento(resumen, destino):
    paralelas = [r for r in resumen if r["modo"] == "multiproceso"]
    tamanos = sorted({int(r["tamano"]) for r in paralelas})
    trabajadores = sorted({int(r["trabajadores"]) for r in paralelas})
    figura, eje = plt.subplots(figsize=(7.5, 4.6))
    ancho = 0.8 / len(trabajadores)
    for i, p in enumerate(trabajadores):
        valores = [float(next(r["aceleramiento_S"] for r in paralelas
                              if int(r["tamano"]) == n and int(r["trabajadores"]) == p))
                   for n in tamanos]
        posiciones = [x + (i - (len(trabajadores) - 1) / 2) * ancho for x in range(len(tamanos))]
        barras = eje.bar(posiciones, valores, ancho, label=f"{p} trabajador(es)",
                         color=COLORES[f"Multiproceso p={p}"])
        eje.bar_label(barras, fmt="%.3f", padding=3, fontsize=9)
    eje.axhline(1.0, color="gray", linestyle="--", linewidth=1, label="S = 1 (igual al secuencial)")
    eje.set_xticks(range(len(tamanos)), [f"N = {_n(n)}" for n in tamanos])
    eje.set_ylabel("Aceleramiento S = Ts / Tp (adimensional)")
    eje.set_title("Aceleramiento respecto al promedio secuencial del mismo N\n"
                  "Medido con la aplicación GUI")
    eje.set_ylim(0, max(1.0, *[float(r["aceleramiento_S"]) for r in paralelas]) * 1.2)
    eje.legend()
    eje.grid(axis="y", alpha=0.3)
    figura.tight_layout()
    _guardar(figura, destino / "aceleramiento")


def _guardar(figura, base):
    figura.savefig(base.with_suffix(".png"), dpi=200)
    figura.savefig(base.with_suffix(".svg"))
    plt.close(figura)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m analisis.graficas")
    parser.add_argument("--resultados", default=str(RAIZ / "resultados"))
    args = parser.parse_args(argv)
    carpeta = Path(args.resultados)
    resumen = leer_resumen(carpeta / "resumen.csv")
    destino = carpeta / "graficas"
    destino.mkdir(exist_ok=True)
    grafica_tiempos(resumen, destino)
    grafica_aceleramiento(resumen, destino)
    print(f"Gráficas generadas en {destino}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
