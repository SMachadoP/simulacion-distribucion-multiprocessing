"""Acumulación de jornadas e indicadores derivados."""

from dataclasses import dataclass, field


@dataclass
class AcumuladorRuta:
    vehiculo_id: str
    entregas_puntuales: int = 0
    entregas_tardias: int = 0
    retraso_total: int = 0

    @property
    def entregas(self):
        return self.entregas_puntuales + self.entregas_tardias

    @property
    def porcentaje_puntuales(self):
        return _porcentaje(self.entregas_puntuales, self.entregas)


@dataclass
class Acumulador:
    """Conteos y sumas exactos; las medias se calculan al consultarlas.

    Los indicadores devuelven None cuando no hay observaciones.
    """

    jornadas_completadas: int = 0
    jornadas_puntuales: int = 0
    entregas_puntuales: int = 0
    entregas_tardias: int = 0
    retraso_total: int = 0
    costo_total: float = 0
    rutas: dict = field(default_factory=dict)

    def agregar(self, jornada):
        self.jornadas_completadas += 1
        self.jornadas_puntuales += jornada.todas_puntuales
        self.entregas_puntuales += jornada.entregas_puntuales
        self.entregas_tardias += jornada.entregas_tardias
        self.retraso_total += jornada.retraso_total
        self.costo_total += jornada.costo
        for resultado in jornada.rutas:
            ruta = self.rutas.setdefault(
                resultado.vehiculo_id, AcumuladorRuta(resultado.vehiculo_id)
            )
            ruta.entregas_puntuales += resultado.entregas_puntuales
            ruta.entregas_tardias += resultado.entregas_tardias
            ruta.retraso_total += resultado.retraso_total

    @property
    def entregas(self):
        return self.entregas_puntuales + self.entregas_tardias

    @property
    def porcentaje_entregas_puntuales(self):
        return _porcentaje(self.entregas_puntuales, self.entregas)

    @property
    def porcentaje_jornadas_puntuales(self):
        return _porcentaje(self.jornadas_puntuales, self.jornadas_completadas)

    @property
    def retraso_promedio_por_entrega(self):
        return _media(self.retraso_total, self.entregas)

    @property
    def costo_promedio_diario(self):
        return _media(self.costo_total, self.jornadas_completadas)

    def alcanza_meta(self, meta):
        """True/False según la fracción de jornadas puntuales; None sin datos."""
        if self.jornadas_completadas == 0:
            return None
        return self.jornadas_puntuales / self.jornadas_completadas >= meta


def _porcentaje(parte, total):
    return None if total == 0 else 100 * parte / total


def _media(suma, cantidad):
    return None if cantidad == 0 else suma / cantidad
