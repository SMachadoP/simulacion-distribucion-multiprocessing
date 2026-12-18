"""Verifica resultados/mediciones.csv y genera el resumen de tiempos.

Uso:  python -m analisis.resumen [--resultados resultados]

Produce, solo si todas las verificaciones pasan:
- resultados/resumen.csv        tiempos, promedio, mínimo, máximo, rendimiento, S y E
- resultados/tabla_resumen.md   la misma tabla e indicadores, listos para el informe
Siempre produce resultados/verificacion.md con cada comprobación y su resultado.
Solo usa la biblioteca estándar.
"""

import argparse
import csv
import hashlib
import statistics
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
TAMANOS = (10_000, 100_000)
MODALIDADES = (("secuencial", 0), ("multiproceso", 1), ("multiproceso", 2))
REPETICIONES = (1, 2, 3)
PARAMETROS = {"semilla": "2026", "tamano_lote": "100", "probabilidad": "0.1", "demora_min": "20"}
ENTREGAS_POR_JORNADA = 12

# Referencias para verificar (nunca sustituyen a la simulación).
REFERENCIAS = {
    10_000: {"entregas_puntuales": 118416, "entregas_tardias": 1584,
             "jornadas_puntuales": 8500, "retraso_total_min": 17842,
             "costo_total_usd": 1223760, "V1_entregas_tardias": 478,
             "V2_entregas_tardias": 1106},
    100_000: {"entregas_puntuales": 1184044, "entregas_tardias": 15956,
              "V1_entregas_tardias": 4915, "V2_entregas_tardias": 11041},
}


def etiqueta(modo, trabajadores):
    return "Secuencial" if modo == "secuencial" else f"Multiproceso p={trabajadores}"


def leer_mediciones(ruta):
    with Path(ruta).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def columnas_enteras(columnas):
    base = ["jornadas_completadas", "entregas_puntuales", "entregas_tardias",
            "jornadas_puntuales", "retraso_total_min", "costo_total_usd"]
    por_ruta = [c for c in columnas if c.endswith(("_entregas_puntuales", "_entregas_tardias",
                                                   "_retraso_total_min"))
                and c not in base]
    return base + por_ruta


def verificar(filas, sha256_json):
    """Devuelve (errores, comprobaciones_superadas)."""
    errores, ok = [], []

    def comprobar(condicion, texto):
        (ok if condicion else errores).append(texto)

    comprobar(len(filas) == 18, f"Hay 18 registros (encontrados: {len(filas)})")
    claves = [(int(f["tamano"]), f["modo"], int(f["trabajadores"]), int(f["repeticion"]))
              for f in filas]
    esperadas = {(n, m, t, r) for n in TAMANOS for m, t in MODALIDADES for r in REPETICIONES}
    repetidas = sorted({k for k in claves if claves.count(k) > 1})
    comprobar(not repetidas, f"Sin combinaciones repetidas {repetidas or ''}".strip())
    faltantes = sorted(esperadas - set(claves))
    comprobar(not faltantes, f"Sin combinaciones faltantes {faltantes or ''}".strip())
    extra = sorted(set(claves) - esperadas)
    comprobar(not extra, f"Sin combinaciones fuera del plan {extra or ''}".strip())
    comprobar(len({f["serie_id"] for f in filas}) == 1, "Todas las filas son de una misma serie")

    for f in filas:
        n = int(f["tamano"])
        nombre = f"orden {f['orden']} ({n}, {f['modo']}, p={f['trabajadores']}, rep {f['repeticion']})"
        comprobar(f["estado"] == "completada", f"{nombre}: estado completada ({f['estado']})")
        comprobar(int(f["jornadas_solicitadas"]) == n and int(f["jornadas_completadas"]) == n,
                  f"{nombre}: jornadas completadas = N")
        entregas = int(f["entregas_puntuales"]) + int(f["entregas_tardias"])
        comprobar(entregas == ENTREGAS_POR_JORNADA * n, f"{nombre}: entregas = 12 × N ({entregas})")
        distintos = {k: f[k] for k, v in PARAMETROS.items() if f[k] != v}
        comprobar(not distintos, f"{nombre}: semilla 2026, lote 100, p 0.10, demora 20 "
                                 f"{distintos or ''}".strip())
        comprobar(f["json_sha256"] == sha256_json, f"{nombre}: JSON original (SHA-256)")
        comprobar(float(f["segundos"]) > 0, f"{nombre}: tiempo positivo")

    enteras = columnas_enteras(list(filas[0].keys())) if filas else []
    for n in TAMANOS:
        grupo = [f for f in filas if int(f["tamano"]) == n]
        if not grupo:
            continue
        distintas = [c for c in enteras if len({f[c] for f in grupo}) != 1]
        comprobar(not distintas, f"N={n}: acumuladores enteros idénticos en los "
                                 f"{len(grupo)} registros {distintas or ''}".strip())
        for clave, valor in REFERENCIAS[n].items():
            observados = {int(f[clave]) for f in grupo}
            comprobar(observados == {valor}, f"N={n}: {clave} = {valor} (observado {sorted(observados)})")
    return errores, ok


