"""Genera capturas reales de la GUI para el informe (evidencias/capturas/).

Uso:  python -m analisis.capturas_gui

Pulsa los botones de la aplicación con invoke() y captura solo la ventana
(Windows, mediante PowerShell). Son ejecuciones de demostración: NO forman
parte de los 18 experimentos oficiales y sus tiempos no se usan.
Escribe además evidencias/capturas/registro.txt con lo observado.
"""

import ctypes
import multiprocessing
import sys
import tkinter as tk
from pathlib import Path

from distribucion.experimentos import SerieExperimental, capturar_ventana
from distribucion.gui import AplicacionGUI

RAIZ = Path(__file__).resolve().parent.parent
DESTINO = RAIZ / "evidencias" / "capturas"


class Guion:
    def __init__(self, raiz, app):
        self.raiz, self.app = raiz, app
        self.registro = []

    def anotar(self, texto):
        print(texto, flush=True)
        self.registro.append(texto)

    def capturar(self, nombre, ventana=None):
        ruta = DESTINO / f"{nombre}.png"
        ok = capturar_ventana(ventana or self.raiz, str(ruta))
        self.anotar(f"captura {ruta.name}: {'guardada' if ok else 'NO guardada'}")

    def cuando(self, condicion, accion):
        if condicion():
            accion()
        else:
            self.raiz.after(50, lambda: self.cuando(condicion, accion))

    def fijar(self, **valores):
        for clave, valor in valores.items():
            self.app.variables[clave].set(str(valor))

    # 1. Ejecución multiproceso en curso con PID y progreso
    def paso_en_curso(self):
        self.fijar(dias=3_000_000, trabajadores=2, lote=100)
        self.app.boton_multiproceso.invoke()
        self.cuando(lambda: self.app.ejecucion.jornadas_completadas >= 300_000, self.paso_cancelar)

    # 2. Cancelación
    def paso_cancelar(self):
        self.capturar("01_multiproceso_en_curso_pid_progreso")
        self.app.boton_cancelar.invoke()
        self.cuando(lambda: not self.app.ocupada, self.paso_cancelada)

    def paso_cancelada(self):
        r = self.app.ultimos["multiproceso"]
        self.anotar(f"cancelada: estado={r.estado}, jornadas={r.acumulador.jornadas_completadas}, "
                    f"hijos vivos={multiprocessing.active_children()}")
        self.capturar("02_cancelada_resultado_parcial")
        self.paso_invalida()

    # 3. Entrada inválida
    def paso_invalida(self):
        self.fijar(dias=10_000, probabilidad="1.5")
        self.app.boton_multiproceso.invoke()
        self.anotar(f"entrada inválida: ocupada={self.app.ocupada}, "
                    f"mensaje='{self.app.mensaje_error.get()}'")
        self.capturar("03_entrada_invalida")
        self.fijar(probabilidad="0.1")
        self.paso_serie()

    # 4. Serie identificada y detenida (demostración, no oficial)
    def paso_serie(self):
        self.serie = SerieExperimental(self.app, RAIZ / "caso_distribucion.json",
                                       RAIZ / "evidencias" / "serie_detenida_demostracion",
                                       tamanos=(3_000_000,), repeticiones=1, pausa_ms=200)
        self.serie.iniciar()
        self.cuando(lambda: self.app.ocupada and self.app.ejecucion.jornadas_completadas > 100_000,
                    self.paso_detener)

    def paso_detener(self):
        self.capturar("04_serie_en_curso_ventana_principal")
        self.capturar("05_serie_en_curso_identificacion", self.serie.ventana)
        self.serie.boton_detener.invoke()
        self.cuando(lambda: self.serie.estado != "ejecutando", self.paso_serie_detenida)

    def paso_serie_detenida(self):
        self.anotar(f"serie de demostración: estado={self.serie.estado}, "
                    f"registro={self.serie.archivo_csv.relative_to(RAIZ)}")
        self.capturar("06_serie_detenida", self.serie.ventana)
        self.serie.ventana.destroy()
        self.paso_cierre()

    # 5. Cierre de la ventana con trabajadores activos
    def paso_cierre(self):
        self.fijar(dias=3_000_000, trabajadores=2)
        self.app.boton_multiproceso.invoke()
        self.cuando(lambda: self.app.ejecucion.jornadas_completadas > 0, self.paso_cerrar)

    def paso_cerrar(self):
        self.coordinador = self.app.ejecucion
        pids = [t.pid for t in self.coordinador.trabajadores]
        self.anotar(f"cierre solicitado con trabajadores activos, PID {pids}")
        self.app.solicitar_cierre()  # mismo método que el botón X (WM_DELETE_WINDOW)
        self.capturar("07_cerrando_con_trabajadores")


def main():
    if sys.platform != "win32":
        print("Las capturas automáticas solo están implementadas para Windows.")
        return 1
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
    DESTINO.mkdir(parents=True, exist_ok=True)
    raiz = tk.Tk()
    raiz.attributes("-topmost", True)
    app = AplicacionGUI(raiz, RAIZ / "caso_distribucion.json")
    app.nota_tiempo = "demostración para capturas; no es un experimento oficial"
    guion = Guion(raiz, app)
    raiz.after(500, guion.paso_en_curso)
    raiz.mainloop()
    guion.anotar(f"ventana destruida: estado final={guion.coordinador.estado}, "
                 f"exitcodes={[t.exitcode for t in guion.coordinador.trabajadores]}, "
                 f"hijos vivos={multiprocessing.active_children()}")
    (DESTINO / "registro.txt").write_text(
        "Registro de python -m analisis.capturas_gui (demostración no oficial)\n\n"
        + "\n".join(guion.registro) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
