"""Elige la noticia del día y la guarda en data/diaria.json.

Corre después de build_indicadores.py. No usa inteligencia artificial ni claves: compara lo que hay hoy con lo que
había en la corrida anterior, puntúa lo nuevo y arma el texto con las cifras de las series.

Qué puede ser noticia:
  - una publicación nueva (inflación, empleo, comercio exterior, resultado fiscal...);
  - una operación (dólares que el Banco Central compró o vendió);
  - un movimiento (reservas, riesgo país, dólares, tasas, créditos), más arriba cuanto más raro es.

Reglas: una sola por día; no se cuenta dos veces el mismo dato; no se repite el tema de los tres días anteriores si hay
otra cosa; y durante el día solo se cambia si se publica un dato de más peso o uno más nuevo de lo mismo. Los días sin
novedades (feriados, fines de semana) va el último dato publicado que todavía no se contó, y se dice que es eso. Ese
relleno nunca es el dato que el Inicio ya muestra en grande, y deja su lugar si más tarde aparece una novedad.

Los titulares de los medios salen de news.json: solo título, medio y enlace.
Para probar otra fecha: ECONO_HOY=2026-12-24 python scripts/build_diaria.py
"""
import datetime as dt, json, os, re, statistics as st, sys, unicodedata

RAIZ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DIR = os.environ.get("ECONO_DATOS") or os.path.join(RAIZ, "data")
SALIDA = os.path.join(DIR, "diaria.json")
GUARDA = 60          # cuántas noticias viejas se conservan
AHORA = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)   # hora de Buenos Aires
HOY = os.environ.get("ECONO_HOY") or AHORA.date().isoformat()

def leer(ruta, falta=None):
    try:
        with open(ruta, encoding="utf-8") as fh: return json.load(fh)
    except (OSError, ValueError):
        if falta is None: raise
        return falta

I = leer(os.path.join(DIR, "indicadores.json")); X = {x["id"]: x for x in I["inds"]}
R = {k: (v if isinstance(v, list) else v["points"]) for k, v in leer(os.path.join(DIR, "resumen.json"))["series"].items()}
NOT = leer(os.environ.get("ECONO_NEWS") or os.path.join(RAIZ, "news.json"), {}).get("items", [])
PREV = leer(SALIDA, {"notas": [], "vistos": {}})

MESL = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
D = lambda s: dt.date.fromisoformat(s[:10])
dias = lambda a, b: (D(a) - D(b)).days
def n(v, d=0): return f"{abs(v):,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
def fecha(s, anio=False): return f"{int(s[8:10])} de {MESL[int(s[5:7]) - 1]}" + (f" de {s[:4]}" if anio or s[:4] != HOY[:4] else "")
def frase(t): return t.strip().rstrip(".")
def minus(t): return t[0].lower() + t[1:]

# ---------- cuándo apareció cada dato ----------
vistos = dict(PREV["vistos"]); primera = not vistos
fin = lambda x: (x["ser"].get("b") or x["ser"]["d"])["fin"]
for x in X.values():
    v = vistos.get(x["id"])
    if not v or v[0] < fin(x): vistos[x["id"]] = [fin(x), None if primera or not v else HOY]   # None: ya estaba cuando empezó el registro, o es un indicador recién agregado a la web
def estreno(id): return vistos[id][1]

# ---------- candidatas ----------
C = []
def candidata(id, puntos, tipo, tit, txt, dato=None, ref=None, comps=None):
    """dato: fecha del dato; ref: por qué vale (para revisar la elección en el registro)."""
    x = X[id]; C.append(dict(id=id, puntos=round(puntos, 1), tipo=tipo, tit=frase(tit), txt=txt, dato=dato or fin(x), ref=ref or "", comps=comps))

