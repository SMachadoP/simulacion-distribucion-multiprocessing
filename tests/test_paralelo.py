"""Pruebas de coordinación multiproceso con procesos reales (contexto spawn).

Las esperas se hacen con condiciones y un límite de tiempo: si una condición
no se cumple dentro del límite, la prueba falla en lugar de bloquearse.
"""

import math
import multiprocessing
import os
import queue
import threading
import time
import unittest

from distribucion.configuracion import CargadorConfiguracion
from distribucion.jornada import SimuladorJornada
from distribucion.paralelo import (
    METODO_INICIO, ConsolidadorLotes, CoordinadorMultiproceso, ErrorTrabajador,
    InfoTrabajador, ResultadoLote, SalidaTrabajador, Tarea,
)
from distribucion.resultados import Acumulador, aceleramiento
from distribucion.secuencial import EjecutorSecuencial
from tests.utilidades import JSON_ORIGINAL, SimuladorQueAborta, SimuladorQueFalla

LIMITE_S = 60
# Las medias se derivan de enteros idénticos; la tolerancia solo absorbe
# diferencias de redondeo de punto flotante.
TOLERANCIA_MEDIAS = 1e-12

REFERENCIA_10000 = {
    "entregas_puntuales": 118416,
    "entregas_tardias": 1584,
    "jornadas_puntuales": 8500,
    "retraso_total": 17842,
    "costo_total": 1223760,
    "V1": 478,
    "V2": 1106,
}


def configuracion(**parametros):
    return CargadorConfiguracion.cargar(JSON_ORIGINAL).con_parametros(**parametros)


def avanzar_hasta(coordinador, condicion, limite_s=LIMITE_S):
    fin = time.monotonic() + limite_s
    while not condicion():
        if time.monotonic() > fin:
            raise AssertionError("La condición no se cumplió dentro del límite")
        coordinador.avanzar(espera=0.05)


class BaseMultiproceso(unittest.TestCase):
    def setUp(self):
        self.coordinadores = []

    def tearDown(self):
        for coordinador in self.coordinadores:
            if coordinador.estado not in ("preparada",) and not coordinador.terminada:
                coordinador.cancelar()
                avanzar_hasta(coordinador, lambda: coordinador.terminada)
        self.assertEqual(multiprocessing.active_children(), [],
                         "quedaron procesos trabajadores vivos")

    def nuevo(self, config, **opciones):
        coordinador = CoordinadorMultiproceso(config, **opciones)
        self.coordinadores.append(coordinador)
        return coordinador

    def ejecutar(self, config, **opciones):
        coordinador = self.nuevo(config, **opciones)
        coordinador.iniciar()
        avanzar_hasta(coordinador, lambda: coordinador.terminada)
        return coordinador


class EquivalenciaTest(BaseMultiproceso):
    def comprobar_equivalencia(self, config):
        secuencial = EjecutorSecuencial(config).ejecutar()
        for trabajadores in (1, 2):
            with self.subTest(trabajadores=trabajadores):
                coordinador = self.ejecutar(config.con_parametros(trabajadores=trabajadores))
                paralelo = coordinador.resultado()
                self.assertEqual(paralelo.estado, "completada", paralelo.detalle)
                self.assertEqual(paralelo.acumulador, secuencial.acumulador)
                for media in ("porcentaje_entregas_puntuales", "porcentaje_jornadas_puntuales",
                              "retraso_promedio_por_entrega", "costo_promedio_diario"):
                    self.assertTrue(math.isclose(
                        getattr(paralelo.acumulador, media),
                        getattr(secuencial.acumulador, media),
                        rel_tol=TOLERANCIA_MEDIAS, abs_tol=TOLERANCIA_MEDIAS))
        return secuencial

    def test_secuencial_y_paralelo_con_1_y_2_trabajadores(self):
        self.comprobar_equivalencia(configuracion(dias=503, tamano_lote=37))

    def test_caso_original_10000_jornadas_coincide_con_referencia(self):
        secuencial = self.comprobar_equivalencia(configuracion(
            dias=10000, semilla_base=2026, tamano_lote=100,
            probabilidad_incidente=0.10, demora_incidente=20))
        acum = secuencial.acumulador
        for clave in ("entregas_puntuales", "entregas_tardias", "jornadas_puntuales",
                      "retraso_total", "costo_total"):
            self.assertEqual(getattr(acum, clave), REFERENCIA_10000[clave], clave)
        self.assertEqual(acum.rutas["V1"].entregas_tardias, REFERENCIA_10000["V1"])
        self.assertEqual(acum.rutas["V2"].entregas_tardias, REFERENCIA_10000["V2"])

    def test_probabilidades_0_y_1(self):
        for probabilidad in (0, 1):
            with self.subTest(probabilidad=probabilidad):
                self.comprobar_equivalencia(configuracion(
                    dias=120, tamano_lote=25, probabilidad_incidente=probabilidad))


