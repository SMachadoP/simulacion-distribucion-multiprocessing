"""Serie experimental sobre la GUI real (oculta), con tamaños pequeños no oficiales."""

import csv
import json
import multiprocessing
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path

from distribucion.experimentos import (
    TRABAJADORES_SECUENCIAL, SerieExperimental, planificar,
)
from distribucion.gui import NOTA_TIEMPO_GUI, AplicacionGUI
from tests.utilidades import JSON_ORIGINAL

LIMITE_S = 120


class PlanTest(unittest.TestCase):
    def test_plan_oficial_de_18_mediciones(self):
        plan = planificar()
        self.assertEqual(len(plan), 18)
        self.assertEqual([m.orden for m in plan], list(range(1, 19)))
        combinaciones = {(m.tamano, m.modo, m.trabajadores, m.repeticion) for m in plan}
        self.assertEqual(len(combinaciones), 18)
        for n in (10_000, 100_000):
            secuenciales = [m for m in plan if m.tamano == n and m.modo == "secuencial"]
            self.assertEqual(len(secuenciales), 3)
            self.assertTrue(all(m.trabajadores == TRABAJADORES_SECUENCIAL for m in secuenciales))
        self.assertEqual([(m.modo, m.trabajadores) for m in plan[:3]],
                         [("secuencial", 0), ("multiproceso", 1), ("multiproceso", 2)])
        self.assertTrue(all(m.tamano == 10_000 for m in plan[:9]))


class SerieTest(unittest.TestCase):
    def setUp(self):
        try:
            self.raiz = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk no disponible: {error}")
        self.raiz.withdraw()
        self.app = AplicacionGUI(self.raiz, JSON_ORIGINAL)
        self.temporal = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporal.cleanup)
        self.carpeta = Path(self.temporal.name)

    def tearDown(self):
        if not self.app.cerrada:
            self.app.solicitar_cierre()
            self.bombear(lambda: self.app.cerrada)
        self.assertEqual(multiprocessing.active_children(), [])

    def bombear(self, condicion):
        fin = time.monotonic() + LIMITE_S
        while not condicion():
            if time.monotonic() > fin:
                raise AssertionError("La serie no alcanzó la condición dentro del límite")
            try:
                self.raiz.update()
            except tk.TclError:
                return
            time.sleep(0.002)

    def serie(self, tamanos, **opciones):
        serie = SerieExperimental(self.app, JSON_ORIGINAL, self.carpeta, tamanos=tamanos,
                                  repeticiones=1, pausa_ms=10, **opciones)
        serie.iniciar()
        serie.ventana.withdraw()
        return serie

    def leer(self, serie):
        with (serie.directorio_serie / "mediciones.csv").open(encoding="utf-8") as f:
            filas = list(csv.DictReader(f))
        datos = json.loads((serie.directorio_serie / "serie.json").read_text(encoding="utf-8"))
        return filas, datos

    def test_serie_de_prueba_completa(self):
        antes = JSON_ORIGINAL.read_bytes()
        serie = self.serie((60,))
        self.bombear(lambda: serie.estado != "ejecutando")
        self.assertEqual(serie.estado, "completa")
        filas, datos = self.leer(serie)
        self.assertEqual(len(filas), 3)
        self.assertEqual([(f["modo"], f["trabajadores"]) for f in filas],
                         [("secuencial", "0"), ("multiproceso", "1"), ("multiproceso", "2")])
        for f in filas:
            self.assertEqual(f["estado"], "completada")
            self.assertEqual(f["jornadas_completadas"], "60")
            self.assertEqual(int(f["entregas_puntuales"]) + int(f["entregas_tardias"]), 720)
            self.assertEqual((f["semilla"], f["tamano_lote"], f["probabilidad"], f["demora_min"]),
                             ("2026", "100", "0.1", "20"))
            self.assertGreater(float(f["segundos"]), 0)
        enteros = ("entregas_puntuales", "entregas_tardias", "retraso_total_min",
                   "V1_entregas_tardias", "V2_entregas_tardias")
        self.assertEqual(len({tuple(f[c] for c in enteros) for f in filas}), 1)
        self.assertEqual(len(filas[2]["pids"].split()), 2)
        self.assertEqual(datos["estado"], "completa")
        self.assertFalse(datos["oficial"])
        self.assertFalse((self.carpeta / "mediciones.csv").exists())
        entorno = json.loads((serie.directorio_serie / "entorno.json").read_text(encoding="utf-8"))
        self.assertEqual(entorno["metodo_inicio"], "spawn")
        self.assertIn("medición de prueba 3/3", self.app.texto_resultado.get("1.0", "end"))
        self.assertEqual(self.app.nota_tiempo, NOTA_TIEMPO_GUI)  # se restaura al terminar
        self.assertEqual(JSON_ORIGINAL.read_bytes(), antes)

    def test_detener_serie_durante_una_medicion(self):
        serie = self.serie((3_000_000,))
        self.bombear(lambda: self.app.ocupada and self.app.ejecucion.jornadas_completadas > 0)
        serie.detener()
        self.bombear(lambda: serie.estado != "ejecutando")
        self.assertEqual(serie.estado, "detenida")
        self.assertEqual(serie.completas, 0)
        filas, datos = self.leer(serie)
        self.assertEqual(len(filas), 1)
        self.assertEqual(filas[0]["estado"], "cancelada")
        self.assertEqual(filas[0]["alcanza_meta"], "")
        self.assertEqual(datos["estado"], "detenida")
        self.assertFalse(self.app.ocupada)

    def test_publicacion_no_sobrescribe_sin_permiso(self):
        oficial = self.carpeta / "mediciones.csv"
        oficial.write_text("previo\n", encoding="utf-8")
        serie = self.serie((30,))
        serie.oficial = True  # fuerza la ruta de publicación con un plan pequeño
        self.bombear(lambda: serie.estado != "ejecutando")
        self.assertEqual(oficial.read_text(encoding="utf-8"), "previo\n")
        self.assertIn("No se publicó", self.leer(serie)[1]["publicacion"])

        serie = self.serie((30,), reemplazar=True)
        serie.oficial = True
        self.bombear(lambda: serie.estado != "ejecutando")
        self.assertIn("serie_id", oficial.read_text(encoding="utf-8"))
        self.assertTrue((self.carpeta / "entorno.json").exists())


if __name__ == "__main__":
    unittest.main()
