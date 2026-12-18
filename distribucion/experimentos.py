"""Serie experimental oficial ejecutada a través de la GUI Tkinter.

Uso:  python -m distribucion.experimentos [--capturas] [--cerrar-al-final]

La serie abre la aplicación gráfica normal (AplicacionGUI), fija los
parámetros en sus campos y pulsa sus botones con invoke(), es decir, usa el
mismo camino que un clic. El bucle gráfico sigue activo durante toda la serie.
Cada medición empieza solo cuando la anterior terminó y no quedan procesos
hijos vivos. Los tiempos son los que mide la propia ejecución
(perf_counter dentro de EjecutorSecuencial / CoordinadorMultiproceso); la
escritura del CSV y las capturas ocurren después, fuera de la medición.
"""

import argparse
import csv
import ctypes
import hashlib
import json
import multiprocessing
import os
import platform
import shutil
import subprocess
import sys
import tkinter as tk
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from tkinter import ttk

from . import gui, paralelo, secuencial
from .configuracion import CargadorConfiguracion
from .terminal import ARCHIVO_PREDETERMINADO

TAMANOS_OFICIALES = (10_000, 100_000)
MODALIDADES = (("secuencial", 0), ("multiproceso", 1), ("multiproceso", 2))
REPETICIONES_OFICIALES = 3
PARAMETROS_OFICIALES = {"semilla": 2026, "lote": 100, "probabilidad": 0.10, "demora": 20}
PAUSA_ENTRE_MEDICIONES_MS = 1000
DIRECTORIO_RESULTADOS = Path(__file__).resolve().parent.parent / "resultados"

# En modo secuencial no hay procesos trabajadores: se registra 0.
TRABAJADORES_SECUENCIAL = 0


@dataclass(frozen=True)
class Medicion:
    orden: int
    tamano: int
    modo: str
    trabajadores: int
    repeticion: int

    @property
    def descripcion(self):
        modalidad = ("secuencial" if self.modo == "secuencial"
                     else f"multiproceso, {self.trabajadores} trabajador(es)")
        return f"N = {self.tamano:,}".replace(",", " ") + f", {modalidad}, repetición {self.repeticion}"


def planificar(tamanos=TAMANOS_OFICIALES, repeticiones=REPETICIONES_OFICIALES):
    """Orden de ejecución: por tamaño, y dentro de él cada repetición alterna
    secuencial, 1 y 2 trabajadores (así una deriva del equipo no afecta a una
    sola modalidad)."""
    plan = []
    for tamano in tamanos:
        for repeticion in range(1, repeticiones + 1):
            for modo, trabajadores in MODALIDADES:
                plan.append(Medicion(len(plan) + 1, tamano, modo, trabajadores, repeticion))
    return plan


def sha256_archivo(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()


# ---- Entorno ----

def capturar_entorno(raiz, archivo_config):
    return {
        "fecha_hora": datetime.now().astimezone().isoformat(timespec="seconds"),
        "sistema_operativo": platform.platform(),
        "version_sistema": platform.version(),
        "arquitectura": platform.machine(),
        "cpu": _nombre_cpu(),
        "nucleos_fisicos": _nucleos_fisicos(),
        "nucleos_logicos": os.cpu_count(),
        "procesadores_disponibles_para_el_proceso": _procesadores_disponibles(),
        "ram_total_bytes": _ram_total(),
        "python": sys.version,
        "implementacion_python": platform.python_implementation(),
        "tcl": raiz.tk.call("info", "patchlevel"),
        "tk": raiz.tk.eval("set tk_patchLevel"),
        "metodo_inicio": paralelo.METODO_INICIO,
        "json": {"archivo": Path(archivo_config).name, "sha256": sha256_archivo(archivo_config)},
        "politica_gui": {
            "intervalo_after_ms": gui.INTERVALO_MS,
            "refresco_widgets_s": gui.REFRESCO_S,
            "presupuesto_bloque_secuencial_s": secuencial.PRESUPUESTO_BLOQUE_S,
            "max_mensajes_por_callback": 100,
            "lotes_en_vuelo_por_trabajador": paralelo.LOTES_EN_VUELO_POR_TRABAJADOR,
            "espera_tarea_trabajador_s": paralelo.ESPERA_TAREA_S,
            "pausa_entre_mediciones_ms": PAUSA_ENTRE_MEDICIONES_MS,
        },
    }


def _consultar_powershell(comando):
    try:
        salida = subprocess.run(["powershell", "-NoProfile", "-Command", comando],
                                capture_output=True, text=True, timeout=30, check=True)
        return salida.stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _nombre_cpu():
    if sys.platform == "win32":
        try:
            import winreg
            clave = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                                   r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
            return winreg.QueryValueEx(clave, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    elif Path("/proc/cpuinfo").exists():
        for linea in Path("/proc/cpuinfo").read_text().splitlines():
            if linea.startswith("model name"):
                return linea.split(":", 1)[1].strip()
    return platform.processor() or "pendiente: no se pudo recuperar"


def _nucleos_fisicos():
    """Consulta el sistema operativo; nunca se deduce de los núcleos lógicos."""
    if sys.platform == "win32":
        valor = _consultar_powershell(
            "(Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum")
        if valor and valor.isdigit():
            return int(valor)
    elif sys.platform.startswith("linux"):
        try:
            salida = subprocess.run(["lscpu", "-p=Core,Socket"], capture_output=True,
                                    text=True, timeout=30, check=True).stdout
            pares = {l for l in salida.splitlines() if l and not l.startswith("#")}
            return len(pares)
        except (OSError, subprocess.SubprocessError):
            pass
    return "pendiente: no se pudo recuperar"


def _procesadores_disponibles():
    if hasattr(os, "process_cpu_count"):
        return os.process_cpu_count()
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0))
    return "pendiente: no se pudo recuperar"


