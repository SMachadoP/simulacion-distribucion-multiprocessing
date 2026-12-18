"""Interfaz gráfica Tkinter. Iniciar con: python -m distribucion.gui

La GUI vive solo en el proceso principal. El cálculo avanza mediante
callbacks de after() con trabajo acotado:
- cada INTERVALO_MS se llama a avanzar() de la ejecución activa;
- los widgets de progreso se refrescan como máximo cada REFRESCO_S.
"""

import argparse
import math
import os
import re
import sys
import time
import tkinter as tk
from tkinter import messagebox, ttk

from .configuracion import CargadorConfiguracion, ErrorConfiguracion
from .paralelo import CoordinadorMultiproceso
from .resultados import aceleramiento
from .secuencial import EjecutorSecuencial
from .terminal import ARCHIVO_PREDETERMINADO, formatear_reporte

INTERVALO_MS = 10
REFRESCO_S = 0.1
NOTA_TIEMPO_GUI = ("ejecución manual con la GUI; los experimentos oficiales "
                   "se registran con python -m distribucion.experimentos")

CAMPOS = (
    ("dias", "Jornadas (entero ≥ 1)"),
    ("semilla", "Semilla (entero ≥ 0)"),
    ("trabajadores", "Trabajadores (entero ≥ 1)"),
    ("lote", "Tamaño de lote (entero ≥ 1)"),
    ("probabilidad", "Probabilidad de incidente (0 a 1)"),
    ("demora", "Demora por incidente (min, entero ≥ 0)"),
)
_PATRON_ENTERO = re.compile(r"[+-]?\d+")


def _leer_entero(texto, etiqueta, minimo):
    texto = texto.strip()
    if not _PATRON_ENTERO.fullmatch(texto):
        raise ErrorConfiguracion(f"{etiqueta}: ingrese un número entero")
    valor = int(texto)
    if valor < minimo:
        raise ErrorConfiguracion(f"{etiqueta}: debe ser ≥ {minimo}")
    return valor


def _leer_probabilidad(texto):
    etiqueta = "Probabilidad de incidente"
    try:
        valor = float(texto.strip().replace(",", "."))
    except ValueError:
        raise ErrorConfiguracion(f"{etiqueta}: ingrese un número") from None
    if not math.isfinite(valor) or not 0 <= valor <= 1:
        raise ErrorConfiguracion(f"{etiqueta}: debe estar entre 0 y 1")
    return valor


def interpretar_parametros(textos, base, modo):
    """Convierte los textos de la GUI en una Configuracion validada.

    En modo secuencial el campo de trabajadores no aplica y no se valida.
    Rutas, horarios, costos y rangos siempre provienen del JSON (`base`).
    """
    cambios = {
        "dias": _leer_entero(textos["dias"], "Jornadas", 1),
        "semilla_base": _leer_entero(textos["semilla"], "Semilla", 0),
        "tamano_lote": _leer_entero(textos["lote"], "Tamaño de lote", 1),
        "probabilidad_incidente": _leer_probabilidad(textos["probabilidad"]),
        "demora_incidente": _leer_entero(textos["demora"], "Demora por incidente", 0),
    }
    if modo == "multiproceso":
        cambios["trabajadores"] = _leer_entero(textos["trabajadores"], "Trabajadores", 1)
    return base.con_parametros(**cambios)