# publicaciones: peso de cada una. Los datos que salen juntos cuentan como una sola (el principal).
PESO = dict(infM=100, pobreza=98, desoc=94, emae=92, primario=88, saldo=86, sueldo=84, canasta=80, pbi=90, camRes=78, cc=76, deuda=88, recaud=80, ipi=74, informal=72, super=73, confia=60, cemento=66, smvm=70, ripte=62, haber=58)
def antes(x):
    ps = [(c["etq"].split(" (")[0].lower(), c["val"]) for c in x["comps"]]
    return " ".join(f"{e[0].upper() + e[1:]}: {v.replace(' M', ' millones').replace(' bill.', ' billones')}." for e, v in ps)
for id, peso in PESO.items():
    e = estreno(id) if id in X else None
    if not e or dias(HOY, e) > 3: continue
    x = X[id]; fr = re.split(r"(?<=\.) ", x["resp"]); a = antes(x)
    candidata(id, peso - 7 * dias(HOY, e), "Dato nuevo", fr[0], " ".join(fr[1:] + ([a] if a else [])), ref="publicación nueva")

# reserva para los días sin novedades: el último dato publicado de cada tema, si todavía no se contó
RELLENO = "Último dato publicado"; EN_GRANDE = "infM"   # el que el Inicio abre en el gráfico grande (ver inicio() en app.js)
for id, peso in PESO.items():
    if id == EN_GRANDE or id not in X or any(c["id"] == id for c in C): continue
    x = X[id]; fr = re.split(r"(?<=\.) ", x["resp"]); a = antes(x); viejo = dias(HOY, fin(x))
    if viejo <= 200: candidata(id, 14 + peso / 5 - viejo / 12, RELLENO, fr[0], " ".join(fr[1:] + ([a] if a else [])), ref="reserva")

def raro(c, hist):   # 0 a 1: qué parte de los movimientos de los últimos meses fue más chica que este
    h = [abs(z) for z in hist]; return sum(z < abs(c) for z in h) / max(1, len(h))
def extremo(s, mayor=True):   # desde cuándo no había un valor tan alto (o tan bajo): fecha, o None si nunca en la serie
    u = s[-1][1]
    for a, v in reversed(s[:-1]):
        if (v >= u) if mayor else (v <= u): return a
    return None
def fresco(id, f): e = estreno(id); return (max(0, 12 - 4 * dias(HOY, e)) if e and dias(e, f) <= 7 else 0) - 5 * max(0, dias(HOY, f) - 3)   # los datos diarios llegan con 2 o 3 días de demora

# operaciones del Banco Central
def comps_compras(s):   # una compra de un día no se compara con el mismo día del año pasado: contra la anterior y contra el promedio reciente
    v = s[-1][1]; ult = [x for _, x in s[-21:-1]]; o = []
    for etq, r in ((f"Día anterior ({int(s[-2][0][8:10])} {MESL[int(s[-2][0][5:7]) - 1][:3]} {s[-2][0][:4]})", s[-2][1]), (f"Promedio de los {len(ult)} días informados antes", sum(ult) / len(ult))):
        d = round(v) - round(r); t = "neutro" if not d else "bien" if d > 0 else "mal"; sg = "−" if round(r) < 0 else ""
        o.append(dict(etq=etq, val=f"{sg}US$ {n(abs(r))} M", txt="= sin cambios" if not d else ("▲ " if d > 0 else "▼ ") + f"US$ {n(abs(d))} M", tono=t, pal="" if not d else {"bien": "mejor", "mal": "peor"}[t]))
    return o

s = R["comprasDivisas"]; f0, v = s[-1]
if "compras" in X and abs(v) >= 1:
    mes = [z for a, z in s if a[:7] == f0[:7]]; tot = sum(mes); d = extremo(s, v > 0); h = raro(v, [z for _, z in s[-120:-1]]); racha = 0
    for _, z in reversed(s):
        if (z > 0) != (v > 0) or z == 0: break
        racha += 1
    lej = d and dias(f0, d) >= 20
    t = f"El Banco Central {'compró' if v > 0 else 'vendió'} US$ {n(v)} millones" + (f", {'la mayor compra' if v > 0 else 'la mayor venta'} desde el {fecha(d)}" if lej else " en un día")
    x_ = f"Fue el {fecha(f0)}, el último día informado. En {MESL[int(f0[5:7]) - 1]} lleva {'comprados' if tot > 0 else 'vendidos'} US$ {n(tot)} millones netos" + (f", con {racha} días seguidos de {'compras' if v > 0 else 'ventas'}." if racha >= 4 else ".")
    candidata("compras", 44 + 26 * h + (10 if lej else 0) + fresco("compras", f0), "Operación", t, x_, f0, f"más grande que el {h:.0%} de los últimos días", comps_compras(s))

