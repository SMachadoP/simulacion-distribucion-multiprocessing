"""Configuración del caso: modelos inmutables y carga validada desde JSON."""

import json
import math
import re
from dataclasses import dataclass, replace
from pathlib import Path

ID_DEPOSITO = "DEP"
VEHICULOS_DEL_CASO = 2
PARADAS_POR_RUTA_DEL_CASO = 6

_PATRON_HORA = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ErrorConfiguracion(Exception):
    """Archivo ausente, JSON mal formado o datos que incumplen el caso."""


def _entero(valor, nombre, minimo=None):
    if isinstance(valor, bool) or not isinstance(valor, int):
        raise ErrorConfiguracion(f"{nombre} debe ser un entero, no {valor!r}")
    if minimo is not None and valor < minimo:
        raise ErrorConfiguracion(f"{nombre} debe ser >= {minimo}, no {valor}")
    return valor


def _numero(valor, nombre, minimo=None, maximo=None):
    if isinstance(valor, bool) or not isinstance(valor, (int, float)):
        raise ErrorConfiguracion(f"{nombre} debe ser numérico, no {valor!r}")
    if not math.isfinite(valor):
        raise ErrorConfiguracion(f"{nombre} debe ser finito, no {valor!r}")
    if minimo is not None and valor < minimo:
        raise ErrorConfiguracion(f"{nombre} debe ser >= {minimo}, no {valor}")
    if maximo is not None and valor > maximo:
        raise ErrorConfiguracion(f"{nombre} debe ser <= {maximo}, no {valor}")
    return valor


def _identificador(valor, nombre):
    if not isinstance(valor, str) or not valor.strip():
        raise ErrorConfiguracion(f"{nombre} debe ser un texto no vacío")
    return valor


def _rango(minimo, maximo, nombre):
    _entero(minimo, f"{nombre}_min", 0)
    _entero(maximo, f"{nombre}_max", 0)
    if minimo > maximo:
        raise ErrorConfiguracion(
            f"{nombre}: el mínimo ({minimo}) supera el máximo ({maximo})"
        )


def convertir_hora(texto, nombre):
    """Convierte 'HH:MM' a minutos desde la medianoche."""
    coincidencia = _PATRON_HORA.match(texto) if isinstance(texto, str) else None
    if coincidencia is None:
        raise ErrorConfiguracion(f"{nombre} debe tener formato HH:MM, no {texto!r}")
    return int(coincidencia.group(1)) * 60 + int(coincidencia.group(2))


def formatear_hora(minutos):
    return f"{minutos // 60:02d}:{minutos % 60:02d}"


@dataclass(frozen=True)
class Parada:
    cliente_id: str
    origen_id: str
    viaje_min: int
    viaje_max: int

    def __post_init__(self):
        _identificador(self.cliente_id, "cliente_id")
        _identificador(self.origen_id, "origen_id")
        _rango(self.viaje_min, self.viaje_max, f"viaje de {self.cliente_id}")


@dataclass(frozen=True)
class Ruta:
    vehiculo_id: str
    paradas: tuple

    def __post_init__(self):
        _identificador(self.vehiculo_id, "vehiculo_id")
        if not self.paradas:
            raise ErrorConfiguracion(f"La ruta {self.vehiculo_id} no tiene paradas")
        origen_esperado = ID_DEPOSITO
        for parada in self.paradas:
            if parada.origen_id != origen_esperado:
                raise ErrorConfiguracion(
                    f"Ruta {self.vehiculo_id}: {parada.cliente_id} parte de "
                    f"{parada.origen_id} y se esperaba {origen_esperado}"
                )
            origen_esperado = parada.cliente_id


@dataclass(frozen=True)
class Configuracion:
    """Parámetros del caso. Tiempos en minutos desde la medianoche."""

    hora_salida: int
    hora_limite: int
    descarga_min: int
    descarga_max: int
    probabilidad_incidente: float
    demora_incidente: int
    costo_vehiculo: float
    penalizacion_tardia: float
    meta_jornadas_puntuales: float
    dias: int
    semilla_base: int
    trabajadores: int
    tamano_lote: int
    rutas: tuple

    def __post_init__(self):
        _entero(self.hora_salida, "hora_salida", 0)
        _entero(self.hora_limite, "hora_limite", 0)
        if self.hora_limite <= self.hora_salida:
            raise ErrorConfiguracion("hora_limite debe ser posterior a hora_salida")
        _rango(self.descarga_min, self.descarga_max, "descarga")
        _numero(self.probabilidad_incidente, "probabilidad_incidente", 0, 1)
        _entero(self.demora_incidente, "demora_incidente_minutos", 0)
        _numero(self.costo_vehiculo, "costo_vehiculo_usd", 0)
        _numero(self.penalizacion_tardia, "penalizacion_entrega_tardia_usd", 0)
        _numero(self.meta_jornadas_puntuales, "meta_jornadas_puntuales", 0, 1)
        _entero(self.dias, "dias", 1)
        _entero(self.semilla_base, "semilla_base", 0)
        _entero(self.trabajadores, "trabajadores", 1)
        _entero(self.tamano_lote, "tamano_lote", 1)
        if not self.rutas:
            raise ErrorConfiguracion("Se requiere al menos una ruta")
        ids_vehiculo = [ruta.vehiculo_id for ruta in self.rutas]
        if len(set(ids_vehiculo)) != len(ids_vehiculo):
            raise ErrorConfiguracion("Hay vehiculo_id repetidos")
        clientes = [p.cliente_id for ruta in self.rutas for p in ruta.paradas]
        if len(set(clientes)) != len(clientes) or ID_DEPOSITO in clientes:
            raise ErrorConfiguracion("Los clientes deben ser distintos entre sí")

    @property
    def entregas_por_jornada(self):
        return sum(len(ruta.paradas) for ruta in self.rutas)

    @property
    def costo_fijo_diario(self):
        return self.costo_vehiculo * len(self.rutas)

    def con_parametros(self, dias=None, semilla_base=None,
                       probabilidad_incidente=None, demora_incidente=None,
                       trabajadores=None, tamano_lote=None):
        """Copia validada con parámetros sustituidos solo en memoria."""
        cambios = {
            "dias": dias,
            "semilla_base": semilla_base,
            "probabilidad_incidente": probabilidad_incidente,
            "demora_incidente": demora_incidente,
            "trabajadores": trabajadores,
            "tamano_lote": tamano_lote,
        }
        return replace(self, **{k: v for k, v in cambios.items() if v is not None})