class RepartoTest(BaseMultiproceso):
    def test_23_jornadas_con_lotes_de_10(self):
        coordinador = self.ejecutar(configuracion(dias=23, tamano_lote=10, trabajadores=2))
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "completada", resultado.detalle)
        self.assertEqual(resultado.acumulador.jornadas_completadas, 23)
        self.assertEqual(resultado.acumulador.entregas, 276)
        lotes = coordinador.consolidador.lotes_recibidos
        self.assertEqual(sorted((r.inicio, r.completadas) for r in lotes.values()),
                         [(0, 10), (10, 10), (20, 3)])
        self.assertEqual(sorted(coordinador.consolidador.dias_completados()), list(range(23)))
        self.assertEqual(coordinador.consolidador.problemas_de_completitud(), [])

    def test_lote_mayor_que_las_jornadas(self):
        coordinador = self.ejecutar(configuracion(dias=7, tamano_lote=100, trabajadores=2))
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "completada", resultado.detalle)
        self.assertEqual(len(coordinador.consolidador.lotes_recibidos), 1)
        self.assertEqual(resultado.acumulador.entregas, 84)
        self.assertEqual(resultado.acumulador,
                         EjecutorSecuencial(configuracion(dias=7)).ejecutar().acumulador)

    def test_pids_reales_y_salida_ordenada(self):
        coordinador = self.ejecutar(configuracion(dias=400, tamano_lote=20, trabajadores=2))
        self.assertEqual(METODO_INICIO, "spawn")
        pids = [t.pid for t in coordinador.trabajadores]
        self.assertEqual(len(set(pids)), 2)
        self.assertNotIn(os.getpid(), pids)
        for info in coordinador.trabajadores:
            self.assertEqual(info.exitcode, 0)
            self.assertTrue(info.finalizado)
            self.assertEqual(info.pid_reportado, info.pid)
        self.assertEqual(sum(t.lotes for t in coordinador.trabajadores), 20)

    def test_ejecuciones_consecutivas_independientes(self):
        config = configuracion(dias=300, tamano_lote=30, trabajadores=2)
        primera = self.ejecutar(config).resultado()
        cancelada = self.nuevo(configuracion(dias=2_000_000, tamano_lote=200, trabajadores=2))
        cancelada.iniciar()
        avanzar_hasta(cancelada, lambda: cancelada.jornadas_completadas > 0)
        cancelada.cancelar()
        avanzar_hasta(cancelada, lambda: cancelada.terminada)
        segunda = self.ejecutar(config).resultado()
        self.assertEqual(segunda.estado, "completada", segunda.detalle)
        self.assertEqual(segunda.acumulador, primera.acumulador)
        self.assertEqual(segunda.acumulador.jornadas_completadas, 300)


