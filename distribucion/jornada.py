"""Simulación de una jornada completa (todos los vehículos)."""

import random
from dataclasses import dataclass


@dataclass(frozen=True)
class ResultadoRuta:
    vehiculo_id: str
    horas_fin: tuple  # minutos desde la medianoche, una por entrega
    retrasos: tuple   # minutos de retraso, 0 si fue puntual

    @property
    def entregas_puntuales(self):
        return sum(1 for retraso in self.retrasos if retraso == 0)

    @property
    def entregas_tardias(self):
        return len(self.retrasos) - self.entregas_puntuales

    @property
    def retraso_total(self):
        return sum(self.retrasos)


@dataclass(frozen=True)
class ResultadoJornada:
    id_dia: int
    rutas: tuple
    costo: float

    @property
    def entregas_puntuales(self):
        return sum(ruta.entregas_puntuales for ruta in self.rutas)

    @property
    def entregas_tardias(self):
        return sum(ruta.entregas_tardias for ruta in self.rutas)

    @property
    def retraso_total(self):
        return sum(ruta.retraso_total for ruta in self.rutas)

    @property
    def todas_puntuales(self):
        return self.entregas_tardias == 0


class SimuladorJornada:
    """Simula una jornada; no depende de procesos ni de interfaz gráfica."""

    def __init__(self, configuracion):
        self.configuracion = configuracion

    def simular(self, id_dia, rng=None):
        """Simula la jornada `id_dia`.

        Sin `rng` usa random.Random(semilla_base + id_dia). El parámetro
        permite inyectar un generador controlado en las pruebas.
        """
        config = self.configuracion
        if rng is None:
            rng = random.Random(config.semilla_base + id_dia)
        resultados = [self._simular_ruta(ruta, rng) for ruta in config.rutas]
        tardias = sum(r.entregas_tardias for r in resultados)
        costo = config.costo_fijo_diario + config.penalizacion_tardia * tardias
        return ResultadoJornada(id_dia, tuple(resultados), costo)

    def _simular_ruta(self, ruta, rng):
        config = self.configuracion
        reloj = config.hora_salida
        horas_fin = []
        retrasos = []
        for parada in ruta.paradas:
            viaje = rng.randint(parada.viaje_min, parada.viaje_max)
            hay_incidente = rng.random() < config.probabilidad_incidente
            descarga = rng.randint(config.descarga_min, config.descarga_max)
            reloj += viaje + descarga
            if hay_incidente:
                reloj += config.demora_incidente
            horas_fin.append(reloj)
            retrasos.append(max(0, reloj - config.hora_limite))
        return ResultadoRuta(ruta.vehiculo_id, tuple(horas_fin), tuple(retrasos))