def contra(id, s):   # las comparaciones, contadas desde la fecha del dato de la noticia (los feriados repiten el último valor)
    x = X[id]; f1, v1 = s[-1]; hace = lambda f: next(((a, v) for a, v in reversed(s) if a <= f), None); o = []
    for etq, r in (("Dato anterior", s[-2]), ("Un mes antes", hace((D(f1) - dt.timedelta(days=30)).isoformat())), ("Un año antes", hace(f"{int(f1[:4]) - 1}{f1[4:]}"))):
        if not r: continue
        pct = x["tipo"] == "pct"; c = (v1 / r[1] - 1) * 100 if pct else v1 - r[1]; d = 0 if x["tipo"] == "pb" else 1; igual = round(abs(c), d) == 0
        tono = "neutro" if igual or not x["dirr"] else "bien" if (c > 0) == (x["dirr"] > 0) else "mal"
        p, suf, dec, q = I["F"][x["k"]]
        o.append(dict(etq=f"{etq} ({int(r[0][8:10])} {MESL[int(r[0][5:7]) - 1][:3]} {r[0][:4]})", val=p + n(r[1] / q, dec) + suf, txt="= sin cambios" if igual else ("▲ " if c > 0 else "▼ ") + n(c, d) + {"pct": "%", "pp": " pp", "pb": " pb"}[x["tipo"]], tono=tono, pal="" if igual else {"bien": "mejor", "mal": "peor", "neutro": "neutral"}[tono]))
    return o

def movimiento(id, serie, nombre, pct, unidad, base, sube, baja, alto="el valor más alto", bajo="el valor más bajo", dec=0, que="", record=True, dif_=None, largo=None):
    if id not in X: return
    s = [(a[:10], v) for a, v in serie if v is not None]; (f1, v1), (f0, v0) = s[-1], s[-2]
    if v1 == v0:   # los fines de semana repiten el último valor: se busca el último cambio real
        i = len(s) - 1
        while i > 0 and s[i][1] == v1: i -= 1
        f1, v1 = s[i + 1]; f0, v0 = s[i]; s = s[:i + 2]
    if dias(HOY, f1) > 8: return
    c = (v1 / v0 - 1) * 100 if pct else v1 - v0
    hist = [((b[1] / a[1] - 1) * 100 if pct else b[1] - a[1]) for a, b in zip(s[-121:-2], s[-120:-1]) if a[1] and b[1] != a[1]]; h = raro(c, hist)
    # máximo o mínimo: solo donde dice algo (los montos en pesos suben siempre por la inflación) y con la historia más larga que haya
    d = extremo(([[a, v] for a, v in largo if a < s[0][0]] if largo else []) + s, c > 0) if record else f1; lej = d is not None and dias(f1, d) >= 60
    val = unidad(v1); dif = (n(c, 1) + "%") if pct else (dif_ or unidad)(abs(c))
    if round(abs(c), 1 if pct else dec) == 0 or (h < .3 and not lej): return   # un cambio mínimo no es noticia
    t = f"{nombre} {sube if c > 0 else baja} {val}" + (f", {alto if c > 0 else bajo} desde {'el ' + fecha(d) if dias(f1, d) < 330 else MESL[int(d[5:7]) - 1] + ' de ' + d[:4]}" if lej else "")
    mes = next((z for z in reversed(s) if dias(f1, z[0]) >= 30), None)
    x_ = f"Es el dato del {fecha(f1)}: {dif} {'más' if c > 0 else 'menos'} que el anterior."
    if mes: x_ += f" Un mes antes, {unidad(mes[1])}."
    candidata(id, base + 30 * h + (14 if lej else 0) + fresco(id, f1), "Movimiento", t, x_ + que, f1, f"más grande que el {h:.0%} de los últimos cambios", contra(id, s))