class CancelacionYErroresTest(BaseMultiproceso):
    def test_cancelacion_durante_la_ejecucion(self):
        config = configuracion(dias=2_000_000, tamano_lote=200, trabajadores=2)
        coordinador = self.nuevo(config)
        coordinador.iniciar()
        avanzar_hasta(coordinador, lambda: coordinador.jornadas_completadas >= 400)
        coordinador.cancelar()
        avanzar_hasta(coordinador, lambda: coordinador.terminada, limite_s=30)
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "cancelada")
        self.assertFalse(resultado.completa)
        completadas = resultado.acumulador.jornadas_completadas
        self.assertGreaterEqual(completadas, 400)
        self.assertLess(completadas, config.dias)
        self.assertEqual(resultado.acumulador.entregas, 12 * completadas)
        # Las jornadas recuperadas (incluidas las parciales del lote en curso)
        # coinciden con recalcular exactamente esas jornadas en secuencial.
        simulador = SimuladorJornada(config)
        esperado = Acumulador()
        dias = list(coordinador.consolidador.dias_completados())
        self.assertEqual(len(dias), completadas)
        for id_dia in dias:
            esperado.agregar(simulador.simular(id_dia))
        self.assertEqual(resultado.acumulador, esperado)
        self.assertTrue(all(t.exitcode == 0 for t in coordinador.trabajadores))
        s, e, motivo = aceleramiento(EjecutorSecuencial(config.con_parametros(dias=10)).ejecutar(),
                                     resultado)
        self.assertIsNone(s)
        self.assertIsNotNone(motivo)

    def test_error_controlado_de_un_trabajador(self):
        coordinador = self.ejecutar(configuracion(dias=200, tamano_lote=10, trabajadores=2),
                                    clase_simulador=SimuladorQueFalla)
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "fallida")
        self.assertFalse(resultado.completa)
        texto = " ".join(resultado.detalle)
        self.assertIn("ValueError: fallo controlado en la jornada 15", texto)
        self.assertIn("lote 1", texto)
        codigos = sorted(t.exitcode for t in coordinador.trabajadores)
        self.assertEqual(codigos, [0, 1])

    def test_salida_inesperada_sin_mensaje(self):
        coordinador = self.ejecutar(configuracion(dias=200, tamano_lote=10, trabajadores=2),
                                    clase_simulador=SimuladorQueAborta)
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "fallida")
        self.assertIn("terminó inesperadamente con exitcode 3", " ".join(resultado.detalle))


class ColaControlada:
    """Doble de la cola de resultados: registra cada consulta sin mensajes."""

    def __init__(self, eventos):
        self.mensajes = []
        self.eventos = eventos

    def put(self, mensaje):
        self.mensajes.append(mensaje)

    def get_nowait(self):
        if not self.mensajes:
            self.eventos.append("cola vacía")
            raise queue.Empty
        return self.mensajes.pop(0)

    def get(self, timeout=None):
        return self.get_nowait()

    def close(self):
        pass

    def join_thread(self):
        pass

    def cancel_join_thread(self):
        pass


class ProcesoControlado:
    """Doble de Process que termina justo cuando el principal lo revisa.

    Al consultarse is_alive() por primera vez deja sus mensajes finales en la
    cola y se declara terminado: reproduce sin pausas ni azar la carrera en la
    que la confirmación llega después de la consulta vacía a la cola.
    """

    pid = 4242

    def __init__(self, cola, eventos, mensajes_finales, exitcode):
        self.cola, self.eventos = cola, eventos
        self.mensajes_finales, self.codigo = mensajes_finales, exitcode
        self.exitcode = None

    def is_alive(self):
        if self.exitcode is None:
            for mensaje in self.mensajes_finales:
                self.cola.put(mensaje)
            self.exitcode = self.codigo
            self.eventos.append("trabajador terminado")
        return False

    def join(self, timeout=None):
        pass

    def close(self):
        pass


