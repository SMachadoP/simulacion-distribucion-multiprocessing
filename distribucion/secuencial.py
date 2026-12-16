"""Ejecución secuencial de N jornadas, completa o por bloques."""

import time

from .jornada import SimuladorJornada
from .resultados import (
    ESTADO_CANCELADA, ESTADO_COMPLETADA, Acumulador, ResultadoEjecucion,
)

PRESUPUESTO_BLOQUE_S = 0.04
_JORNADAS_ENTRE_CONSULTAS_DE_RELOJ = 50


class EjecutorSecuencial:
    """Ejecuta las jornadas en el proceso actual, sin trabajadores.

    `ejecutar()` procesa todo de una vez (terminal). La GUI llama a
    `iniciar()` y luego a `avanzar()` desde after(): cada llamada calcula
    jornadas durante, como máximo, `presupuesto_s` segundos.
    """

    def __init__(self, configuracion, presupuesto_s=PRESUPUESTO_BLOQUE_S):
        self.configuracion = configuracion
        self.presupuesto_s = presupuesto_s
        self.estado = "preparada"
        self._acumulador = Acumulador()
        self._siguiente = 0
        self._inicio = None
        self._segundos = 0.0

    def iniciar(self):
        self._inicio = time.perf_counter()
        self._simulador = SimuladorJornada(self.configuracion)
        self._acumulador = Acumulador()
        self._siguiente = 0
        self.estado = "ejecutando"

    def avanzar(self, presupuesto_s=None):
        if self.estado != "ejecutando":
            return
        presupuesto = self.presupuesto_s if presupuesto_s is None else presupuesto_s
        limite = time.perf_counter() + presupuesto
        dias = self.configuracion.dias
        while self._siguiente < dias:
            self._acumulador.agregar(self._simulador.simular(self._siguiente))
            self._siguiente += 1
            if (self._siguiente % _JORNADAS_ENTRE_CONSULTAS_DE_RELOJ == 0
                    and time.perf_counter() >= limite):
                break
        if self._siguiente == dias:
            self._finalizar(ESTADO_COMPLETADA)

    def cancelar(self):
        if self.estado == "ejecutando":
            self._finalizar(ESTADO_CANCELADA)

    def ejecutar(self):
        """Ejecución completa sin pausas; mide preparación, cálculo y consolidación."""
        self.iniciar()
        self.avanzar(presupuesto_s=float("inf"))
        return self.resultado()

    @property
    def terminada(self):
        return self.estado in (ESTADO_COMPLETADA, ESTADO_CANCELADA)

    @property
    def jornadas_completadas(self):
        return self._acumulador.jornadas_completadas

    def resultado(self):
        return ResultadoEjecucion(
            configuracion=self.configuracion,
            acumulador=self._acumulador,
            segundos=self._segundos,
            jornadas_solicitadas=self.configuracion.dias,
            modo="secuencial",
            estado=self.estado,
        )

    def _finalizar(self, estado):
        self._segundos = time.perf_counter() - self._inicio
        self.estado = estado
