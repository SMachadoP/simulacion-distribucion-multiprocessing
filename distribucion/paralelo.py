"""Coordinación multiproceso explícita: Process, dos Queue, Event y centinelas.

El proceso principal reparte lotes de identificadores de jornada; cada
trabajador simula sus jornadas localmente con SimuladorJornada y devuelve un
Acumulador por lote. La consolidación ocurre solo en el proceso principal.
"""

import multiprocessing
import os
import queue
import time
import traceback
from dataclasses import dataclass

from .jornada import SimuladorJornada
from .resultados import (
    ESTADO_CANCELADA, ESTADO_COMPLETADA, ESTADO_FALLIDA, Acumulador,
    ResultadoEjecucion,
)

METODO_INICIO = "spawn"
ESPERA_TAREA_S = 0.1
# Lotes despachados y aún sin resultado, por trabajador. Debe cubrir el trabajo
# de un trabajador entre dos callbacks de la GUI (~10-16 ms); un lote de 100
# jornadas tarda ~2-3 ms, así que con 2 lotes los trabajadores quedaban ociosos.
LOTES_EN_VUELO_POR_TRABAJADOR = 8
LIMITE_CIERRE_S = 30.0


# ---- Mensajes (todos serializables con pickle) ----

@dataclass(frozen=True)
class Tarea:
    """Lote de jornadas [inicio, fin)."""
    id_lote: int
    inicio: int
    fin: int

    @property
    def tamano(self):
        return self.fin - self.inicio


@dataclass(frozen=True)
class FinTareas:
    """Centinela: no habrá más tareas para el trabajador que lo reciba."""


@dataclass(frozen=True)
class ResultadoLote:
    """Jornadas [inicio, inicio + completadas) de un lote; puede ser parcial si se canceló."""
    id_lote: int
    trabajador: int
    pid: int
    inicio: int
    completadas: int
    acumulador: Acumulador


@dataclass(frozen=True)
class ErrorTrabajador:
    trabajador: int
    pid: int
    id_lote: int | None
    mensaje: str
    traza: str


@dataclass(frozen=True)
class SalidaTrabajador:
    """Confirmación de salida ordenada; es el último mensaje del trabajador."""
    trabajador: int
    pid: int
    lotes_procesados: int


# ---- Trabajador ----

def ejecutar_trabajador(numero, configuracion, cola_tareas, cola_resultados,
                        evento_cancelar, clase_simulador=SimuladorJornada):
    """Entrada de cada proceso trabajador.

    Es una función de módulo porque el método spawn importa el destino del
    proceso por nombre en un intérprete nuevo.
    """
    pid = os.getpid()
    lotes = 0
    lote_actual = None
    try:
        simulador = clase_simulador(configuracion)
        while not evento_cancelar.is_set():
            try:
                tarea = cola_tareas.get(timeout=ESPERA_TAREA_S)
            except queue.Empty:
                continue
            if isinstance(tarea, FinTareas):
                break
            lote_actual = tarea.id_lote
            cola_resultados.put(
                _procesar_lote(tarea, simulador, evento_cancelar, numero, pid)
            )
            lotes += 1
            lote_actual = None
    except KeyboardInterrupt:
        pass  # Ctrl+C en terminal: se trata como cancelación.
    except Exception as error:
        cola_resultados.put(ErrorTrabajador(
            numero, pid, lote_actual, f"{type(error).__name__}: {error}",
            traceback.format_exc(),
        ))
        raise SystemExit(1)
    cola_resultados.put(SalidaTrabajador(numero, pid, lotes))


def _procesar_lote(tarea, simulador, evento_cancelar, numero, pid):
    acumulador = Acumulador()
    for id_dia in range(tarea.inicio, tarea.fin):
        if evento_cancelar.is_set():
            break
        acumulador.agregar(simulador.simular(id_dia))
    return ResultadoLote(tarea.id_lote, numero, pid, tarea.inicio,
                         acumulador.jornadas_completadas, acumulador)


# ---- Consolidación en el proceso principal ----