def _ram_total():
    if sys.platform == "win32":
        class Estado(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong),
                        ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong),
                        ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        estado = Estado()
        estado.dwLength = ctypes.sizeof(Estado)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(estado)):
            return estado.ullTotalPhys
    elif hasattr(os, "sysconf"):
        try:
            return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
        except (ValueError, OSError):
            pass
    return "pendiente: no se pudo recuperar"


def capturar_ventana(ventana, ruta):
    """Captura solo el rectángulo de una ventana Tk (Windows). True si se guardó."""
    if sys.platform != "win32":
        return False
    ventana.update()
    x, y = ventana.winfo_rootx(), ventana.winfo_rooty()
    ancho, alto = ventana.winfo_width(), ventana.winfo_height()
    script = (
        "Add-Type -AssemblyName System.Drawing;"
        f"$b = New-Object System.Drawing.Bitmap {ancho},{alto};"
        "$g = [System.Drawing.Graphics]::FromImage($b);"
        f"$g.CopyFromScreen({x},{y},0,0,(New-Object System.Drawing.Size {ancho},{alto}));"
        f"$b.Save('{ruta}', [System.Drawing.Imaging.ImageFormat]::Png)"
    )
    return _consultar_powershell(script) is None and Path(ruta).exists()


# ---- Registro CSV ----

def columnas_csv(rutas):
    columnas = [
        "serie_id", "orden", "tamano", "modo", "trabajadores", "tamano_lote", "semilla",
        "probabilidad", "demora_min", "repeticion", "estado", "jornadas_solicitadas",
        "jornadas_completadas", "segundos", "entregas_puntuales", "entregas_tardias",
        "jornadas_puntuales", "retraso_total_min", "costo_total_usd",
        "pct_entregas_puntuales", "pct_jornadas_puntuales", "retraso_promedio_min",
        "costo_promedio_diario_usd", "meta", "alcanza_meta",
    ]
    for vehiculo in rutas:
        columnas += [f"{vehiculo}_entregas_puntuales", f"{vehiculo}_entregas_tardias",
                     f"{vehiculo}_retraso_total_min", f"{vehiculo}_pct_puntuales"]
    return columnas + ["pids", "json_sha256", "inicio_local", "detalle"]


