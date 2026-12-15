"""Ejecución secuencial de N jornadas."""

import time
from dataclasses import dataclass

from .jornada import SimuladorJornada
from .resultados import Acumulador


@dataclass(frozen=True)
class EjecucionSecuencial:
    configuracion: object
    acumulador: Acumulador
    segundos: float
    jornadas_solicitadas: int
    modo: str = "secuencial"


class EjecutorSecuencial:
    def __init__(self, configuracion):
        self.configuracion = configuracion

    def ejecutar(self):
        """Mide preparación, cálculo y consolidación con perf_counter."""
        inicio = time.perf_counter()
        simulador = SimuladorJornada(self.configuracion)
        acumulador = Acumulador()
        for id_dia in range(self.configuracion.dias):
            acumulador.agregar(simulador.simular(id_dia))
        segundos = time.perf_counter() - inicio
        return EjecucionSecuencial(
            self.configuracion, acumulador, segundos, self.configuracion.dias
        )