class ConsolidadorLotes:
    """Une acumuladores de lotes y detecta duplicados, faltantes e inconsistencias."""

    def __init__(self, dias, entregas_por_jornada):
        self.dias = dias
        self.entregas_por_jornada = entregas_por_jornada
        self.acumulador = Acumulador()
        self.lotes_recibidos = {}
        self._despachados = {}
        self._marcas = bytearray(dias)

    def registrar_despacho(self, tarea):
        if tarea.id_lote in self._despachados:
            raise ValueError(f"Lote {tarea.id_lote} despachado dos veces")
        self._despachados[tarea.id_lote] = tarea

    def registrar_resultado(self, resultado):
        """Consolida el lote o devuelve el problema encontrado (sin consolidar)."""
        tarea = self._despachados.get(resultado.id_lote)
        if tarea is None:
            return f"Resultado del lote {resultado.id_lote}, que nunca se despachó"
        if resultado.id_lote in self.lotes_recibidos:
            return f"Resultado duplicado del lote {resultado.id_lote}"
        acum = resultado.acumulador
        if (resultado.inicio != tarea.inicio
                or not 0 <= resultado.completadas <= tarea.tamano
                or acum.jornadas_completadas != resultado.completadas
                or acum.entregas != resultado.completadas * self.entregas_por_jornada):
            return (f"Cantidades inconsistentes en el lote {resultado.id_lote}: "
                    f"{resultado.completadas} jornadas, {acum.entregas} entregas")
        fin = resultado.inicio + resultado.completadas
        if any(self._marcas[resultado.inicio:fin]):
            return f"Jornadas repetidas en el lote {resultado.id_lote}"
        self._marcas[resultado.inicio:fin] = b"\x01" * resultado.completadas
        self.lotes_recibidos[resultado.id_lote] = resultado
        self.acumulador.combinar(acum)
        return None

    @property
    def jornadas_completadas(self):
        return self.acumulador.jornadas_completadas

    def dias_completados(self):
        return (d for d, marca in enumerate(self._marcas) if marca)

    def problemas_de_completitud(self):
        problemas = []
        faltantes = self.dias - sum(self._marcas)
        if faltantes:
            problemas.append(f"Faltan {faltantes} jornadas por consolidar")
        sin_resultado = self._despachados.keys() - self.lotes_recibidos.keys()
        if sin_resultado:
            problemas.append(f"Lotes sin resultado: {sorted(sin_resultado)[:10]}")
        incompletos = [r.id_lote for r in self.lotes_recibidos.values()
                       if r.completadas != self._despachados[r.id_lote].tamano]
        if incompletos:
            problemas.append(f"Lotes incompletos: {sorted(incompletos)[:10]}")
        if self.acumulador.jornadas_completadas != self.dias:
            problemas.append("El total consolidado no coincide con las jornadas solicitadas")
        return problemas


# ---- Coordinador ----

@dataclass
class InfoTrabajador:
    numero: int
    pid: int
    pid_reportado: int | None = None
    lotes: int = 0
    finalizado: bool = False
    exitcode: int | None = None
    error: str | None = None

    @property
    def descripcion(self):
        if self.exitcode is not None:
            estado = f"terminó (exitcode {self.exitcode})"
        elif self.error:
            estado = "falló"
        elif self.finalizado:
            estado = "confirmó salida"
        else:
            estado = "activo"
        return f"Trabajador {self.numero}: PID {self.pid}, lotes {self.lotes}, {estado}"


