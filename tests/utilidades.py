"""Apoyos de prueba: generadores controlados y configuración pequeña."""

import os
import random
from pathlib import Path

from distribucion.configuracion import Configuracion, Parada, Ruta
from distribucion.jornada import SimuladorJornada

JSON_ORIGINAL = Path(__file__).resolve().parent.parent / "caso_distribucion.json"


class GeneradorGuionado:
    """Entrega valores preestablecidos y exige el orden y los argumentos de cada sorteo."""

    def __init__(self, guion):
        self.guion = list(guion)
        self.posicion = 0

    def _siguiente(self, nombre, args):
        assert self.posicion < len(self.guion), f"sorteo inesperado {nombre}{args}"
        esperado = self.guion[self.posicion]
        assert esperado[:2] == (nombre, args), (
            f"sorteo {self.posicion}: se esperaba {esperado[:2]} y llegó {(nombre, args)}"
        )
        self.posicion += 1
        return esperado[2]

    def randint(self, a, b):
        return self._siguiente("randint", (a, b))

    def random(self):
        return self._siguiente("random", ())

    @property
    def agotado(self):
        return self.posicion == len(self.guion)


class GeneradorRegistrado:
    """Envuelve un random.Random real y registra el tipo de cada sorteo.

    Delega en lugar de heredar: sobrescribir random() en una subclase de
    random.Random cambia el algoritmo interno de randint.
    """

    def __init__(self, semilla):
        self._rng = random.Random(semilla)
        self.llamadas = []

    def randint(self, a, b):
        self.llamadas.append("randint")
        return self._rng.randint(a, b)

    def random(self):
        self.llamadas.append("random")
        return self._rng.random()


def configuracion_pequena():
    """V1 con 4 paradas y V2 con 1; viajes 0-200 min; resto con valores del caso."""
    def parada(cliente, origen):
        return Parada(cliente, origen, 0, 200)

    return Configuracion(
        hora_salida=8 * 60, hora_limite=12 * 60,
        descarga_min=10, descarga_max=20,
        probabilidad_incidente=0.10, demora_incidente=20,
        costo_vehiculo=60, penalizacion_tardia=15,
        meta_jornadas_puntuales=0.95,
        dias=1, semilla_base=2026, trabajadores=2, tamano_lote=100,
        rutas=(
            Ruta("V1", (parada("R01", "DEP"), parada("R02", "R01"),
                        parada("R03", "R02"), parada("R04", "R03"))),
            Ruta("V2", (parada("R05", "DEP"),)),
        ),
    )


class SimuladorQueFalla(SimuladorJornada):
    """Lanza una excepción controlada al simular la jornada 15."""

    def simular(self, id_dia, rng=None):
        if id_dia == 15:
            raise ValueError("fallo controlado en la jornada 15")
        return super().simular(id_dia, rng)


class SimuladorQueAborta(SimuladorJornada):
    """Termina el proceso sin mensajes al llegar a la jornada 15 (salida inesperada)."""

    def simular(self, id_dia, rng=None):
        if id_dia == 15:
            os._exit(3)
        return super().simular(id_dia, rng)
