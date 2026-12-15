import contextlib
import io
import unittest

from distribucion.configuracion import CargadorConfiguracion
from distribucion.jornada import SimuladorJornada
from distribucion.resultados import Acumulador
from distribucion.secuencial import EjecutorSecuencial
from distribucion.terminal import formatear_reporte, main
from tests.utilidades import JSON_ORIGINAL


class EjecucionSecuencialTest(unittest.TestCase):
    def setUp(self):
        self.base = CargadorConfiguracion.cargar(JSON_ORIGINAL)

    def ejecutar(self, **parametros):
        return EjecutorSecuencial(self.base.con_parametros(**parametros)).ejecutar()

    def test_23_jornadas_son_276_entregas(self):
        acum = self.ejecutar(dias=23).acumulador
        self.assertEqual(acum.jornadas_completadas, 23)
        self.assertEqual(acum.entregas, 276)
        self.assertEqual(acum.entregas_puntuales + acum.entregas_tardias, 276)
        for ruta in acum.rutas.values():
            self.assertEqual(ruta.entregas, 138)

    def test_resultados_globales_coinciden_con_las_rutas(self):
        acum = self.ejecutar(dias=500).acumulador
        self.assertEqual(acum.entregas_puntuales,
                         sum(r.entregas_puntuales for r in acum.rutas.values()))
        self.assertEqual(acum.entregas_tardias,
                         sum(r.entregas_tardias for r in acum.rutas.values()))
        self.assertEqual(acum.retraso_total,
                         sum(r.retraso_total for r in acum.rutas.values()))

    def test_costo_total_es_fijo_mas_penalizacion(self):
        acum = self.ejecutar(dias=500).acumulador
        self.assertEqual(acum.costo_total, 500 * 120 + 15 * acum.entregas_tardias)

    def test_acumulador_coincide_con_conteo_independiente_de_jornadas(self):
        config = self.base.con_parametros(dias=200)
        simulador = SimuladorJornada(config)
        jornadas = [simulador.simular(d) for d in range(200)]
        acum = EjecutorSecuencial(config).ejecutar().acumulador
        self.assertEqual(acum.jornadas_puntuales, sum(j.todas_puntuales for j in jornadas))
        self.assertEqual(acum.entregas_tardias, sum(j.entregas_tardias for j in jornadas))
        self.assertEqual(acum.retraso_total, sum(j.retraso_total for j in jornadas))

    def test_reproducible_con_igual_semilla_y_configuracion(self):
        self.assertEqual(self.ejecutar(dias=300).acumulador, self.ejecutar(dias=300).acumulador)

    def test_semilla_distinta_cambia_el_resultado(self):
        self.assertNotEqual(self.ejecutar(dias=300).acumulador,
                            self.ejecutar(dias=300, semilla_base=1).acumulador)

    def test_probabilidad_cero_y_uno(self):
        for probabilidad in (0, 1):
            with self.subTest(probabilidad=probabilidad):
                acum = self.ejecutar(dias=50, probabilidad_incidente=probabilidad).acumulador
                self.assertEqual(acum.entregas, 600)
        con_incidentes = self.ejecutar(dias=50, probabilidad_incidente=1).acumulador
        sin_incidentes = self.ejecutar(dias=50, probabilidad_incidente=0).acumulador
        self.assertGreater(con_incidentes.entregas_tardias, sin_incidentes.entregas_tardias)

    def test_tiempo_medido_y_modo(self):
        ejecucion = self.ejecutar(dias=10)
        self.assertGreaterEqual(ejecucion.segundos, 0)
        self.assertEqual(ejecucion.modo, "secuencial")
        self.assertEqual(ejecucion.jornadas_solicitadas, 10)


class IndicadoresTest(unittest.TestCase):
    def test_sin_observaciones_no_divide_entre_cero(self):
        acum = Acumulador()
        for valor in (acum.porcentaje_entregas_puntuales, acum.porcentaje_jornadas_puntuales,
                      acum.retraso_promedio_por_entrega, acum.costo_promedio_diario,
                      acum.alcanza_meta(0.95)):
            self.assertIsNone(valor)

    def test_indicadores_de_una_jornada_manual(self):
        # Reutiliza el caso manual: 3 puntuales, 2 tardías, retraso 70, costo 150.
        from tests.test_jornada import CasoManualTest
        from tests.utilidades import GeneradorGuionado, configuracion_pequena
        jornada = SimuladorJornada(configuracion_pequena()).simular(
            0, GeneradorGuionado(CasoManualTest.GUION))
        acum = Acumulador()
        acum.agregar(jornada)
        self.assertEqual(acum.porcentaje_entregas_puntuales, 60)
        self.assertEqual(acum.porcentaje_jornadas_puntuales, 0)
        self.assertEqual(acum.retraso_promedio_por_entrega, 70 / 5)
        self.assertEqual(acum.costo_promedio_diario, 150)
        self.assertIs(acum.alcanza_meta(0.95), False)
        self.assertEqual(acum.rutas["V1"].porcentaje_puntuales, 50)
        self.assertEqual(acum.rutas["V2"].porcentaje_puntuales, 100)

    def test_meta_se_alcanza_en_el_limite_exacto(self):
        acum = Acumulador(jornadas_completadas=20, jornadas_puntuales=19)
        self.assertIs(acum.alcanza_meta(0.95), True)


class TerminalTest(unittest.TestCase):
    def ejecutar_main(self, *args):
        salida, errores = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
            try:
                codigo = main(["--config", str(JSON_ORIGINAL), *args])
            except SystemExit as salida_argparse:
                codigo = salida_argparse.code
        return codigo, salida.getvalue(), errores.getvalue()

    def test_reporte_con_opciones_sustituidas(self):
        antes = JSON_ORIGINAL.read_bytes()
        codigo, texto, _ = self.ejecutar_main(
            "--dias", "23", "--semilla", "7", "--probabilidad", "0.25", "--demora", "15")
        self.assertEqual(codigo, 0)
        for esperado in ("Jornadas solicitadas: 23", "Jornadas completadas: 23",
                         "Semilla base: 7", "Probabilidad de incidente: 0.25",
                         "Demora por incidente: 15 min", "medición preliminar por terminal",
                         "V1:", "V2:", "Meta de jornadas completamente puntuales"):
            self.assertIn(esperado, texto)
        self.assertEqual(JSON_ORIGINAL.read_bytes(), antes)

    def test_configuracion_invalida_devuelve_error(self):
        codigo, texto, errores = self.ejecutar_main("--probabilidad", "1.5")
        self.assertEqual(codigo, 2)
        self.assertEqual(texto, "")
        self.assertIn("probabilidad_incidente", errores)

    def test_archivo_ausente_devuelve_error(self):
        salida, errores = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(salida), contextlib.redirect_stderr(errores):
            codigo = main(["--config", "no_existe.json"])
        self.assertEqual(codigo, 2)
        self.assertIn("No existe", errores.getvalue())

    def test_reporte_sin_datos(self):
        from distribucion.secuencial import EjecucionSecuencial
        config = CargadorConfiguracion.cargar(JSON_ORIGINAL)
        texto = formatear_reporte(EjecucionSecuencial(config, Acumulador(), 0.0, 10))
        self.assertIn("Jornadas completadas: 0", texto)
        self.assertIn("Entregas puntuales (%): sin datos", texto)
        self.assertIn("Costo promedio diario: sin datos", texto)
        self.assertIn("(95 %): sin datos", texto)


if __name__ == "__main__":
    unittest.main()
