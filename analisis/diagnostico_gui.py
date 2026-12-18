"""Diagnóstico NO oficial: descompone el tiempo de ejecuciones hechas con la GUI.

Uso:  python -m analisis.diagnostico_gui [--dias 100000] [--fondo] [--repeticiones 2]

Abre la aplicación gráfica, pulsa sus botones con invoke() y, sin alterar la
medición, cuenta las llamadas a avanzar() y el tiempo pasado dentro de ellas.
El resto del tiempo transcurre fuera (espera de after(), dibujo de widgets,
planificación del sistema operativo). Con --fondo la ventana no se fuerza al
primer plano. Sus tiempos NO forman parte de los 18 experimentos oficiales.
"""

import argparse
import sys
import time
import tkinter as tk
from pathlib import Path

from distribucion.gui import AplicacionGUI

RAIZ = Path(__file__).resolve().parent.parent
MODALIDADES = (("secuencial", 1), ("multiproceso", 1), ("multiproceso", 2))


class Diagnostico:
    def __init__(self, raiz, app, dias, repeticiones, primer_plano):
        self.raiz, self.app = raiz, app
        self.dias, self.primer_plano = dias, primer_plano
        self.pendientes = [m for m in MODALIDADES for _ in range(repeticiones)]
        self.lineas = []

    def siguiente(self):
        if not self.pendientes:
            self.raiz.destroy()
            return
        modo, trabajadores = self.pendientes.pop(0)
        self.app.variables["dias"].set(str(self.dias))
        self.app.variables["trabajadores"].set(str(trabajadores))
        if self.primer_plano:
            self.raiz.focus_force()
        boton = self.app.boton_secuencial if modo == "secuencial" else self.app.boton_multiproceso
        boton.invoke()
        estadistica = {"llamadas": 0, "dentro_s": 0.0}
        avanzar = self.app.ejecucion.avanzar

        def avanzar_contado(*args, **kwargs):
            inicio = time.perf_counter()
            avanzar(*args, **kwargs)
            estadistica["dentro_s"] += time.perf_counter() - inicio
            estadistica["llamadas"] += 1

        self.app.ejecucion.avanzar = avanzar_contado
        self.esperar(modo, trabajadores, estadistica)

    def esperar(self, modo, trabajadores, estadistica):
        if self.app.ocupada:
            self.raiz.after(50, lambda: self.esperar(modo, trabajadores, estadistica))
            return
        r = self.app.ultimos[modo]
        fuera = r.segundos - estadistica["dentro_s"]
        linea = (f"{modo:12} p={trabajadores if modo != 'secuencial' else 0} N={self.dias}: "
                 f"total {r.segundos:7.3f} s | llamadas a avanzar {estadistica['llamadas']:5d} | "
                 f"dentro {estadistica['dentro_s']:7.3f} s | fuera {fuera:7.3f} s | "
                 f"estado {r.estado}")
        print(linea, flush=True)
        self.lineas.append(linea)
        self.raiz.after(1000, self.siguiente)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m analisis.diagnostico_gui")
    parser.add_argument("--dias", type=int, default=100_000)
    parser.add_argument("--repeticiones", type=int, default=2)
    parser.add_argument("--fondo", action="store_true", help="no forzar el primer plano")
    args = parser.parse_args(argv)
    raiz = tk.Tk()
    app = AplicacionGUI(raiz, RAIZ / "caso_distribucion.json")
    app.nota_tiempo = "diagnóstico no oficial"
    if not args.fondo:
        raiz.attributes("-topmost", True)
    diagnostico = Diagnostico(raiz, app, args.dias, args.repeticiones, not args.fondo)
    print(f"Diagnóstico no oficial, ventana {'en segundo plano' if args.fondo else 'al frente'}",
          flush=True)
    raiz.after(500, diagnostico.siguiente)
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