class CargadorConfiguracion:
    """Lee caso_distribucion.json y valida su estructura."""

    CLAVES = {
        "hora_salida", "hora_limite", "descarga_min_minutos",
        "descarga_max_minutos", "probabilidad_incidente",
        "demora_incidente_minutos", "costo_vehiculo_usd",
        "penalizacion_entrega_tardia_usd", "meta_jornadas_puntuales", "dias",
        "semilla_base", "trabajadores", "tamano_lote", "rutas",
    }
    CLAVES_OPCIONALES = {"descripcion"}
    CLAVES_PARADA = {"cliente_id", "origen_id", "viaje_min_minutos",
                     "viaje_max_minutos"}

    @classmethod
    def cargar(cls, archivo):
        archivo = Path(archivo)
        try:
            with archivo.open(encoding="utf-8") as f:
                datos = json.load(f, parse_constant=cls._rechazar_constante)
        except FileNotFoundError:
            raise ErrorConfiguracion(f"No existe el archivo {archivo}") from None
        except (OSError, UnicodeDecodeError) as error:
            raise ErrorConfiguracion(f"No se pudo leer {archivo}: {error}") from None
        except json.JSONDecodeError as error:
            raise ErrorConfiguracion(f"JSON mal formado en {archivo}: {error}") from None
        return cls.construir(datos)

    @staticmethod
    def _rechazar_constante(constante):
        raise ErrorConfiguracion(f"Valor no finito en el JSON: {constante}")

    @classmethod
    def construir(cls, datos):
        cls._exigir_claves(datos, cls.CLAVES, cls.CLAVES_OPCIONALES, "configuración")
        rutas = cls._construir_rutas(datos["rutas"])
        configuracion = Configuracion(
            hora_salida=convertir_hora(datos["hora_salida"], "hora_salida"),
            hora_limite=convertir_hora(datos["hora_limite"], "hora_limite"),
            descarga_min=datos["descarga_min_minutos"],
            descarga_max=datos["descarga_max_minutos"],
            probabilidad_incidente=datos["probabilidad_incidente"],
            demora_incidente=datos["demora_incidente_minutos"],
            costo_vehiculo=datos["costo_vehiculo_usd"],
            penalizacion_tardia=datos["penalizacion_entrega_tardia_usd"],
            meta_jornadas_puntuales=datos["meta_jornadas_puntuales"],
            dias=datos["dias"],
            semilla_base=datos["semilla_base"],
            trabajadores=datos["trabajadores"],
            tamano_lote=datos["tamano_lote"],
            rutas=rutas,
        )
        cls._exigir_estructura_del_caso(configuracion)
        return configuracion

    @staticmethod
    def _exigir_claves(objeto, requeridas, opcionales, contexto):
        if not isinstance(objeto, dict):
            raise ErrorConfiguracion(f"{contexto} debe ser un objeto JSON")
        faltantes = requeridas - objeto.keys()
        sobrantes = objeto.keys() - requeridas - opcionales
        if faltantes:
            raise ErrorConfiguracion(f"Faltan claves en {contexto}: {sorted(faltantes)}")
        if sobrantes:
            raise ErrorConfiguracion(f"Claves desconocidas en {contexto}: {sorted(sobrantes)}")

    @classmethod
    def _construir_rutas(cls, datos_rutas):
        if not isinstance(datos_rutas, list):
            raise ErrorConfiguracion("rutas debe ser una lista")
        rutas = []
        for datos_ruta in datos_rutas:
            cls._exigir_claves(datos_ruta, {"vehiculo_id", "paradas"}, set(), "ruta")
            if not isinstance(datos_ruta["paradas"], list):
                raise ErrorConfiguracion("paradas debe ser una lista")
            paradas = []
            for datos_parada in datos_ruta["paradas"]:
                cls._exigir_claves(datos_parada, cls.CLAVES_PARADA, set(), "parada")
                paradas.append(Parada(
                    cliente_id=datos_parada["cliente_id"],
                    origen_id=datos_parada["origen_id"],
                    viaje_min=datos_parada["viaje_min_minutos"],
                    viaje_max=datos_parada["viaje_max_minutos"],
                ))
            rutas.append(Ruta(datos_ruta["vehiculo_id"], tuple(paradas)))
        return tuple(rutas)

    @staticmethod
    def _exigir_estructura_del_caso(configuracion):
        if len(configuracion.rutas) != VEHICULOS_DEL_CASO:
            raise ErrorConfiguracion(
                f"El caso exige {VEHICULOS_DEL_CASO} vehículos y hay "
                f"{len(configuracion.rutas)}"
            )
        for ruta in configuracion.rutas:
            if len(ruta.paradas) != PARADAS_POR_RUTA_DEL_CASO:
                raise ErrorConfiguracion(
                    f"La ruta {ruta.vehiculo_id} exige {PARADAS_POR_RUTA_DEL_CASO} "
                    f"paradas y tiene {len(ruta.paradas)}"
                )