class CoordinadorMultiproceso:
    """Coordina trabajadores sin bloquear: la GUI llama a avanzar() desde after().

    Cada llamada a avanzar() hace un trabajo acotado: despacha lotes hasta
    llenar una ventana pequeña, lee como máximo `max_mensajes` y, cuando
    todos los trabajadores confirmaron su salida, cierra procesos y colas.
    """

    def __init__(self, configuracion, clase_simulador=SimuladorJornada,
                 limite_cierre_s=LIMITE_CIERRE_S):
        self.configuracion = configuracion
        self.clase_simulador = clase_simulador
        self.limite_cierre_s = limite_cierre_s
        self.estado = "preparada"
        self.problemas = []
        self.trabajadores = []
        self._cancelado = False
        self._consolidador = ConsolidadorLotes(
            configuracion.dias, configuracion.entregas_por_jornada)
        self._segundos = 0.0

    # -- Ciclo de vida --

    def iniciar(self):
        self._inicio = time.perf_counter()
        contexto = multiprocessing.get_context(METODO_INICIO)
        self._cola_tareas = contexto.Queue()
        self._cola_resultados = contexto.Queue()
        self._evento_cancelar = contexto.Event()
        self._lotes = self._planificar_lotes()
        self._siguiente = next(self._lotes, None)
        self._en_vuelo = 0
        self._centinelas_enviados = False
        self._procesos = []
        self.estado = "ejecutando"
        for numero in range(1, self.configuracion.trabajadores + 1):
            proceso = contexto.Process(
                target=ejecutar_trabajador,
                args=(numero, self.configuracion, self._cola_tareas,
                      self._cola_resultados, self._evento_cancelar,
                      self.clase_simulador),
                name=f"trabajador-{numero}",
            )
            proceso.start()
            self._procesos.append(proceso)
            self.trabajadores.append(InfoTrabajador(numero, proceso.pid))

    def avanzar(self, espera=0.0, max_mensajes=100):
        if self.estado not in ("ejecutando", "cerrando"):
            return
        if self.estado == "ejecutando":
            self._despachar()
        if self._recibir(espera, max_mensajes):
            self._revisar_procesos()
        if self.estado == "ejecutando":
            self._despachar()  # repone de inmediato los lotes cuyo resultado llegó
        if self.estado == "ejecutando" and all(t.finalizado for t in self.trabajadores):
            self.estado = "cerrando"
            self._inicio_cierre = time.perf_counter()
        if self.estado == "cerrando":
            self._intentar_cerrar()

    def cancelar(self):
        if self.estado == "ejecutando":
            self._cancelado = True
            self._detener()

    def ejecutar(self, espera=0.05):
        """Ejecución completa para terminal y pruebas (bloquea al llamador)."""
        self.iniciar()
        while not self.terminada:
            try:
                self.avanzar(espera=espera)
            except KeyboardInterrupt:
                self.cancelar()
        return self.resultado()

    @property
    def terminada(self):
        return self.estado in (ESTADO_COMPLETADA, ESTADO_CANCELADA, ESTADO_FALLIDA)

    @property
    def jornadas_completadas(self):
        return self._consolidador.jornadas_completadas

    @property
    def consolidador(self):
        return self._consolidador

    def resultado(self):
        return ResultadoEjecucion(
            configuracion=self.configuracion,
            acumulador=self._consolidador.acumulador,
            segundos=self._segundos,
            jornadas_solicitadas=self.configuracion.dias,
            modo="multiproceso",
            estado=self.estado if self.terminada else "en curso",
            trabajadores=self.configuracion.trabajadores,
            pids=tuple(t.pid for t in self.trabajadores),
            detalle=tuple(self.problemas),
        )

    # -- Pasos internos --

    def _planificar_lotes(self):
        dias, tamano = self.configuracion.dias, self.configuracion.tamano_lote
        for id_lote, inicio in enumerate(range(0, dias, tamano)):
            yield Tarea(id_lote, inicio, min(inicio + tamano, dias))

    def _despachar(self):
        ventana = LOTES_EN_VUELO_POR_TRABAJADOR * self.configuracion.trabajadores
        while self._siguiente is not None and self._en_vuelo < ventana:
            self._consolidador.registrar_despacho(self._siguiente)
            self._cola_tareas.put(self._siguiente)
            self._en_vuelo += 1
            self._siguiente = next(self._lotes, None)
        if self._siguiente is None:
            self._enviar_centinelas()

    def _enviar_centinelas(self):
        if not self._centinelas_enviados:
            for _ in self._procesos:
                self._cola_tareas.put(FinTareas())
            self._centinelas_enviados = True

    def _recibir(self, espera, max_mensajes):
        """Procesa mensajes; devuelve True si la cola quedó momentáneamente vacía."""
        for indice in range(max_mensajes):
            try:
                if indice == 0 and espera > 0:
                    mensaje = self._cola_resultados.get(timeout=espera)
                else:
                    mensaje = self._cola_resultados.get_nowait()
            except queue.Empty:
                return True
            self._procesar_mensaje(mensaje)
        return False

    def _procesar_mensaje(self, mensaje):
        numero = getattr(mensaje, "trabajador", None)
        if not isinstance(numero, int) or not 1 <= numero <= len(self.trabajadores):
            self._fallar(f"Mensaje no reconocido: {mensaje!r}")
            return
        info = self.trabajadores[numero - 1]
        info.pid_reportado = mensaje.pid
        if isinstance(mensaje, ResultadoLote):
            self._en_vuelo -= 1
            problema = self._consolidador.registrar_resultado(mensaje)
            if problema:
                self._fallar(problema)
            else:
                info.lotes += 1
        elif isinstance(mensaje, ErrorTrabajador):
            info.finalizado = True
            info.error = mensaje.mensaje
            lote = "" if mensaje.id_lote is None else f" en el lote {mensaje.id_lote}"
            self._fallar(f"Trabajador {numero} (PID {mensaje.pid}) falló{lote}: "
                         f"{mensaje.mensaje}")
        elif isinstance(mensaje, SalidaTrabajador):
            info.finalizado = True
            if mensaje.lotes_procesados != info.lotes:
                self._fallar(f"Trabajador {numero} informó {mensaje.lotes_procesados} "
                             f"lotes y se recibieron {info.lotes}")
        else:
            self._fallar(f"Mensaje no reconocido: {mensaje!r}")

    def _revisar_procesos(self):
        """Detecta trabajadores que murieron sin enviar confirmación ni error.

        Un trabajador puede enviar su confirmación y terminar entre la consulta
        a la cola y esta revisión. Por eso primero se fija qué trabajadores se
        observaron terminados y después se leen los mensajes pendientes: un
        proceso escribe todos sus mensajes en la tubería antes de salir, así que
        tras observarlo terminado su confirmación o error ya es legible. Solo
        los observados que siguen sin confirmar se declaran fallidos; si otro
        termina durante la lectura, se revisa en el siguiente callback.

        La lectura adicional está acotada: mientras dura no se despachan lotes,
        así que solo pueden llegar un resultado por lote en vuelo y un mensaje
        final por trabajador. Si aun así la cola no queda vacía, la decisión se
        pospone al siguiente callback en lugar de declarar un fallo prematuro.
        """
        terminados = [(info, proceso)
                      for info, proceso in zip(self.trabajadores, self._procesos)
                      if not info.finalizado and not proceso.is_alive()]
        if not terminados:
            return
        if not self._recibir(0, self._en_vuelo + len(self.trabajadores) + 1):
            return
        for info, proceso in terminados:
            if not info.finalizado:
                info.finalizado = True
                info.exitcode = proceso.exitcode
                self._fallar(f"Trabajador {info.numero} (PID {info.pid}) terminó "
                             f"inesperadamente con exitcode {proceso.exitcode}")

    def _fallar(self, problema):
        self.problemas.append(problema)
        if self.estado == "ejecutando":
            self._detener()

    def _detener(self):
        """Corta el despacho y pide a los trabajadores que terminen."""
        self._evento_cancelar.set()
        self._siguiente = None
        self._enviar_centinelas()
        self.estado = "cerrando"
        self._inicio_cierre = time.perf_counter()

    def _intentar_cerrar(self):
        vencido = time.perf_counter() - self._inicio_cierre > self.limite_cierre_s
        if not all(t.finalizado for t in self.trabajadores):
            if vencido:
                self._forzar_cierre()
            return
        for proceso in self._procesos:
            proceso.join(timeout=0)
        if any(p.exitcode is None for p in self._procesos):
            if vencido:
                self._forzar_cierre()
            return
        while not self._recibir(0, 1000):
            pass
        for info, proceso in zip(self.trabajadores, self._procesos):
            info.exitcode = proceso.exitcode
            if proceso.exitcode != 0 and info.error is None:
                self.problemas.append(f"Trabajador {info.numero} terminó con "
                                      f"exitcode {proceso.exitcode}")
            proceso.close()
        self._cerrar_colas()
        if self.problemas:
            self.estado = ESTADO_FALLIDA
        elif self._cancelado:
            self.estado = ESTADO_CANCELADA
        else:
            self.problemas.extend(self._consolidador.problemas_de_completitud())
            self.estado = ESTADO_FALLIDA if self.problemas else ESTADO_COMPLETADA
        self._segundos = time.perf_counter() - self._inicio

    def _cerrar_colas(self):
        """Cierra ambas colas e incluye la espera de sus hilos internos.

        En una ejecución normal cada trabajador consumió todos sus lotes y su
        centinela, así que join_thread() termina sin bloquear. Solo si se
        detuvo la ejecución (cancelación o fallo) la cola de tareas puede
        conservar lotes o centinelas que ya nadie leerá: entonces se
        abandonan con cancel_join_thread() para no esperar indefinidamente.
        Esa cola nunca transporta resultados, por lo que no se pierden jornadas.
        """
        if self._evento_cancelar.is_set():
            self._cola_tareas.cancel_join_thread()
        self._cola_tareas.close()
        self._cola_tareas.join_thread()
        self._cola_resultados.close()
        self._cola_resultados.join_thread()

    def _forzar_cierre(self):
        """Último recurso si un trabajador no responde dentro del límite."""
        for info, proceso in zip(self.trabajadores, self._procesos):
            if proceso.is_alive():
                proceso.terminate()
                proceso.join(timeout=5)
                info.finalizado = True
                self.problemas.append(f"Trabajador {info.numero} (PID {info.pid}) no "
                                      "respondió y se forzó su terminación")
            elif not info.finalizado:
                info.finalizado = True
                self.problemas.append(f"Trabajador {info.numero} terminó sin confirmar")