class AplicacionGUI:
    def __init__(self, raiz, archivo_config):
        self.raiz = raiz
        self.archivo_config = archivo_config
        base = CargadorConfiguracion.cargar(archivo_config)
        self.ejecucion = None
        self.ultimos = {"secuencial": None, "multiproceso": None}
        self.completos = {"secuencial": None, "multiproceso": None}
        self.cierre_pendiente = False
        self.cerrada = False
        self._ultimo_refresco = 0.0
        self.nota_tiempo = NOTA_TIEMPO_GUI
        self.al_terminar = None  # callback opcional (serie experimental)
        raiz.title("Simulación de distribución — Cuenca")
        raiz.protocol("WM_DELETE_WINDOW", self.solicitar_cierre)
        self._construir(base)

    # -- Construcción de widgets --

    def _construir(self, base):
        izquierda = ttk.Frame(self.raiz, padding=8)
        izquierda.grid(row=0, column=0, sticky="nsw")
        derecha = ttk.Frame(self.raiz, padding=8)
        derecha.grid(row=0, column=1, sticky="nsew")
        self.raiz.columnconfigure(1, weight=1)
        self.raiz.rowconfigure(0, weight=1)

        parametros = ttk.LabelFrame(izquierda, text="Parámetros", padding=6)
        parametros.grid(row=0, column=0, sticky="ew")
        iniciales = {
            "dias": base.dias, "semilla": base.semilla_base,
            "trabajadores": base.trabajadores, "lote": base.tamano_lote,
            "probabilidad": base.probabilidad_incidente,
            "demora": base.demora_incidente,
        }
        self.variables = {}
        self.entradas = {}
        for fila, (clave, etiqueta) in enumerate(CAMPOS):
            ttk.Label(parametros, text=etiqueta).grid(row=fila, column=0, sticky="w")
            variable = tk.StringVar(value=str(iniciales[clave]))
            entrada = ttk.Entry(parametros, textvariable=variable, width=12)
            entrada.grid(row=fila, column=1, padx=4, pady=1)
            self.variables[clave] = variable
            self.entradas[clave] = entrada
        ttk.Label(parametros, text="Rutas, horarios, costos y rangos: "
                  "definidos en el JSON", foreground="gray").grid(
            row=len(CAMPOS), column=0, columnspan=2, sticky="w")

        controles = ttk.Frame(izquierda, padding=(0, 6))
        controles.grid(row=1, column=0, sticky="ew")
        self.boton_secuencial = ttk.Button(controles, text="Ejecutar secuencial",
                                           command=lambda: self.ejecutar("secuencial"))
        self.boton_multiproceso = ttk.Button(controles, text="Ejecutar multiproceso",
                                             command=lambda: self.ejecutar("multiproceso"))
        self.boton_cancelar = ttk.Button(controles, text="Cancelar",
                                         command=self.cancelar, state="disabled")
        self.boton_secuencial.grid(row=0, column=0, padx=2)
        self.boton_multiproceso.grid(row=0, column=1, padx=2)
        self.boton_cancelar.grid(row=0, column=2, padx=2)

        self.mensaje_error = tk.StringVar()
        ttk.Label(izquierda, textvariable=self.mensaje_error, foreground="red",
                  wraplength=360).grid(row=2, column=0, sticky="w")

        seguimiento = ttk.LabelFrame(izquierda, text="Seguimiento", padding=6)
        seguimiento.grid(row=3, column=0, sticky="ew")
        self.estado = tk.StringVar(value="Estado: inactivo")
        self.modo = tk.StringVar(value="Modo: —")
        self.texto_trabajadores = tk.StringVar(value="Trabajadores: —")
        self.texto_progreso = tk.StringVar(value="Jornadas completadas: 0")
        for fila, variable in enumerate((self.estado, self.modo, self.texto_trabajadores)):
            ttk.Label(seguimiento, textvariable=variable).grid(row=fila, column=0, sticky="w")
        self.barra = ttk.Progressbar(seguimiento, maximum=100, length=340)
        self.barra.grid(row=3, column=0, pady=4)
        ttk.Label(seguimiento, textvariable=self.texto_progreso).grid(
            row=4, column=0, sticky="w")
        ttk.Label(seguimiento, text="Procesos:").grid(row=5, column=0, sticky="w")
        self.lista_procesos = tk.Listbox(seguimiento, height=5, width=58)
        self.lista_procesos.grid(row=6, column=0, sticky="ew")

        ttk.Label(derecha, text="Último resultado").grid(row=0, column=0, sticky="w")
        self.texto_resultado = tk.Text(derecha, width=84, height=26, state="disabled")
        self.texto_resultado.grid(row=1, column=0, sticky="nsew")
        ttk.Label(derecha, text="Comparación de tiempos (último secuencial completo vs. "
                  "último multiproceso completo)").grid(row=2, column=0, sticky="w")
        self.texto_comparacion = tk.Text(derecha, width=84, height=8, state="disabled")
        self.texto_comparacion.grid(row=3, column=0, sticky="nsew")
        derecha.rowconfigure(1, weight=1)
        derecha.columnconfigure(0, weight=1)

    # -- Acciones --

    @property
    def ocupada(self):
        return self.ejecucion is not None

    def ejecutar(self, modo):
        if self.ocupada or self.cierre_pendiente:
            return
        try:
            base = CargadorConfiguracion.cargar(self.archivo_config)
            textos = {clave: variable.get() for clave, variable in self.variables.items()}
            configuracion = interpretar_parametros(textos, base, modo)
        except ErrorConfiguracion as error:
            self.mensaje_error.set(str(error))
            return
        self.mensaje_error.set("")
        if modo == "multiproceso":
            ejecucion = CoordinadorMultiproceso(configuracion)
        else:
            ejecucion = EjecutorSecuencial(configuracion)
        self.ejecucion = ejecucion
        self._bloquear(True)
        self.modo.set(f"Modo: {modo}")
        self.texto_trabajadores.set(
            f"Trabajadores: {configuracion.trabajadores}, lote {configuracion.tamano_lote}"
            if modo == "multiproceso" else "Trabajadores: no aplica (secuencial)")
        try:
            ejecucion.iniciar()
        except OSError as error:
            self.mensaje_error.set(f"No se pudieron crear los procesos: {error}")
            if ejecucion.estado != "ejecutando":
                self.ejecucion = None
                self._bloquear(False)
                return
            ejecucion.cancelar()  # cierra ordenadamente los procesos ya creados
        self._refrescar()
        self.raiz.after(INTERVALO_MS, self._tick)

    def cancelar(self):
        if self.ocupada:
            self.ejecucion.cancelar()
            self.estado.set("Estado: cancelando…")

    def solicitar_cierre(self):
        """Cerrar la ventana: si hay ejecución, se cancela y se espera su cierre."""
        if not self.ocupada:
            self._destruir()
            return
        self.cierre_pendiente = True
        self.ejecucion.cancelar()
        self.boton_cancelar.configure(state="disabled")
        self.estado.set("Estado: cerrando, esperando a los trabajadores…")

    # -- Bucle de seguimiento --

    def _tick(self):
        if self.cerrada or self.ejecucion is None:
            return
        try:
            self.ejecucion.avanzar()
        except Exception as error:
            self.mensaje_error.set(f"Error de coordinación: {error}")
            self.ejecucion.cancelar()
        ahora = time.perf_counter()
        if self.ejecucion.terminada or ahora - self._ultimo_refresco >= REFRESCO_S:
            self._refrescar()
        if self.ejecucion.terminada:
            self._terminar()
        else:
            self.raiz.after(INTERVALO_MS, self._tick)

    def _refrescar(self):
        self._ultimo_refresco = time.perf_counter()
        ejecucion = self.ejecucion
        if ejecucion is None:
            return
        dias = ejecucion.configuracion.dias
        hechas = ejecucion.jornadas_completadas
        self.barra["value"] = 100 * hechas / dias
        self.texto_progreso.set(
            f"Jornadas completadas: {hechas} de {dias} ({100 * hechas / dias:.1f} %)")
        if not self.cierre_pendiente:
            self.estado.set(f"Estado: {ejecucion.estado}")
        self.lista_procesos.delete(0, "end")
        if isinstance(ejecucion, CoordinadorMultiproceso):
            for info in ejecucion.trabajadores:
                self.lista_procesos.insert("end", info.descripcion)
        else:
            self.lista_procesos.insert(
                "end", f"Sin trabajadores: proceso principal PID {os.getpid()}")

    def _terminar(self):
        resultado = self.ejecucion.resultado()
        self.ejecucion = None
        self.ultimos[resultado.modo] = resultado
        if resultado.completa:
            self.completos[resultado.modo] = resultado
        self.estado.set(f"Estado: {resultado.estado}")
        if resultado.detalle:
            self.mensaje_error.set("; ".join(resultado.detalle))
        self._escribir(self.texto_resultado, formatear_reporte(resultado, self.nota_tiempo))
        self._escribir(self.texto_comparacion, self.texto_de_comparacion())
        self._bloquear(False)
        if self.al_terminar is not None:
            self.al_terminar(resultado)
        if self.cierre_pendiente:
            self._destruir()

    def texto_de_comparacion(self):
        """Compara el último resultado completo de cada modo; los parciales no cuentan."""
        secuencial = self.completos["secuencial"]
        paralelo = self.completos["multiproceso"]
        lineas = []
        for modo, nombre, resultado in (("secuencial", "Secuencial", secuencial),
                                        ("multiproceso", "Multiproceso", paralelo)):
            ultimo = self.ultimos[modo]
            if ultimo is not None and not ultimo.completa:
                lineas.append(f"(Última ejecución {modo}: {ultimo.estado}, "
                              "excluida de la comparación)")
            if resultado is None:
                lineas.append(f"{nombre}: sin ejecución completa")
            else:
                extra = (f", {resultado.trabajadores} trabajadores, lote "
                         f"{resultado.configuracion.tamano_lote}"
                         if resultado.multiproceso else "")
                lineas.append(
                    f"{nombre}: {resultado.estado}, {resultado.segundos:.3f} s, "
                    f"{resultado.acumulador.jornadas_completadas}/"
                    f"{resultado.jornadas_solicitadas} jornadas{extra}")
        s, e, motivo = aceleramiento(secuencial, paralelo)
        if motivo:
            lineas.append(f"Aceleramiento: no se calcula ({motivo})")
        else:
            lineas.append(f"Aceleramiento S = Ts/Tp = {s:.3f}; eficiencia E = S/p = {e:.3f}")
            iguales = secuencial.acumulador == paralelo.acumulador
            lineas.append("Acumuladores enteros idénticos: " + ("sí" if iguales else "NO"))
        lineas.append(f"Nota: {self.nota_tiempo}.")
        return "\n".join(lineas)

    # -- Utilidades de widgets --

    def _bloquear(self, ocupada):
        estado = "disabled" if ocupada else "normal"
        for entrada in self.entradas.values():
            entrada.configure(state=estado)
        self.boton_secuencial.configure(state=estado)
        self.boton_multiproceso.configure(state=estado)
        self.boton_cancelar.configure(state="normal" if ocupada else "disabled")

    @staticmethod
    def _escribir(widget, texto):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", texto)
        widget.configure(state="disabled")

    def _destruir(self):
        self.cerrada = True
        self.raiz.destroy()


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m distribucion.gui")
    parser.add_argument("--config", default=str(ARCHIVO_PREDETERMINADO))
    args = parser.parse_args(argv)
    raiz = tk.Tk()
    try:
        AplicacionGUI(raiz, args.config)
    except ErrorConfiguracion as error:
        raiz.withdraw()
        messagebox.showerror("Configuración inválida", str(error))
        raiz.destroy()
        return 2
    raiz.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
