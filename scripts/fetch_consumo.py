"""Actualiza data/consumo.json con las encuestas de consumo de la API del INDEC.

Supermercados, autoservicios mayoristas, centros de compras, electrodomésticos y tendencia de negocios del comercio.
La historia inicial salió de las planillas públicas del INDEC (indec.gob.ar, Comercio y Tendencia de negocios).

La API entrega cada tabla en filas con muchas columnas (cuadro, serie, precios, rubro...). Para no depender de cómo se
escribe cada categoría, una serie se reconoce por sus números: se acepta solo la combinación de columnas que coincide
con lo ya guardado. Si ninguna coincide, queda lo que había, con su fecha, y se avisa en el registro.

Necesita INDEC_TOKEN, que nunca se escribe en la salida. Lo corre la Action indec.yml.
"""
import json, os, sys
from collections import defaultdict
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from fetch_indec import TOKEN, fecha_mes, pedir

SALIDA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "consumo.json")
BASE = "cuadro_web,periodo,tipo_de_indicador,tipo_de_indicador_descripcion,"
TABLAS = {   # tabla: (columnas que identifican cada fila, series que salen de ahí)
    "encuesta_supermercados": (BASE + "jurisdiccion_nom,serie,tipo_de_precios,grupo_de_articulos,canal_de_venta,medio_de_pago,unidad_de_medida",
                               ["superReal", "superPrecios", "superVentas", "superEfectivo", "superDebito", "superCredito", "superOtros"]),
    "encuesta_autoservicios": (BASE + "area_geografica_nom,serie,tipo_de_precios,grupo_de_articulos,canal_de_venta,medio_de_pago,tipo_de_comprobante,unidad_de_medida", ["mayorReal"]),
    "centros_compras": (BASE + "area_geografica_nom,serie,tipo_de_precios,rubro,unidad_de_medida", ["shopReal"]),
    "encuesta_electrodomesticos": (BASE + "area_geografica_nom,tipo_de_precios,grupo_de_articulos,articulo,canal_de_venta,medio_de_pago,unidad_de_medida",
                                   ["uTele", "uHela", "uLava", "uCelu"]),
    "etn_comercio": ("cuadro_web,periodo,periodo_referencia,tipo_de_indicador,tipo_de_indicador_descripcion,sector_encuestado,pregunta_respondida,respuesta_seleccionada,unidad_de_medida", ["confianza"]),
}
ESCALAS = (1, 1e-3, 1e3, 1e-6, 1e6)   # la API puede dar pesos, miles o millones
VENTANA = 26                          # meses que se bajan para reconocer la serie y traer revisiones
MINIMO = 12                           # meses en común para aceptar una coincidencia


def mes_menos(fecha, k):
    t = int(fecha[:4]) * 12 + int(fecha[5:7]) - 1 - k
    return "%04d%02d" % (t // 12, t % 12 + 1)


def agrupar(filas, columnas):
    dims = [c for c in columnas.split(",") if c not in ("periodo", "periodo_referencia")]
    g = defaultdict(dict)
    for f in filas:
        try:
            v = float(f["valor"])
        except (TypeError, ValueError):
            continue
        g[tuple(str(f.get(c)) for c in dims)][fecha_mes(str(f["periodo"]))] = v
    return g


def reconocer(guardada, grupos):
    """Devuelve los puntos del grupo que coincide con la serie guardada, o None."""
    base, mejor = dict(guardada), None
    for clave, pts in grupos.items():
        comunes = [a for a in pts if a in base]
        if len(comunes) < MINIMO:
            continue
        for e in ESCALAS:
            ok = sum(abs(pts[a] * e - base[a]) <= max(0.06, abs(base[a]) * 0.002) for a in comunes) / len(comunes)
            if ok >= 0.8 and (mejor is None or (ok, len(pts)) > mejor[0]):   # hasta un 20% de meses corregidos
                mejor = ((ok, len(pts)), clave, {a: round(v * e, 4) for a, v in pts.items()})
    return mejor and mejor[1:]


def main():
    if not TOKEN:
        sys.exit("Falta INDEC_TOKEN")
    with open(SALIDA, encoding="utf-8") as fh:
        doc = json.load(fh)
    S, cambio = doc["series"], False
    for tabla, (cols, claves) in TABLAS.items():
        try:
            ultimo = max(S[k][-1][0] for k in claves)
            tope = pedir_ultimo(tabla)
            if tope and fecha_mes(tope) <= min(S[k][-1][0] for k in claves):
                print("%-28s sin meses nuevos (%s)" % (tabla, tope))
                continue
            grupos = agrupar(pedir(tabla, {"periodo": "gte." + mes_menos(ultimo, VENTANA), "order": cols}), cols)
        except Exception as e:   # una tabla caída no frena las demás
            print("FALLO", tabla, str(e)[:160])
            continue
        for k in claves:
            r = reconocer(S[k], grupos)
            if not r:
                print("AVISO %s: ninguna de las %d series de %s coincide; queda %s" % (k, len(grupos), tabla, S[k][-1][0]))
                continue
            nuevo = dict(S[k]); nuevo.update(r[1]); nuevo = [[a, nuevo[a]] for a in sorted(nuevo)]
            cambio |= nuevo != S[k]; S[k] = nuevo
            print("%-14s hasta %s  <- %s" % (k, nuevo[-1][0], " | ".join(c for c in r[0] if c not in ("None", ""))[:150]))
    if cambio:
        doc["generado"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(SALIDA, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, ensure_ascii=False, separators=(",", ":"))


def pedir_ultimo(tabla):
    """Último período publicado, sin bajar la tabla entera."""
    import urllib.parse, urllib.request
    from fetch_indec import BASE as RAIZ
    url = RAIZ + tabla + "?" + urllib.parse.urlencode({"select": "periodo", "order": "periodo.desc", "limit": 1}, safe=".,")
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + TOKEN, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        f = json.load(r)
    return str(f[0]["periodo"]) if f else None


if __name__ == "__main__":
    main()