def resumir(filas):
    resumen = []
    promedios = {}
    for n in TAMANOS:
        for modo, trabajadores in MODALIDADES:
            grupo = sorted((f for f in filas if int(f["tamano"]) == n and f["modo"] == modo
                            and int(f["trabajadores"]) == trabajadores),
                           key=lambda f: int(f["repeticion"]))
            tiempos = [float(f["segundos"]) for f in grupo]
            promedio = statistics.fmean(tiempos)
            promedios[(n, modo, trabajadores)] = promedio
            fila = {"tamano": n, "modo": modo, "trabajadores": trabajadores,
                    "modalidad": etiqueta(modo, trabajadores)}
            for repeticion, tiempo in zip(REPETICIONES, tiempos):
                fila[f"t{repeticion}_s"] = repr(tiempo)
            fila.update({
                "promedio_s": repr(promedio), "minimo_s": repr(min(tiempos)),
                "maximo_s": repr(max(tiempos)), "desv_est_s": repr(statistics.stdev(tiempos)),
                "rendimiento_jornadas_s": repr(n / promedio),
                "aceleramiento_S": "", "eficiencia_E": "",
            })
            if modo == "multiproceso":
                s = promedios[(n, "secuencial", 0)] / promedio
                fila["aceleramiento_S"] = repr(s)
                fila["eficiencia_E"] = repr(s / trabajadores)
            resumen.append(fila)
    return resumen


def escribir_csv(ruta, filas):
    with Path(ruta).open("w", newline="", encoding="utf-8") as f:
        escritor = csv.DictWriter(f, list(filas[0].keys()))
        escritor.writeheader()
        escritor.writerows(filas)


def tabla_markdown(resumen, filas):
    def num(texto, decimales=3):
        return "—" if texto == "" else f"{float(texto):.{decimales}f}"

    lineas = [
        "# Tabla de tiempos (generada desde resultados/mediciones.csv)",
        "",
        "No editar a mano: regenerar con `python -m analisis.resumen`.",
        f"Serie: `{filas[0]['serie_id']}`. Tiempos en segundos, medidos con la aplicación GUI.",
        "",
        "| N | Modalidad | t1 | t2 | t3 | Promedio | Mín. | Máx. | Rendimiento (jornadas/s) | S = Ts/Tp | E = S/p |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for r in resumen:
        lineas.append(
            f"| {r['tamano']:,} | {r['modalidad']} | {num(r['t1_s'])} | {num(r['t2_s'])} | "
            f"{num(r['t3_s'])} | {num(r['promedio_s'])} | {num(r['minimo_s'])} | "
            f"{num(r['maximo_s'])} | {num(r['rendimiento_jornadas_s'], 0)} | "
            f"{num(r['aceleramiento_S'])} | {num(r['eficiencia_E'])} |".replace(",", " "))
    lineas += ["", "## Indicadores empresariales (idénticos en las 9 ejecuciones de cada N)", "",
               "| Indicador | N = 10 000 | N = 100 000 |", "|---|---:|---:|"]
    por_n = {n: next(f for f in filas if int(f["tamano"]) == n) for n in TAMANOS}
    vehiculos = [c[:-len("_entregas_tardias")] for c in filas[0]
                 if c.endswith("_entregas_tardias") and c != "entregas_tardias"]
    indicadores = [
        ("Entregas puntuales", "entregas_puntuales", None),
        ("Entregas tardías", "entregas_tardias", None),
        ("Entregas puntuales (%)", "pct_entregas_puntuales", 4),
        ("Jornadas completamente puntuales", "jornadas_puntuales", None),
        ("Jornadas completamente puntuales (%)", "pct_jornadas_puntuales", 4),
        ("Retraso acumulado (min)", "retraso_total_min", None),
        ("Retraso promedio por entrega (min)", "retraso_promedio_min", 6),
        ("Costo acumulado (USD)", "costo_total_usd", None),
        ("Costo promedio diario (USD)", "costo_promedio_diario_usd", 4),
    ]
    for v in vehiculos:
        indicadores += [(f"{v}: entregas puntuales (%)", f"{v}_pct_puntuales", 4),
                        (f"{v}: entregas tardías", f"{v}_entregas_tardias", None)]
    indicadores.append(("¿Alcanza la meta del 95 % de jornadas puntuales?", "alcanza_meta", "texto"))
    for nombre, clave, decimales in indicadores:
        celdas = []
        for n in TAMANOS:
            valor = por_n[n][clave]
            if decimales == "texto":
                celdas.append("sí" if valor == "si" else "no")
            elif decimales is None:
                celdas.append(f"{int(float(valor)):,}".replace(",", " "))
            else:
                celdas.append(f"{float(valor):.{decimales}f}")
        lineas.append(f"| {nombre} | {celdas[0]} | {celdas[1]} |")
    return "\n".join(lineas) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m analisis.resumen")
    parser.add_argument("--resultados", default=str(RAIZ / "resultados"))
    parser.add_argument("--config", default=str(RAIZ / "caso_distribucion.json"))
    args = parser.parse_args(argv)
    carpeta = Path(args.resultados)
    filas = leer_mediciones(carpeta / "mediciones.csv")
    sha256_json = hashlib.sha256(Path(args.config).read_bytes()).hexdigest()
    errores, ok = verificar(filas, sha256_json)
    informe = ["# Verificación de resultados/mediciones.csv", "",
               "Generado por `python -m analisis.resumen`.", "",
               f"Resultado: **{'APROBADA' if not errores else 'NO APROBADA'}** "
               f"({len(ok)} comprobaciones superadas, {len(errores)} fallidas).", ""]
    if errores:
        informe += ["## Fallidas", ""] + [f"- ✗ {e}" for e in errores] + [""]
    informe += ["## Superadas", ""] + [f"- ✓ {o}" for o in ok]
    (carpeta / "verificacion.md").write_text("\n".join(informe) + "\n", encoding="utf-8")
    if errores:
        print(f"Verificación NO aprobada: {len(errores)} problemas (ver verificacion.md)")
        return 1
    resumen = resumir(filas)
    escribir_csv(carpeta / "resumen.csv", resumen)
    (carpeta / "tabla_resumen.md").write_text(tabla_markdown(resumen, filas), encoding="utf-8")
    print(f"Verificación aprobada ({len(ok)} comprobaciones). "
          "Generados resumen.csv, tabla_resumen.md y verificacion.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