usd = lambda v: f"US$ {n(v)} millones"; ars = lambda v: f"$ {n(v)}"; bill = lambda v: f"$ {n(v / 1e6, 1)} billones"; pc = lambda v: f"{n(v, 1)}%"
movimiento("reservas", R["reservas"], "Las reservas del Banco Central", False, usd, 34, "subieron a", "bajaron a", que=" Son brutas: no descuentan lo que el Central debe.", largo=R.get("reservasMes"))
movimiento("riesgo", R["riesgo"], "El riesgo país", False, lambda v: f"{n(v)} puntos", 34, "subió a", "bajó a")
movimiento("ccl", R["dCcl"], "El dólar CCL", True, ars, 28, "subió a", "bajó a")
movimiento("blue", R["dBlue"], "El dólar blue", True, ars, 30, "subió a", "bajó a")
movimiento("oficial", R["dOficial"], "El dólar oficial", True, ars, 30, "subió a", "bajó a")
movimiento("tasaDep", R["tasaDep"], "La tasa de plazo fijo", False, pc, 26, "subió a", "bajó a", dec=1, dif_=lambda v: f"{n(v, 1)} puntos", que=" Es el promedio de los bancos, a 30 días y por año.")
movimiento("prestamos", R["prestamos"], "Los préstamos a personas y empresas", True, bill, 20, "llegaron a", "bajaron a", record=False)
movimiento("cHip", R["credHipotecarios"], "Los créditos hipotecarios", True, bill, 20, "llegaron a", "bajaron a", record=False)
movimiento("depositos", R["depositos"], "Los depósitos en los bancos", True, bill, 18, "llegaron a", "bajaron a", record=False)

# ---------- elección ----------
notas = [z for z in PREV["notas"] if z["fecha"] < HOY]; actual = next((z for z in PREV["notas"] if z["fecha"] == HOY), None)
contadas = {(z["id"], z["dato"]) for z in notas}; recientes = {z["id"] for z in notas if dias(HOY, z["fecha"]) <= 3}
for c in C:
    if c["id"] in recientes: c["puntos"] -= 40
posibles = sorted((c for c in C if (c["id"], c["dato"]) not in contadas), key=lambda c: -c["puntos"])

# ---------- titulares relacionados ----------
llano = lambda t: " " + re.sub(r"[^a-z0-9$ ]+", " ", "".join(z for z in unicodedata.normalize("NFD", t) if unicodedata.category(z) != "Mn").lower()) + " "
CLAVES = dict(compras=["reservas", "compra de dolares", "compro dolares", "compras del bcra"], reservas=["reservas"], riesgo=["riesgo pais", "bonos"], ccl=["ccl", "contado con liqui", "dolares financieros"], blue=["blue"], oficial=["dolar oficial", "dolar hoy"],
  tasaDep=["plazo fijo", "plazos fijos", "tasas"], prestamos=["creditos", "prestamos", "morosidad"], cHip=["hipotecario", "hipotecarios"], depositos=["depositos"], infM=["inflacion", "ipc"], pobreza=["pobreza"], desoc=["desempleo", "desocupacion"], emae=["actividad economica", "emae"],
  primario=["superavit", "deficit"], saldo=["balanza comercial", "exportaciones", "importaciones"], sueldo=["salarios", "sueldos"], canasta=["canasta basica", "canasta alimentaria", "canasta de crianza", "linea de pobreza"], pbi=["pbi"], deuda=["deuda"], recaud=["recaudacion"], ipi=["industria"], super=["supermercados", "consumo masivo", "mayoristas"], confia=["supermercados", "consumo masivo"], smvm=["salario minimo"], cc=["cuenta corriente"], camRes=["cambiario", "balance cambiario"])
