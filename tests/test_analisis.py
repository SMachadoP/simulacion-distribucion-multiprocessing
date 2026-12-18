"""Verificación del CSV de mediciones con datos sintéticos de prueba.

Las filas se construyen aquí solo para comprobar que la verificación detecta
problemas; no son mediciones ni se escriben en resultados/.
"""

import hashlib
import unittest

from analisis.resumen import REFERENCIAS, MODALIDADES, resumir, verificar
from tests.utilidades import JSON_ORIGINAL

SHA = hashlib.sha256(JSON_ORIGINAL.read_bytes()).hexdigest()
TIEMPOS = {("secuencial", 0): 2.0, ("multiproceso", 1): 4.0, ("multiproceso", 2): 1.0}


def filas_validas():
    filas = []
    for n in (10_000, 100_000):
        ref = REFERENCIAS[n]
        for repeticion in (1, 2, 3):
            for modo, trabajadores in MODALIDADES:
                filas.append({
                    "serie_id": "serie_prueba", "orden": str(len(filas) + 1), "tamano": str(n),
                    "modo": modo, "trabajadores": str(trabajadores), "tamano_lote": "100",
                    "semilla": "2026", "probabilidad": "0.1", "demora_min": "20",
                    "repeticion": str(repeticion), "estado": "completada",
                    "jornadas_solicitadas": str(n), "jornadas_completadas": str(n),
                    "segundos": repr(TIEMPOS[(modo, trabajadores)] * n / 10_000 + repeticion / 100),
                    "entregas_puntuales": str(ref["entregas_puntuales"]),
                    "entregas_tardias": str(ref["entregas_tardias"]),
                    "jornadas_puntuales": str(ref.get("jornadas_puntuales", 1)),
                    "retraso_total_min": str(ref.get("retraso_total_min", 1)),
                    "costo_total_usd": str(ref.get("costo_total_usd", 1)),
                    "V1_entregas_tardias": str(ref["V1_entregas_tardias"]),
                    "V2_entregas_tardias": str(ref["V2_entregas_tardias"]),
                    "json_sha256": SHA,
                })
    return filas


class VerificacionTest(unittest.TestCase):
    def test_filas_validas_aprueban(self):
        errores, ok = verificar(filas_validas(), SHA)
        self.assertEqual(errores, [])
        self.assertGreater(len(ok), 100)

    def assertDetecta(self, filas, texto):
        errores, _ = verificar(filas, SHA)
        self.assertTrue(any(texto in e for e in errores), errores)

    def test_registro_faltante(self):
        self.assertDetecta(filas_validas()[:-1], "faltantes")

    def test_registro_repetido(self):
        filas = filas_validas()
        filas[-1] = dict(filas[0])
        self.assertDetecta(filas, "repetidas")

    def test_ejecucion_no_completa(self):
        filas = filas_validas()
        filas[4]["estado"] = "cancelada"
        filas[4]["jornadas_completadas"] = "5000"
        self.assertDetecta(filas, "estado completada")
        self.assertDetecta(filas, "jornadas completadas = N")

    def test_configuracion_diferente(self):
        filas = filas_validas()
        filas[2]["semilla"] = "1"
        self.assertDetecta(filas, "semilla 2026")
        filas = filas_validas()
        filas[3]["json_sha256"] = "otro"
        self.assertDetecta(filas, "JSON original")

    def test_acumuladores_distintos_entre_modos(self):
        filas = filas_validas()
        filas[5]["V1_entregas_tardias"] = "479"
        self.assertDetecta(filas, "acumuladores enteros idénticos")

    def test_entregas_distintas_de_12_n(self):
        filas = filas_validas()
        filas[0]["entregas_tardias"] = "1585"
        self.assertDetecta(filas, "entregas = 12 × N")


class ResumenTest(unittest.TestCase):
    def test_metricas(self):
        resumen = {(int(r["tamano"]), r["modo"], r["trabajadores"]): r
                   for r in resumir(filas_validas())}
        sec = resumen[(10_000, "secuencial", 0)]
        p2 = resumen[(10_000, "multiproceso", 2)]
        self.assertAlmostEqual(float(sec["promedio_s"]), 2.02)
        self.assertAlmostEqual(float(sec["minimo_s"]), 2.01)
        self.assertAlmostEqual(float(sec["maximo_s"]), 2.03)
        self.assertAlmostEqual(float(sec["rendimiento_jornadas_s"]), 10_000 / 2.02)
        self.assertEqual(sec["aceleramiento_S"], "")
        self.assertEqual(sec["eficiencia_E"], "")
        self.assertAlmostEqual(float(p2["aceleramiento_S"]), 2.02 / 1.02)
        self.assertAlmostEqual(float(p2["eficiencia_E"]), 2.02 / 1.02 / 2)
        p1 = resumen[(100_000, "multiproceso", 1)]
        self.assertAlmostEqual(float(p1["aceleramiento_S"]), 20.02 / 40.02)


if __name__ == "__main__":
    unittest.main()
