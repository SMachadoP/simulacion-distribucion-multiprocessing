import random
import unittest

from distribucion.configuracion import CargadorConfiguracion
from distribucion.jornada import SimuladorJornada
from tests.utilidades import (
    JSON_ORIGINAL, GeneradorGuionado, GeneradorRegistrado, configuracion_pequena,
)


class CasoManualTest(unittest.TestCase):
    """Ruta pequeña con generador controlado (ver README, sección de validación).

    Salida 08:00 = 480 min; límite 12:00 = 720 min. Viajes 0-200, descarga 10-20,
    p = 0,10, demora 20, costo 60 por vehículo, 15 por entrega tardía.

    V1 (cada fila: viaje, random, descarga):
      R01: 100, 0,50, 20 -> 480+100+20          = 600 (10:00) puntual, retraso 0
      R02:  80, 0,05, 20 -> 600+80+20(inc.)+20  = 720 (12:00) puntual, retraso 0
      R03:  15, 0,90, 10 -> 720+15+10           = 745 (12:25) tardía, retraso 25
      R04:  10, 0,99, 10 -> 745+10+10           = 765 (12:45) tardía, retraso 45
    V2 (el reloj vuelve a 480):
      R05:  30, 0,50, 12 -> 480+30+12           = 522 (08:42) puntual
    Totales: 3 puntuales, 2 tardías, retraso 70, costo 2*60 + 2*15 = 150.
    """

    GUION = [
        ("randint", (0, 200), 100), ("random", (), 0.50), ("randint", (10, 20), 20),
        ("randint", (0, 200), 80), ("random", (), 0.05), ("randint", (10, 20), 20),
        ("randint", (0, 200), 15), ("random", (), 0.90), ("randint", (10, 20), 10),
        ("randint", (0, 200), 10), ("random", (), 0.99), ("randint", (10, 20), 10),
        ("randint", (0, 200), 30), ("random", (), 0.50), ("randint", (10, 20), 12),
    ]

    def setUp(self):
        self.generador = GeneradorGuionado(self.GUION)
        self.jornada = SimuladorJornada(configuracion_pequena()).simular(7, self.generador)
        self.v1, self.v2 = self.jornada.rutas

    def test_se_consumieron_todos_los_sorteos_en_orden(self):
        self.assertTrue(self.generador.agotado)

    def test_relojes_acumulados(self):
        self.assertEqual(self.v1.horas_fin, (600, 720, 745, 765))

    def test_entrega_a_las_12_es_puntual(self):
        self.assertEqual(self.v1.horas_fin[1], 12 * 60)
        self.assertEqual(self.v1.retrasos[1], 0)

    def test_entregas_posteriores_son_tardias_y_la_ruta_continua(self):
        self.assertEqual(self.v1.retrasos, (0, 0, 25, 45))
        self.assertEqual(self.v1.entregas_tardias, 2)

    def test_reloj_de_cada_vehiculo_se_reinicia(self):
        self.assertEqual(self.v2.horas_fin, (522,))
        self.assertEqual(self.v2.retrasos, (0,))

    def test_totales_y_penalizacion(self):
        self.assertEqual(self.jornada.entregas_puntuales, 3)
        self.assertEqual(self.jornada.entregas_tardias, 2)
        self.assertEqual(self.jornada.retraso_total, 70)
        self.assertEqual(self.jornada.costo, 150)
        self.assertFalse(self.jornada.todas_puntuales)