OPERA = ["licitacion", "licito", "coloco", "coloca", "colocacion", "pago", "pagara", "emitio", "emision", "emite", "obligaciones negociables", "repo", "canje", "recompra", "compro", "adquirio", "desembolso", "prestamo", "vencimiento", "vencimientos"]
PLATA = ["fmi", "deuda", "bonos", "letras", "lecap", "tesoro", "dolares", "millones", "usd", "u s", "reservas", "tasa", "swap", "bopreal"]   # para no confundir una licitación de obra con una financiera
def medios(id):
    corte = (AHORA if HOY == AHORA.date().isoformat() else dt.datetime.fromisoformat(HOY + "T23:59:00+00:00")).isoformat()[:19]
    it = sorted((z for z in NOT if z.get("url", "").startswith("https://") and dias(HOY, z["fecha"]) <= 2), key=lambda z: z["fecha"], reverse=True)
    tiene = lambda z, l: any(f" {k} " in llano(z["titulo"]) for k in l); out, usados = [], set()
    for lista, tope, clase in ((OPERA, 2, "Operación"), (CLAVES.get(id, []), 3, "Sobre este dato")):
        for z in it:
            if len(out) >= tope or len([o for o in out if o["m"] == z["medio"]]) >= 2: continue
            if z["url"] not in usados and tiene(z, lista) and (clase != "Operación" or tiene(z, PLATA)) and not re.search(r"en vivo|hoy:|minuto a minuto", llano(z["titulo"]).replace(" hoy ", " hoy: ") if "dolar" in llano(z["titulo"]) else ""): usados.add(z["url"]); out.append(dict(t=z["titulo"], m=z["medio"], u=z["url"], f=z["fecha"], c=clase))
    return out

def armar(c):
    x = X[c["id"]]
    return dict(fecha=HOY, id=c["id"], dato=c["dato"], tipo=c["tipo"], tit=c["tit"], txt=c["txt"], lee=x["lect"], puntos=c["puntos"], nom=x["nom"], val=x["val"], per=x["datoDe"] if not c["comps"] else f"{int(c['dato'][8:10])} {MESL[int(c['dato'][5:7]) - 1][:3]} {c['dato'][:4]}", uni=x["uni"], fuente=x["fuente"],
                comps=c["comps"] or [{k: z[k] for k in ("etq", "val", "txt", "tono", "pal")} for z in x["comps"]], medios=medios(c["id"]))

elegida = actual
if not posibles and not actual: print("Sin novedades: queda la última noticia")
elif not actual: elegida = armar(posibles[0])
elif posibles and actual["tipo"] == RELLENO and (actual["id"] == EN_GRANDE or (posibles[0]["tipo"] != RELLENO and posibles[0]["id"] not in recientes)): elegida = armar(posibles[0])
elif (mismo := next((c for c in posibles if c["id"] == actual["id"] and c["dato"] > actual["dato"]), None)): elegida = armar(mismo)
elif posibles and posibles[0]["tipo"] == "Dato nuevo" and estreno(posibles[0]["id"]) == HOY and posibles[0]["id"] != actual["id"] and posibles[0]["puntos"] > actual["puntos"] + 10: elegida = armar(posibles[0])
else: elegida = dict(actual, medios=medios(actual["id"]) or actual["medios"])   # misma noticia, titulares al día
salida = dict(generado=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), notas=(([elegida] if elegida else []) + sorted(notas, key=lambda z: z["fecha"], reverse=True))[:GUARDA], vistos=vistos)
txt = json.dumps(salida, ensure_ascii=False, separators=(",", ":"))
if "NaN" in txt or "Infinity" in txt: sys.exit("Hay valores inválidos, no se guarda")
with open(SALIDA, "w", encoding="utf-8") as fh: fh.write(txt)
if elegida: print(f"{HOY} · {elegida['tipo']} · {elegida['tit']} ({elegida['puntos']})")
if os.environ.get("ECONO_DETALLE"):
    for c in posibles: print("   ", c["puntos"], c["id"], c["dato"], "|", c["tit"], "|", c["txt"], "|", c["ref"])
