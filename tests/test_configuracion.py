import json
import tempfile
import unittest
from pathlib import Path

from distribucion.configuracion import (
    CargadorConfiguracion, Configuracion, ErrorConfiguracion, formatear_hora,
)
from tests.utilidades import JSON_ORIGINAL


def datos_originales():
    return json.loads(JSON_ORIGINAL.read_text(encoding="utf-8"))


class CargaValidaTest(unittest.TestCase):
    def test_carga_el_json_original(self):
        config = CargadorConfiguracion.cargar(JSON_ORIGINAL)
        self.assertEqual(formatear_hora(config.hora_salida), "08:00")
        self.assertEqual(formatear_hora(config.hora_limite), "12:00")
        self.assertEqual((config.dias, config.semilla_base), (10000, 2026))
        self.assertEqual(config.probabilidad_incidente, 0.1)
        self.assertEqual(config.entregas_por_jornada, 12)
        self.assertEqual([r.vehiculo_id for r in config.rutas], ["V1", "V2"])

    def test_sustituir_parametros_no_modifica_el_archivo(self):
        antes = JSON_ORIGINAL.read_bytes()
        config = CargadorConfiguracion.cargar(JSON_ORIGINAL).con_parametros(
            dias=5, semilla_base=1, probabilidad_incidente=0.5, demora_incidente=7)
        self.assertEqual((config.dias, config.semilla_base,
                          config.probabilidad_incidente, config.demora_incidente),
                         (5, 1, 0.5, 7))
        self.assertEqual(JSON_ORIGINAL.read_bytes(), antes)


class CargaInvalidaTest(unittest.TestCase):
    def setUp(self):
        self.directorio = tempfile.TemporaryDirectory()
        self.addCleanup(self.directorio.cleanup)

    def _escribir(self, contenido):
        archivo = Path(self.directorio.name) / "caso.json"
        archivo.write_text(contenido, encoding="utf-8")
        return archivo

    def test_archivo_ausente(self):
        with self.assertRaisesRegex(ErrorConfiguracion, "No existe"):
            CargadorConfiguracion.cargar(Path(self.directorio.name) / "nada.json")

    def test_json_mal_formado(self):
        with self.assertRaisesRegex(ErrorConfiguracion, "mal formado"):
            CargadorConfiguracion.cargar(self._escribir('{"dias": 10,'))

    def test_json_con_valor_no_finito(self):
        texto = json.dumps(datos_originales()).replace('"dias": 10000', '"dias": NaN')
        with self.assertRaisesRegex(ErrorConfiguracion, "no finito"):
            CargadorConfiguracion.cargar(self._escribir(texto))

    def test_raiz_que_no_es_objeto(self):
        with self.assertRaises(ErrorConfiguracion):
            CargadorConfiguracion.cargar(self._escribir("[1, 2]"))

    def test_configuraciones_invalidas(self):
        def cambiar(**cambios):
            def aplicar(d):
                d.update(cambios)
            return aplicar

        def en_parada(ruta, parada, **cambios):
            def aplicar(d):
                d["rutas"][ruta]["paradas"][parada].update(cambios)
            return aplicar

        def quitar(clave):
            return lambda d: d.pop(clave)

        casos = {
            "dias booleano": cambiar(dias=True),
            "dias decimal": cambiar(dias=10.5),
            "dias cero": cambiar(dias=0),
            "dias texto": cambiar(dias="10"),
            "semilla negativa": cambiar(semilla_base=-1),
            "trabajadores cero": cambiar(trabajadores=0),
            "lote cero": cambiar(tamano_lote=0),
            "probabilidad mayor a 1": cambiar(probabilidad_incidente=1.5),
            "probabilidad negativa": cambiar(probabilidad_incidente=-0.1),
            "probabilidad booleana": cambiar(probabilidad_incidente=True),
            "demora decimal": cambiar(demora_incidente_minutos=2.5),
            "demora negativa": cambiar(demora_incidente_minutos=-1),
            "costo negativo": cambiar(costo_vehiculo_usd=-5),
            "meta mayor a 1": cambiar(meta_jornadas_puntuales=1.2),
            "hora mal escrita": cambiar(hora_salida="8:00"),
            "hora inexistente": cambiar(hora_limite="25:00"),
            "limite no posterior a la salida": cambiar(hora_limite="08:00"),
            "descarga invertida": cambiar(descarga_min_minutos=30),
            "clave faltante": quitar("rutas"),
            "clave desconocida": cambiar(extra=1),
            "rutas no es lista": cambiar(rutas={}),
            "viaje invertido": en_parada(0, 0, viaje_min_minutos=40),
            "viaje decimal": en_parada(0, 0, viaje_min_minutos=15.5),
            "ruta discontinua": en_parada(0, 2, origen_id="R05"),
            "primer origen no es DEP": en_parada(0, 0, origen_id="R99"),
            "cliente repetido": en_parada(1, 0, cliente_id="R01"),
            "cliente sin texto": en_parada(0, 0, cliente_id=""),
            "parada sin clave": lambda d: d["rutas"][0]["paradas"][0].pop("origen_id"),
            "una sola ruta": lambda d: d["rutas"].pop(),
            "ruta con 5 paradas": lambda d: d["rutas"][0]["paradas"].pop(),
            "vehiculo repetido": lambda d: d["rutas"][1].update(vehiculo_id="V1"),
        }
        for nombre, modificar in casos.items():
            with self.subTest(nombre):
                datos = datos_originales()
                modificar(datos)
                archivo = self._escribir(json.dumps(datos))
                with self.assertRaises(ErrorConfiguracion):
                    CargadorConfiguracion.cargar(archivo)

    def test_sustitucion_invalida_en_memoria_se_rechaza(self):
        config = CargadorConfiguracion.cargar(JSON_ORIGINAL)
        for cambios in ({"probabilidad_incidente": float("nan")},
                        {"probabilidad_incidente": 2},
                        {"demora_incidente": True},
                        {"dias": 0},
                        {"semilla_base": -3}):
            with self.subTest(cambios), self.assertRaises(ErrorConfiguracion):
                config.con_parametros(**cambios)

    def test_configuracion_directa_rechaza_booleanos_como_enteros(self):
        config = CargadorConfiguracion.cargar(JSON_ORIGINAL)
        with self.assertRaises(ErrorConfiguracion):
            Configuracion(**{**config.__dict__, "tamano_lote": True})


if __name__ == "__main__":
    unittest.main()
