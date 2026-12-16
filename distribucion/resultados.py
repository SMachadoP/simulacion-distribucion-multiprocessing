"""Acumulación de jornadas, indicadores y resultados de una ejecución."""

from dataclasses import dataclass, field, replace

ESTADO_COMPLETADA = "completada"
ESTADO_CANCELADA = "cancelada"
ESTADO_FALLIDA = "fallida"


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

    def combinar(self, otro):
        """Suma los conteos de otro acumulador (por ejemplo, el de un lote)."""
        self.jornadas_completadas += otro.jornadas_completadas
        self.jornadas_puntuales += otro.jornadas_puntuales
        self.entregas_puntuales += otro.entregas_puntuales
        self.entregas_tardias += otro.entregas_tardias
        self.retraso_total += otro.retraso_total
        self.costo_total += otro.costo_total
        for vehiculo_id, parcial in otro.rutas.items():
            ruta = self.rutas.setdefault(vehiculo_id, AcumuladorRuta(vehiculo_id))
            ruta.entregas_puntuales += parcial.entregas_puntuales
            ruta.entregas_tardias += parcial.entregas_tardias
            ruta.retraso_total += parcial.retraso_total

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


@dataclass(frozen=True)
class ResultadoEjecucion:
    """Resultado consolidado de una ejecución secuencial o multiproceso."""

    configuracion: object
    acumulador: Acumulador
    segundos: float
    jornadas_solicitadas: int
    modo: str = "secuencial"
    estado: str = ESTADO_COMPLETADA
    trabajadores: int | None = None
    pids: tuple = ()
    detalle: tuple = ()

    @property
    def completa(self):
        return (self.estado == ESTADO_COMPLETADA
                and self.acumulador.jornadas_completadas == self.jornadas_solicitadas)

    @property
    def multiproceso(self):
        return self.modo == "multiproceso"

    def es_comparable_con(self, otro):
        """Misma configuración salvo modo y trabajadores.

        El lote se exige igual solo entre dos ejecuciones multiproceso,
        porque en modo secuencial no se utiliza.
        """
        if self.multiproceso and otro.multiproceso:
            if self.configuracion.tamano_lote != otro.configuracion.tamano_lote:
                return False
        return _sin_reparto(self.configuracion) == _sin_reparto(otro.configuracion)


def aceleramiento(secuencial, paralelo):
    """Devuelve (S, E, None) o (None, None, motivo) si no es válido calcularlo."""
    if secuencial is None or paralelo is None:
        return None, None, "falta una ejecución secuencial o multiproceso"
    if not (secuencial.completa and paralelo.completa):
        return None, None, "una de las ejecuciones no está completa"
    if not secuencial.es_comparable_con(paralelo):
        return None, None, "las configuraciones no son equivalentes"
    if paralelo.segundos <= 0:
        return None, None, "tiempo paralelo no válido"
    s = secuencial.segundos / paralelo.segundos
    return s, s / paralelo.trabajadores, None


def _sin_reparto(configuracion):
    return replace(configuracion, trabajadores=1, tamano_lote=1)


def _porcentaje(parte, total):
    return None if total == 0 else 100 * parte / total


def _media(suma, cantidad):
    return None if cantidad == 0 else suma / cantidad