class CarreraTerminacionTest(unittest.TestCase):
    """El trabajador confirma y termina entre la consulta vacía y la revisión."""

    def preparar(self, mensajes_finales, exitcode):
        config = configuracion(dias=10, tamano_lote=10, trabajadores=1)
        coordinador = CoordinadorMultiproceso(config)
        eventos = []
        cola = ColaControlada(eventos)
        proceso = ProcesoControlado(cola, eventos, mensajes_finales, exitcode)
        # Estado equivalente a iniciar() con el único lote ya despachado y en
        # proceso, pero con dobles en lugar de colas y procesos reales.
        coordinador.estado = "ejecutando"
        coordinador._inicio = time.perf_counter()
        coordinador._cola_tareas = ColaControlada([])
        coordinador._cola_resultados = cola
        coordinador._evento_cancelar = threading.Event()
        coordinador._siguiente = None
        coordinador._centinelas_enviados = True
        coordinador._procesos = [proceso]
        coordinador.trabajadores = [InfoTrabajador(1, proceso.pid)]
        coordinador.consolidador.registrar_despacho(Tarea(0, 0, 10))
        coordinador._en_vuelo = 1
        return coordinador, eventos

    def resultado_del_lote(self, config):
        simulador = SimuladorJornada(config)
        acumulador = Acumulador()
        for id_dia in range(10):
            acumulador.agregar(simulador.simular(id_dia))
        return ResultadoLote(0, 1, ProcesoControlado.pid, 0, 10, acumulador)

    def test_confirmacion_que_llega_tras_la_consulta_vacia(self):
        config = configuracion(dias=10, tamano_lote=10, trabajadores=1)
        coordinador, eventos = self.preparar(
            [self.resultado_del_lote(config), SalidaTrabajador(1, ProcesoControlado.pid, 1)], 0)
        coordinador.avanzar(espera=0)
        # Se reprodujo la secuencia: la cola estaba vacía cuando terminó el trabajador.
        self.assertEqual(eventos[:2], ["cola vacía", "trabajador terminado"])
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "completada", resultado.detalle)
        self.assertEqual(resultado.detalle, ())
        self.assertEqual(resultado.acumulador.jornadas_completadas, 10)
        self.assertEqual(coordinador.trabajadores[0].exitcode, 0)
        self.assertEqual(coordinador.trabajadores[0].lotes, 1)

    def test_terminacion_sin_confirmacion_sigue_siendo_fallo(self):
        coordinador, eventos = self.preparar([], 0)
        coordinador.avanzar(espera=0)
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "fallida")
        texto = " ".join(resultado.detalle)
        self.assertEqual(texto.count("terminó inesperadamente con exitcode 0"), 1)

    def test_error_que_llega_tras_la_consulta_vacia(self):
        error = ErrorTrabajador(1, ProcesoControlado.pid, 0, "ValueError: controlado", "")
        coordinador, eventos = self.preparar([error], 1)
        coordinador.avanzar(espera=0)
        resultado = coordinador.resultado()
        self.assertEqual(resultado.estado, "fallida")
        texto = " ".join(resultado.detalle)
        self.assertEqual(texto.count("ValueError: controlado"), 1)
        self.assertNotIn("inesperadamente", texto)
        self.assertEqual(coordinador.trabajadores[0].exitcode, 1)


