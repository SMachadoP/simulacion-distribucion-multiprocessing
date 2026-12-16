"""Pruebas de la GUI con una ventana Tk real (oculta) y procesos reales.

Se invocan los mismos métodos que disparan los botones y se procesa el bucle
de eventos con raiz.update() hasta cumplir una condición o agotar un límite.
No verifican la apariencia visual (ver procedimiento manual en el README).
"""

import multiprocessing
import time
import tkinter as tk
import unittest

from distribucion.configuracion import CargadorConfiguracion, ErrorConfiguracion
from distribucion.gui import AplicacionGUI, interpretar_parametros
from tests.utilidades import JSON_ORIGINAL

LIMITE_S = 60

TEXTOS_VALIDOS = {"dias": "100", "semilla": "2026", "trabajadores": "2",
                  "lote": "10", "probabilidad": "0.1", "demora": "20"}


class InterpretarParametrosTest(unittest.TestCase):
    def setUp(self):
        self.base = CargadorConfiguracion.cargar(JSON_ORIGINAL)

    def test_valores_validos(self):
        config = interpretar_parametros(TEXTOS_VALIDOS, self.base, "multiproceso")
        self.assertEqual((config.dias, config.semilla_base, config.trabajadores,
                          config.tamano_lote, config.probabilidad_incidente,
                          config.demora_incidente), (100, 2026, 2, 10, 0.1, 20))
        self.assertEqual(config.rutas, self.base.rutas)

    def test_entradas_invalidas(self):
        casos = {"dias": ["0", "-1", "abc", "1.5", ""], "semilla": ["-1", "x"],
                 "trabajadores": ["0", "dos"], "lote": ["0", "2.0"],
                 "probabilidad": ["1.5", "-0.1", "nan", "inf", "x"], "demora": ["-1", "2.5"]}
        for campo, valores in casos.items():
            for valor in valores:
                with self.subTest(campo=campo, valor=valor):
                    textos = {**TEXTOS_VALIDOS, campo: valor}
                    with self.assertRaises(ErrorConfiguracion):
                        interpretar_parametros(textos, self.base, "multiproceso")

    def test_trabajadores_no_aplica_en_secuencial(self):
        textos = {**TEXTOS_VALIDOS, "trabajadores": "0"}
        config = interpretar_parametros(textos, self.base, "secuencial")
        self.assertEqual(config.trabajadores, self.base.trabajadores)