def fila_csv(serie_id, medicion, resultado, inicio_local, json_sha256):
    config = resultado.configuracion
    acum = resultado.acumulador
    meta = acum.alcanza_meta(config.meta_jornadas_puntuales) if resultado.completa else None
    fila = {
        "serie_id": serie_id, "orden": medicion.orden, "tamano": medicion.tamano,
        "modo": medicion.modo,
        "trabajadores": resultado.trabajadores if resultado.multiproceso
        else TRABAJADORES_SECUENCIAL,
        "tamano_lote": config.tamano_lote, "semilla": config.semilla_base,
        "probabilidad": repr(config.probabilidad_incidente),
        "demora_min": config.demora_incidente, "repeticion": medicion.repeticion,
        "estado": resultado.estado, "jornadas_solicitadas": resultado.jornadas_solicitadas,
        "jornadas_completadas": acum.jornadas_completadas,
        "segundos": repr(resultado.segundos),
        "entregas_puntuales": acum.entregas_puntuales,
        "entregas_tardias": acum.entregas_tardias,
        "jornadas_puntuales": acum.jornadas_puntuales,
        "retraso_total_min": acum.retraso_total, "costo_total_usd": acum.costo_total,
        "pct_entregas_puntuales": _numero(acum.porcentaje_entregas_puntuales),
        "pct_jornadas_puntuales": _numero(acum.porcentaje_jornadas_puntuales),
        "retraso_promedio_min": _numero(acum.retraso_promedio_por_entrega),
        "costo_promedio_diario_usd": _numero(acum.costo_promedio_diario),
        "meta": repr(config.meta_jornadas_puntuales),
        "alcanza_meta": "" if meta is None else ("si" if meta else "no"),
        "pids": " ".join(map(str, resultado.pids)),
        "json_sha256": json_sha256, "inicio_local": inicio_local,
        "detalle": " | ".join(resultado.detalle),
    }
    for ruta in config.rutas:
        parcial = acum.rutas.get(ruta.vehiculo_id)
        v = ruta.vehiculo_id
        fila[f"{v}_entregas_puntuales"] = parcial.entregas_puntuales if parcial else 0
        fila[f"{v}_entregas_tardias"] = parcial.entregas_tardias if parcial else 0
        fila[f"{v}_retraso_total_min"] = parcial.retraso_total if parcial else 0
        fila[f"{v}_pct_puntuales"] = _numero(parcial.porcentaje_puntuales if parcial else None)
    return fila


def _numero(valor):
    return "" if valor is None else repr(valor)


# ---- Serie ----