class IncidentesTest(unittest.TestCase):
    def setUp(self):
        self.config = CargadorConfiguracion.cargar(JSON_ORIGINAL)

    def _guion_un_tramo(self, valor_random):
        return [("randint", (15, 25), 20), ("random", (), valor_random),
                ("randint", (10, 20), 15)]

    def test_valor_igual_a_la_probabilidad_no_es_incidente(self):
        config = self.config.con_parametros(probabilidad_incidente=0.1)
        for valor, esperado in ((0.0999, 1), (0.1, 0)):
            with self.subTest(valor=valor):
                reloj = self._reloj_primera_parada(config, valor)
                self.assertEqual(reloj, 480 + 20 + 15 + 20 * esperado)

    def test_probabilidad_cero_nunca_hay_incidente_aunque_random_sea_0(self):
        config = self.config.con_parametros(probabilidad_incidente=0)
        self.assertEqual(self._reloj_primera_parada(config, 0.0), 480 + 35)

    def test_probabilidad_uno_siempre_hay_incidente_con_random_maximo(self):
        config = self.config.con_parametros(probabilidad_incidente=1)
        self.assertEqual(self._reloj_primera_parada(config, 0.9999999), 480 + 35 + 20)

    def _reloj_primera_parada(self, config, valor_random):
        """Controla la primera parada de V1; las otras 11 usan sorteos de relleno."""
        guion = self._guion_un_tramo(valor_random)
        paradas = [p for ruta in config.rutas for p in ruta.paradas][1:]
        for p in paradas:
            guion += [("randint", (p.viaje_min, p.viaje_max), p.viaje_min),
                      ("random", (), 0.5),
                      ("randint", (config.descarga_min, config.descarga_max), 10)]
        jornada = SimuladorJornada(config).simular(0, GeneradorGuionado(guion))
        return jornada.rutas[0].horas_fin[0]

    def test_siempre_hay_36_sorteos_en_orden_con_probabilidad_0_y_1(self):
        esperado = ["randint", "random", "randint"] * 12
        for probabilidad in (0, 1):
            with self.subTest(probabilidad=probabilidad):
                config = self.config.con_parametros(probabilidad_incidente=probabilidad)
                generador = GeneradorRegistrado(5)
                SimuladorJornada(config).simular(0, generador)
                self.assertEqual(generador.llamadas, esperado)

    def test_incidentes_desplazan_cada_reloj_20_min_por_tramo(self):
        # Con la misma semilla el flujo de sorteos es idéntico para p=0 y p=1.
        sin = SimuladorJornada(self.config.con_parametros(probabilidad_incidente=0)).simular(3)
        con = SimuladorJornada(self.config.con_parametros(probabilidad_incidente=1)).simular(3)
        for ruta_sin, ruta_con in zip(sin.rutas, con.rutas):
            for k, (a, b) in enumerate(zip(ruta_sin.horas_fin, ruta_con.horas_fin), 1):
                self.assertEqual(b - a, 20 * k)


class ReglasDeJornadaTest(unittest.TestCase):
    def setUp(self):
        self.config = CargadorConfiguracion.cargar(JSON_ORIGINAL)
        self.simulador = SimuladorJornada(self.config)

    def test_orden_de_rutas_y_cantidad_de_entregas(self):
        jornada = self.simulador.simular(0)
        self.assertEqual([r.vehiculo_id for r in jornada.rutas], ["V1", "V2"])
        self.assertEqual(sum(len(r.horas_fin) for r in jornada.rutas), 12)

    def test_misma_semilla_reproduce_la_jornada(self):
        self.assertEqual(self.simulador.simular(11), SimuladorJornada(self.config).simular(11))

    def test_semilla_base_distinta_cambia_resultados(self):
        otra = SimuladorJornada(self.config.con_parametros(semilla_base=99))
        jornadas = range(20)
        self.assertNotEqual([self.simulador.simular(d) for d in jornadas],
                            [otra.simular(d) for d in jornadas])

    def test_la_jornada_usa_random_con_semilla_base_mas_id(self):
        # Equivale a entregar explícitamente random.Random(2026 + 4).
        explicito = self.simulador.simular(4, random.Random(2026 + 4))
        self.assertEqual(self.simulador.simular(4), explicito)

    def test_jornada_independiente_del_orden_de_ejecucion(self):
        directo = {d: self.simulador.simular(d) for d in (0, 1, 2, 3)}
        alreves = {d: self.simulador.simular(d) for d in (3, 2, 1, 0)}
        mezclado = SimuladorJornada(self.config)
        mezclado.simular(100)
        for d in directo:
            self.assertEqual(directo[d], alreves[d])
            self.assertEqual(directo[d], mezclado.simular(d))


if __name__ == "__main__":
    unittest.main()