class AplicacionGUITest(unittest.TestCase):
    def setUp(self):
        try:
            self.raiz = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk no disponible: {error}")
        self.raiz.withdraw()
        self.app = AplicacionGUI(self.raiz, JSON_ORIGINAL)

    def tearDown(self):
        if not self.app.cerrada:
            self.app.solicitar_cierre()
            self.bombear(lambda: self.app.cerrada)
        self.assertEqual(multiprocessing.active_children(), [])

    def bombear(self, condicion, limite_s=LIMITE_S):
        fin = time.monotonic() + limite_s
        while not condicion():
            if time.monotonic() > fin:
                raise AssertionError("La GUI no alcanzó la condición dentro del límite")
            try:
                self.raiz.update()
            except tk.TclError:
                return
            time.sleep(0.002)

    def fijar(self, **textos):
        for clave, valor in textos.items():
            self.app.variables[clave].set(str(valor))

    def test_valores_iniciales_del_json(self):
        valores = {k: v.get() for k, v in self.app.variables.items()}
        self.assertEqual(valores, {"dias": "10000", "semilla": "2026", "trabajadores": "2",
                                   "lote": "100", "probabilidad": "0.1", "demora": "20"})

    def test_secuencial_multiproceso_y_comparacion(self):
        self.fijar(dias=3000, lote=100, trabajadores=2)
        self.app.ejecutar("secuencial")
        self.assertTrue(self.app.ocupada)
        self.assertEqual(str(self.app.entradas["dias"].cget("state")), "disabled")
        self.assertEqual(str(self.app.boton_multiproceso.cget("state")), "disabled")
        self.bombear(lambda: not self.app.ocupada)
        self.assertEqual(self.app.ultimos["secuencial"].estado, "completada")

        self.app.ejecutar("multiproceso")
        coordinador = self.app.ejecucion
        self.bombear(lambda: not self.app.ocupada)
        paralelo = self.app.ultimos["multiproceso"]
        self.assertEqual(paralelo.estado, "completada", paralelo.detalle)
        self.assertEqual(paralelo.acumulador, self.app.ultimos["secuencial"].acumulador)
        procesos = self.app.lista_procesos.get(0, "end")
        for info in coordinador.trabajadores:
            self.assertTrue(any(f"PID {info.pid}" in linea for linea in procesos))
        comparacion = self.app.texto_comparacion.get("1.0", "end")
        self.assertIn("Aceleramiento S = Ts/Tp", comparacion)
        self.assertIn("Acumuladores enteros idénticos: sí", comparacion)
        self.assertEqual(str(self.app.entradas["dias"].cget("state")), "normal")

    def test_entrada_invalida_no_inicia(self):
        self.fijar(dias="abc")
        self.app.ejecutar("multiproceso")
        self.assertFalse(self.app.ocupada)
        self.assertIn("Jornadas", self.app.mensaje_error.get())

    def test_cancelacion_y_nueva_ejecucion(self):
        self.fijar(dias=2_000_000, lote=200, trabajadores=2)
        self.app.ejecutar("multiproceso")
        coordinador = self.app.ejecucion
        self.bombear(lambda: coordinador.jornadas_completadas > 0)
        self.app.ejecutar("secuencial")  # superpuesta: debe ignorarse
        self.assertIs(self.app.ejecucion, coordinador)
        self.app.cancelar()
        self.bombear(lambda: not self.app.ocupada)
        resultado = self.app.ultimos["multiproceso"]
        self.assertEqual(resultado.estado, "cancelada")
        self.assertIn("RESULTADO PARCIAL", self.app.texto_resultado.get("1.0", "end"))
        self.assertIn("no se concluye", self.app.texto_resultado.get("1.0", "end"))
        self.assertIn("Estado: cancelada", self.app.estado.get())
        self.assertIsNone(self.app.completos["multiproceso"])
        self.assertIn("excluida de la comparación", self.app.texto_comparacion.get("1.0", "end"))
        self.assertEqual(multiprocessing.active_children(), [])

        self.fijar(dias=200, lote=20)
        self.app.ejecutar("multiproceso")
        self.bombear(lambda: not self.app.ocupada)
        self.assertEqual(self.app.ultimos["multiproceso"].estado, "completada")
        self.assertIs(self.app.completos["multiproceso"], self.app.ultimos["multiproceso"])

    def test_cancelacion_secuencial(self):
        self.fijar(dias=2_000_000)
        self.app.ejecutar("secuencial")
        self.bombear(lambda: self.app.ejecucion.jornadas_completadas > 0)
        self.app.cancelar()
        self.bombear(lambda: not self.app.ocupada)
        resultado = self.app.ultimos["secuencial"]
        self.assertEqual(resultado.estado, "cancelada")
        self.assertLess(resultado.acumulador.jornadas_completadas, 2_000_000)

    def test_cierre_con_trabajadores_activos(self):
        self.fijar(dias=2_000_000, lote=200, trabajadores=2)
        self.app.ejecutar("multiproceso")
        coordinador = self.app.ejecucion
        self.bombear(lambda: coordinador.jornadas_completadas > 0)
        self.assertTrue(all(t.exitcode is None for t in coordinador.trabajadores))
        self.app.solicitar_cierre()
        self.assertFalse(self.app.cerrada)  # la ventana espera a los trabajadores
        self.bombear(lambda: self.app.cerrada)
        self.assertTrue(self.app.cerrada)
        self.assertEqual(coordinador.estado, "cancelada")
        self.assertTrue(all(t.exitcode == 0 for t in coordinador.trabajadores))
        self.assertEqual(multiprocessing.active_children(), [])


if __name__ == "__main__":
    unittest.main()