class SerieExperimental:
    """Coordina la serie sobre una AplicacionGUI ya construida."""

    def __init__(self, app, archivo_config, directorio=DIRECTORIO_RESULTADOS,
                 tamanos=TAMANOS_OFICIALES, repeticiones=REPETICIONES_OFICIALES,
                 pausa_ms=PAUSA_ENTRE_MEDICIONES_MS, capturas=False,
                 reemplazar=False, cerrar_al_final=False):
        self.app = app
        self.raiz = app.raiz
        self.archivo_config = Path(archivo_config)
        self.directorio = Path(directorio)
        self.plan = planificar(tamanos, repeticiones)
        self.oficial = (tuple(tamanos) == TAMANOS_OFICIALES
                        and repeticiones == REPETICIONES_OFICIALES)
        self.pausa_ms = pausa_ms
        self.capturas = capturas
        self.reemplazar = reemplazar
        self.cerrar_al_final = cerrar_al_final
        self.serie_id = "serie_" + datetime.now().strftime("%Y%m%d_%H%M%S")
        self.directorio_serie = self.directorio / "series" / self.serie_id
        self.indice = 0
        self.completas = 0
        self.estado = "preparada"
        self._detener_pedido = False
        self._siguiente_id = None
        self._actual = None
        self._inicio_actual = None
        self.mensaje_final = ""

    # -- Inicio --

    def iniciar(self):
        base, sufijo = self.serie_id, 2
        while (self.directorio / "series" / self.serie_id).exists():
            self.serie_id = f"{base}_{sufijo}"
            sufijo += 1
        self.directorio_serie = self.directorio / "series" / self.serie_id
        self.directorio_serie.mkdir(parents=True)
        self.json_sha256 = sha256_archivo(self.archivo_config)
        self.entorno = capturar_entorno(self.raiz, self.archivo_config)
        self._escribir_json(self.directorio_serie / "entorno.json", self.entorno)
        vehiculos = [r.vehiculo_id for r in CargadorConfiguracion.cargar(self.archivo_config).rutas]
        self.columnas = columnas_csv(vehiculos)
        self.archivo_csv = self.directorio_serie / "mediciones.csv"
        with self.archivo_csv.open("w", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, self.columnas).writeheader()
        self._construir_ventana()
        self._traer_al_frente()
        self.app.al_terminar = self._registrar
        self.estado = "ejecutando"
        self._programar_siguiente()

    def _traer_al_frente(self):
        """Mantiene la ventana principal visible y en primer plano.

        En Windows 11 se observó que la GUI en segundo plano tarda hasta el
        doble (ver analisis/diagnostico_gui.py); un usuario que mide observa
        la ventana, así que la serie la mantiene al frente.
        """
        self.raiz.attributes("-topmost", True)
        self.raiz.lift()
        self.raiz.focus_force()

    def _construir_ventana(self):
        self.ventana = tk.Toplevel(self.raiz)
        self.ventana.title("Serie experimental")
        self.ventana.attributes("-topmost", True)
        self.ventana.protocol("WM_DELETE_WINDOW", self.detener)
        marco = ttk.Frame(self.ventana, padding=8)
        marco.grid()
        tipo = "OFICIAL (18 mediciones)" if self.oficial else "de prueba (no oficial)"
        ttk.Label(marco, text=f"{self.serie_id} — serie {tipo}").grid(row=0, column=0, sticky="w")
        self.texto_actual = tk.StringVar(value="Preparando…")
        self.texto_avance = tk.StringVar()
        ttk.Label(marco, textvariable=self.texto_actual, font=("TkDefaultFont", 11, "bold")
                  ).grid(row=1, column=0, sticky="w", pady=4)
        ttk.Label(marco, textvariable=self.texto_avance).grid(row=2, column=0, sticky="w")
        self.boton_detener = ttk.Button(marco, text="Detener serie", command=self.detener)
        self.boton_detener.grid(row=3, column=0, sticky="w", pady=4)
        marco.columnconfigure(0, minsize=640)
        self._actualizar_avance()
        self.ventana.update_idletasks()  # esquina inferior derecha, dentro de la pantalla
        x = self.ventana.winfo_screenwidth() - self.ventana.winfo_reqwidth() - 20
        y = self.ventana.winfo_screenheight() - self.ventana.winfo_reqheight() - 80
        self.ventana.geometry(f"+{max(0, x)}+{max(0, y)}")

    def _actualizar_avance(self):
        self.texto_avance.set(f"Mediciones completas: {self.completas} de {len(self.plan)}")

    # -- Ciclo --

    def _programar_siguiente(self):
        self._siguiente_id = self.raiz.after(self.pausa_ms, self._ejecutar_siguiente)

    def _ejecutar_siguiente(self):
        self._siguiente_id = None
        if self._detener_pedido:
            self._finalizar("detenida")
            return
        if self.indice >= len(self.plan):
            self._finalizar("completa")
            return
        if multiprocessing.active_children():
            self._finalizar("fallida", "quedaron procesos hijos vivos antes de una medición")
            return
        medicion = self.plan[self.indice]
        self._actual = medicion
        self.texto_actual.set(f"Ejecución {medicion.orden} de {len(self.plan)}: "
                              f"{medicion.descripcion}")
        valores = {"dias": medicion.tamano, "semilla": PARAMETROS_OFICIALES["semilla"],
                   "lote": PARAMETROS_OFICIALES["lote"],
                   "probabilidad": PARAMETROS_OFICIALES["probabilidad"],
                   "demora": PARAMETROS_OFICIALES["demora"]}
        if medicion.modo == "multiproceso":
            valores["trabajadores"] = medicion.trabajadores
        for clave, valor in valores.items():
            self.app.variables[clave].set(str(valor))
        self.raiz.focus_force()
        tipo = "experimento oficial" if self.oficial else "medición de prueba"
        self.app.nota_tiempo = (f"{tipo} {medicion.orden}/{len(self.plan)} de "
                                f"{self.serie_id}, medido con la GUI")
        self._inicio_actual = datetime.now().astimezone().isoformat(timespec="seconds")
        boton = (self.app.boton_secuencial if medicion.modo == "secuencial"
                 else self.app.boton_multiproceso)
        boton.invoke()
        if not self.app.ocupada:
            self._finalizar("fallida", "la GUI no inició la medición: "
                            + self.app.mensaje_error.get())

    def _registrar(self, resultado):
        """Callback de la GUI al terminar una ejecución (fuera del tiempo medido)."""
        medicion = self._actual
        if medicion is None:
            return
        self._actual = None
        with self.archivo_csv.open("a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, self.columnas).writerow(
                fila_csv(self.serie_id, medicion, resultado, self._inicio_actual,
                         self.json_sha256))
        if not resultado.completa:
            self._finalizar("detenida" if resultado.estado == "cancelada" else "fallida",
                            f"medición {medicion.orden} {resultado.estado}")
            return
        self.completas += 1
        self.indice += 1
        self._actualizar_avance()
        ultima_de_combinacion = medicion.repeticion == max(m.repeticion for m in self.plan)
        if self.capturas and ultima_de_combinacion:
            self._capturar(f"N{medicion.tamano}_{medicion.modo}_{medicion.trabajadores}t")
        if self.app.cierre_pendiente:
            self._finalizar("detenida", "se cerró la ventana principal")
        else:
            self._programar_siguiente()

    def _capturar(self, nombre):
        """Evidencia tras terminar la medición: ventana principal y ventana de la serie."""
        self.ventana.withdraw()
        capturar_ventana(self.raiz, str(self.directorio_serie / f"gui_{nombre}.png"))
        self.ventana.deiconify()
        self.ventana.update()
        capturar_ventana(self.ventana, str(self.directorio_serie / f"serie_{nombre}.png"))

    def detener(self):
        """Detiene la serie: cancela la medición en curso y no inicia otras."""
        if self.estado != "ejecutando":
            return
        self._detener_pedido = True
        self.texto_actual.set("Deteniendo la serie…")
        if self.app.ocupada:
            self.app.cancelar()
        elif self._siguiente_id is not None:
            self.raiz.after_cancel(self._siguiente_id)
            self._finalizar("detenida")

    # -- Cierre --

    def _finalizar(self, estado, motivo=""):
        if self.estado != "ejecutando":
            return
        self.estado = estado
        self.app.al_terminar = None
        self.app.nota_tiempo = gui.NOTA_TIEMPO_GUI
        resumen = {
            "serie_id": self.serie_id, "oficial": self.oficial, "estado": estado,
            "motivo": motivo, "mediciones_completas": self.completas,
            "mediciones_planificadas": len(self.plan),
            "fin": datetime.now().astimezone().isoformat(timespec="seconds"),
            "parametros": PARAMETROS_OFICIALES, "json_sha256": self.json_sha256,
            "trabajadores_en_secuencial": TRABAJADORES_SECUENCIAL,
            "orden": [asdict(m) for m in self.plan],
        }
        if estado == "completa" and self.oficial:
            resumen["publicacion"] = self._publicar()
        self._escribir_json(self.directorio_serie / "serie.json", resumen)
        self.mensaje_final = (f"Serie {estado}: {self.completas} de {len(self.plan)} "
                              f"mediciones completas. {motivo} {resumen.get('publicacion', '')}")
        print(self.mensaje_final.strip(), flush=True)
        if not self.app.cerrada:
            self.texto_actual.set(f"Serie {estado}")
            self.texto_avance.set(self.mensaje_final.strip())
            self.boton_detener.configure(state="disabled")
            if self.cerrar_al_final and not self.app.cierre_pendiente:
                self.app.solicitar_cierre()

    def _publicar(self):
        """Copia la serie completa a resultados/ sin sobrescribir en silencio."""
        destino = self.directorio / "mediciones.csv"
        relativo = f"{self.directorio.name}/mediciones.csv"  # sin rutas locales del equipo
        if destino.exists() and not self.reemplazar:
            return (f"No se publicó: {relativo} ya existe (use --reemplazar). "
                    f"Los datos quedan en {self.directorio.name}/series/{self.serie_id}.")
        shutil.copyfile(self.archivo_csv, destino)
        shutil.copyfile(self.directorio_serie / "entorno.json", self.directorio / "entorno.json")
        return f"Publicada en {relativo}."

    @staticmethod
    def _escribir_json(ruta, datos):
        ruta.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m distribucion.experimentos",
                                     description="Serie experimental de 18 mediciones con la GUI.")
    parser.add_argument("--config", default=str(ARCHIVO_PREDETERMINADO))
    parser.add_argument("--resultados", default=str(DIRECTORIO_RESULTADOS))
    parser.add_argument("--capturas", action="store_true",
                        help="captura la ventana tras la última repetición de cada combinación")
    parser.add_argument("--reemplazar", action="store_true",
                        help="permite reemplazar resultados/mediciones.csv existente")
    parser.add_argument("--cerrar-al-final", action="store_true")
    parser.add_argument("--tamanos", type=int, nargs="+", default=list(TAMANOS_OFICIALES),
                        help="solo para pruebas; otros valores producen una serie no oficial")
    parser.add_argument("--repeticiones", type=int, default=REPETICIONES_OFICIALES)
    args = parser.parse_args(argv)
    if args.capturas and sys.platform == "win32":
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # coordenadas reales de pantalla
        except (AttributeError, OSError):
            pass
    raiz = tk.Tk()
    app = gui.AplicacionGUI(raiz, args.config)
    serie = SerieExperimental(app, args.config, args.resultados, tuple(args.tamanos),
                              args.repeticiones, capturas=args.capturas,
                              reemplazar=args.reemplazar, cerrar_al_final=args.cerrar_al_final)
    raiz.after(0, serie.iniciar)
    raiz.mainloop()
    if serie.estado == "ejecutando":  # ventana cerrada durante una pausa
        serie._finalizar("detenida", "se cerró la ventana principal")
    return 0 if serie.estado == "completa" else 1


if __name__ == "__main__":
    sys.exit(main())