class ConsolidadorTest(unittest.TestCase):
    def setUp(self):
        self.config = configuracion(dias=20, tamano_lote=10)
        self.simulador = SimuladorJornada(self.config)
        self.consolidador = ConsolidadorLotes(20, 12)
        self.tareas = [Tarea(0, 0, 10), Tarea(1, 10, 20)]
        for tarea in self.tareas:
            self.consolidador.registrar_despacho(tarea)

    def resultado(self, tarea, completadas=None, id_lote=None, inicio=None):
        completadas = tarea.tamano if completadas is None else completadas
        acumulador = Acumulador()
        inicio = tarea.inicio if inicio is None else inicio
        for id_dia in range(inicio, inicio + completadas):
            acumulador.agregar(self.simulador.simular(id_dia))
        return ResultadoLote(tarea.id_lote if id_lote is None else id_lote,
                             1, 1234, inicio, completadas, acumulador)

    def test_lotes_completos_sin_problemas(self):
        for tarea in self.tareas:
            self.assertIsNone(self.consolidador.registrar_resultado(self.resultado(tarea)))
        self.assertEqual(self.consolidador.problemas_de_completitud(), [])

    def test_resultado_duplicado(self):
        self.consolidador.registrar_resultado(self.resultado(self.tareas[0]))
        problema = self.consolidador.registrar_resultado(self.resultado(self.tareas[0]))
        self.assertIn("duplicado", problema)
        self.assertEqual(self.consolidador.jornadas_completadas, 10)

    def test_lote_desconocido(self):
        problema = self.consolidador.registrar_resultado(
            self.resultado(self.tareas[0], id_lote=99))
        self.assertIn("nunca se despachó", problema)

    def test_cantidades_inconsistentes(self):
        malo = self.resultado(self.tareas[0])
        malo = ResultadoLote(0, 1, 1234, 0, 9, malo.acumulador)
        self.assertIn("inconsistentes", self.consolidador.registrar_resultado(malo))

    def test_lote_fuera_de_su_rango(self):
        problema = self.consolidador.registrar_resultado(
            self.resultado(self.tareas[1], inicio=5, completadas=5))
        self.assertIn("inconsistentes", problema)

    def test_faltantes(self):
        self.consolidador.registrar_resultado(self.resultado(self.tareas[0]))
        self.consolidador.registrar_resultado(self.resultado(self.tareas[1], completadas=4))
        problemas = " ".join(self.consolidador.problemas_de_completitud())
        self.assertIn("Faltan 6 jornadas", problemas)
        self.assertIn("Lotes incompletos: [1]", problemas)

    def test_lote_sin_resultado(self):
        self.consolidador.registrar_resultado(self.resultado(self.tareas[0]))
        self.assertIn("Lotes sin resultado: [1]",
                      " ".join(self.consolidador.problemas_de_completitud()))

    def test_despacho_repetido(self):
        with self.assertRaises(ValueError):
            self.consolidador.registrar_despacho(self.tareas[0])


class ComparacionTest(unittest.TestCase):
    def test_comparabilidad_y_aceleramiento(self):
        base = configuracion(dias=50, tamano_lote=10)
        sec = EjecutorSecuencial(base).ejecutar()
        par = CoordinadorMultiproceso(base.con_parametros(trabajadores=2)).ejecutar()
        self.assertTrue(sec.es_comparable_con(par))
        s, e, motivo = aceleramiento(sec, par)
        self.assertIsNone(motivo)
        self.assertAlmostEqual(s, sec.segundos / par.segundos)
        self.assertAlmostEqual(e, s / 2)
        self.assertEqual(multiprocessing.active_children(), [])

    def test_configuraciones_no_equivalentes(self):
        sec = EjecutorSecuencial(configuracion(dias=30)).ejecutar()
        for cambios in ({"semilla_base": 1}, {"probabilidad_incidente": 0.2},
                        {"demora_incidente": 5}, {"dias": 31}):
            with self.subTest(cambios):
                otro = EjecutorSecuencial(configuracion(dias=30).con_parametros(**cambios)).ejecutar()
                self.assertFalse(sec.es_comparable_con(otro))
                self.assertIsNotNone(aceleramiento(sec, otro)[2])

    def test_lote_distinto_solo_importa_entre_paralelos(self):
        from distribucion.resultados import ResultadoEjecucion
        a = configuracion(dias=30, tamano_lote=10)
        b = configuracion(dias=30, tamano_lote=5, trabajadores=1)
        sec = ResultadoEjecucion(a, Acumulador(), 1.0, 30)
        par_a = ResultadoEjecucion(a, Acumulador(), 1.0, 30, modo="multiproceso", trabajadores=2)
        par_b = ResultadoEjecucion(b, Acumulador(), 1.0, 30, modo="multiproceso", trabajadores=1)
        self.assertTrue(sec.es_comparable_con(par_b))
        self.assertFalse(par_a.es_comparable_con(par_b))


if __name__ == "__main__":
    unittest.main()
