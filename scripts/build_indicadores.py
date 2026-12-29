"""Arma data/indicadores.json: los indicadores, textos, comparaciones y series que muestra la web.

Lee lo que ya dejaron los otros scripts (data/resumen.json, indec.json, indec_extra.json, consumo.json, deuda.json y manual.json) y
suma tres consultas públicas sin clave: DolarAPI, data912 y el balance cambiario del BCRA (que guarda en
data/cambios.json). Si una de esas tres falla, sigue con lo último que se había guardado, con su fecha.

Todo texto que nombra un mes, una cifra o una dirección ("subió", "menos que") sale de los datos: nada queda fijo.
Lo corre la Action resumen.yml después de build_resumen.py. En local: python scripts/build_indicadores.py
"""
import datetime as dt, json, os, statistics as st, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data")
OUT = os.path.join(DIR, "indicadores.json")
def J(f, si_no=None):
    try:
        with open(os.path.join(DIR, f), encoding="utf-8") as fh: return json.load(fh)
    except (OSError, ValueError):
        if si_no is None: raise
        return si_no
def get(url, seg=40):
    r = subprocess.run(["curl", "-sL", "--fail", "-m", str(seg), "-A", "econochanta", url], capture_output=True, check=True)
    return json.loads(r.stdout)
AVISOS = []
def intenta(nombre, fn, si_no):
    try: return fn()
    except Exception as e:
        AVISOS.append(f"{nombre}: {str(e)[:120]}"); return si_no
AHORA = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=3)   # hora de Buenos Aires
HOY = AHORA.date().isoformat()
PREVIO = J("indicadores.json", {})
R = {k: (v if isinstance(v, list) else v["points"]) for k, v in J("resumen.json")["series"].items()}
I = J("indec.json")["series"]; I = {k: (v if isinstance(v, list) else v["points"]) for k, v in I.items()}
E = J("indec_extra.json")["datos"]; DEU = J("deuda.json"); MANU = J("manual.json"); CO = J("consumo.json")["series"]
_dol = intenta("DolarAPI", lambda: get("https://dolarapi.com/v1/dolares"), PREVIO.get("dolares") or [])
# una punta de compra y una de venta muy separadas no son un precio: pasa en feriados, cuando queda una orden suelta
def creible(x): return bool(x.get("venta")) and not (x["casa"] in ("bolsa", "contadoconliqui", "cripto") and x.get("compra") and x["venta"] / x["compra"] > 1.06)
for x in _dol:
    if x.get("venta") and not creible(x): AVISOS.append(f"DolarAPI: {x['casa']} descartado, compra {x['compra']} y venta {x['venta']}")
DOL = {x["casa"]: x for x in _dol if creible(x)}
def limpia(s, ref):  # saca los saltos de más de 10% que el otro dólar financiero no acompaña
    rf = {a[:10]: v for a, v in ref}; o = []
    for a, v in s:
        if o and abs(v / o[-1][1] - 1) > .10 and rf.get(a[:10]) and rf.get(o[-1][0][:10]) and abs(rf[a[:10]] / rf[o[-1][0][:10]] - 1) < .04: continue
        o.append([a, v])
    return o
_mep, _ccl = R["dMep"], R["dCcl"]; R["dMep"], R["dCcl"] = limpia(_mep, _ccl), limpia(_ccl, _mep)
for k_, a_, b_ in (("MEP", _mep, R["dMep"]), ("CCL", _ccl, R["dCcl"])):
    if len(a_) != len(b_): AVISOS.append(f"{k_}: {len(a_) - len(b_)} días descartados, el último {[p for p in a_ if p not in b_][-1]}")
def d912(tipo, tope):
    l = [x for x in get("https://data912.com/live/" + tipo) if x.get("c") and x.get("v") and x.get("pct_change") is not None]
    l.sort(key=lambda x: -x["v"] * x["c"]); return l if tope is None else l[:tope]
ACC = intenta("data912 acciones", lambda: d912("arg_stocks", None), None)
MES = "ene feb mar abr may jun jul ago sep oct nov dic".split()
MESL = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
CONS = f"{AHORA.day} {MES[AHORA.month-1]} {AHORA.year}, {AHORA:%H:%M}"
D = lambda s: dt.date.fromisoformat(s[:10])
U = lambda s: s[-1][1]
U0 = lambda s: s[-1][0]
mesde = lambda s, i=-1: MESL[int(s[i][0][5:7]) - 1]                       # "noviembre"
mesan = lambda s, i=-1: f"{mesde(s, i)} de {s[i][0][:4]}"                # "noviembre de 2026"
def trim(s, i=-1): q = (int(s[i][0][5:7]) - 1) // 3 + 1; return {1: "1.er", 3: "3.er"}.get(q, f"{q}.º") + " trimestre"
def masmenos(v): return "más" if v > 0 else "menos"

from decimal import Decimal, ROUND_HALF_UP
def n(v, d=0): return f"{Decimal(repr(abs(float(v)))).quantize(Decimal(1).scaleb(-d), ROUND_HALF_UP):,}".replace(",", "X").replace(".", ",").replace("X", ".")
def neg(v, d): return "−" if v < 0 and round(abs(v), d) > 0 else ""
F = {  # prefijo, sufijo, decimales, divisor
 "ars": ("$ ", "", 0, 1), "ars2": ("$ ", "", 2, 1), "pct": ("", "%", 1, 1), "pb": ("", " pb", 0, 1), "idx": ("", "", 1, 1),
 "usd": ("US$ ", " M", 0, 1), "bill": ("$ ", " bill.", 1, 1e6), "bill2": ("$ ", " bill.", 2, 1e6)}
def f(v, k):
    p, s, d, q = F[k]; v = v / q; return neg(v, d) + p + n(v, d) + s
def dia(x): return f"{int(x[8:10])} {MES[int(x[5:7])-1]}"
def per(x, u):
    y = x[:4]; m = int(x[5:7])
    if u == "d": return f"{dia(x)} {y}"
    if u == "m": return f"{MESL[m-1]} {y}"
    if u == "q": return f"{(m-1)//3+1}.º trimestre {y}".replace("1.º", "1.er").replace("3.º", "3.er")
    if u == "s": return f"{'1.er' if m == 1 else '2.º'} semestre {y}"
def percorto(x, u):
    y = x[2:4]; m = int(x[5:7])
    return {"d": f"{dia(x)}", "m": f"{MES[m-1]} {y}", "q": f"{(m-1)//3+1}.º trim {y}", "s": f"{'1' if m == 1 else '2'}.º sem {y}"}[u]
def en(s, fecha):
    r = None
    for a, v in s:
        if a[:10] <= fecha: r = (a, v)
        else: break
    return r
def menos(x, dias): return (D(x) - dt.timedelta(days=dias)).isoformat()
def anio_antes(x): return f"{int(x[:4])-1}{x[4:10]}"
def cambio(a, b, tipo):  # de b a a
    return (a / b - 1) * 100 if tipo == "pct" else a - b
def txtc(c, tipo, k):
    if tipo == "pct": s, d = "%", 1
    elif tipo == "pp": s, d = " pp", 1
    elif tipo == "pb": s, d = " pb", 0
    else:
        z = f(abs(c), k); return ("=", "sin cambios") if round(abs(c)/F[k][3], F[k][2]) == 0 else ("▲" if c > 0 else "▼", z)
    if round(abs(c), d) == 0: return "=", "sin cambios"
    return ("▲" if c > 0 else "▼"), n(c, d) + s
def tono(c, dirr, ar):
    if ar == "=" or dirr == 0: return "neutro"
    return "bien" if (c > 0) == (dirr > 0) else "mal"
PAL = {"bien": "mejor", "mal": "peor", "neutro": "neutral"}
def chip(a, b, tipo, k, dirr):
    c = cambio(a, b, tipo); ar, t = txtc(c, tipo, k); tn = tono(c, dirr, ar)
    return dict(c=c, tono=tn, txt=("= " if ar == "=" else ar + " ") + t, pal="" if ar == "=" else PAL[tn])

INDS = []
def ind(id, tema, nom, corto, s, k, u, tipo, dirr, fuente, que, resp, lect, barras=False, per_=None, uni="", val=None, aprox="", g="Principales", pri=1, vivo=None, resp_t=""):
    refs, sds = {}, {}
    s = [(a[:10], v) for a, v in s if v is not None]
    ult, prev = s[-1], s[-2]
    x = dict(id=id, tema=tema, nom=nom, corto=corto, k=k, u=u, barras=barras, tipo=tipo, que=que, resp=resp, lect=lect, fuente=fuente, dirr=dirr, g=g, pri=pri,
             val=val or f(ult[1], k), uni=uni, per=per_ or ("hoy" if u == "d" and ult[0] == HOY else per(ult[0], u)), pc=("hoy" if ult[0] == HOY else percorto(ult[0], u)), datoDe=per(ult[0], u))
    cs, mv = [], {}
    def add(nombre, ref, clave, h):
        if not ref or ref[0] == ult[0]: return
        c = chip(ult[1], ref[1], tipo, k, dirr)
        cs.append(dict(etq=nombre, val=f(ref[1], k), **{q: c[q] for q in ("txt", "tono", "pal")}))
        if clave:
            hist = []
            for a, v in s[-560 if u == "d" else -40:]:
                b = en(s, h(a))
                if b and b[0] != a and (tipo != "pct" or b[1] > 0): hist.append(abs(cambio(v, b[1], tipo)))
            sd = st.median(hist) if hist else 1; refs[clave] = [ref[0], ref[1]]; sds[clave] = round(sd, 4)
            mv[clave] = dict(txt=c["txt"], tono=c["tono"], pal=c["pal"], n=1 if abs(c["c"]) < sd * .75 or c["txt"].startswith("=") else 2 if abs(c["c"]) < sd * 1.75 else 3, c=round(c["c"], 3))
    if u == "d":
        add(f"Dato anterior ({dia(prev[0])})", prev, "hoy", lambda a: menos(a, 1))
        add(f"Hace 30 días ({dia(menos(ult[0], 30))})", en(s, menos(ult[0], 30)), "mes", lambda a: menos(a, 30))
        r = en(s, menos(ult[0], 7)); cc = cs[:]; add("", r, "sem", lambda a: menos(a, 7)); cs[:] = cc
        add(f"Hace un año ({dia(anio_antes(ult[0]))} {ult[0][2:4] and int(ult[0][:4])-1})", en(s, anio_antes(ult[0])), "anio", anio_antes)
    else:
        nm = {"m": "Mes anterior", "q": "Trimestre anterior", "s": "Semestre anterior"}[u]
        paso = {"m": 25, "q": 80, "s": 170}[u]
        add(f"{nm} ({percorto(prev[0], u)})", prev, "mes" if u == "m" else None, lambda a: menos(a, 25))
        add(f"Un año antes ({percorto(en(s, anio_antes(ult[0]))[0], u)})", en(s, anio_antes(ult[0])), "anio", anio_antes)
    x["comps"], x["mov"] = cs, mv
    if vivo: x["vivo"] = dict(casa=vivo, f=ult[0], v=ult[1], refs=refs, sd=sds, t=resp_t)
    x["ant"] = f(prev[1], k)
    # series para el gráfico (meses/trimestres/semestres tienen que ser consecutivos)
    if u != "d":
        paso_ = {"m": 1, "q": 3, "s": 6}[u]; mm_ = [int(a[:4]) * 12 + int(a[5:7]) for a, _ in s[-61:]]
        assert all(b - a == paso_ for a, b in zip(mm_, mm_[1:])), (id, "serie con huecos")
    dec = max(F[k][2] + 1, 2) if k in ("pct", "idx", "ars2") else 0
    rd = lambda v: round(v, dec) if dec else round(v)
    if u == "d":
        x["ser"] = {"d": dict(u="d", fin=ult[0], v=[rd(en(s, menos(ult[0], i))[1]) for i in range(90, -1, -1)]),
                    "w": dict(u="w", fin=ult[0], v=[rd(en(s, menos(ult[0], 7 * i))[1]) for i in range(104, -1, -1) if en(s, menos(ult[0], 7 * i))])}
        x["rangos"] = [["3 meses", "d", 91], ["1 año", "w", 53], ["2 años", "w", 105]]; x["rIni"] = 1
        v12 = [v for a, v in s if a >= anio_antes(ult[0])]
    else:
        mx = {"m": 61, "q": 21, "s": 20}[u]
        x["ser"] = {"b": dict(u=u, fin=ult[0], v=[rd(v) for _, v in s[-mx:]])}
        m = len(s[-mx:])
        x["rangos"] = {"m": [["1 año", "b", 13], ["2 años", "b", 25]] + ([["5 años", "b", 61]] if m >= 61 else []), "q": [["2 años", "b", 9]] + ([["5 años", "b", 21]] if m >= 21 else ([["Todo", "b", m]] if m > 9 else [])), "s": [["Desde 2016", "b", 20]] if m >= 20 else [["Todo", "b", m]]}[u]; x["rIni"] = 0
        v12 = [v for a, v in s if a >= anio_antes(ult[0])]
    lo, hi = min(v12), max(v12); x["mn"], x["mx"] = f(lo, k), f(hi, k); x["pos"] = round((ult[1] - lo) / ((hi - lo) or 1) * 100)
    if vivo: x["vivo"]["mm"] = [round(lo, 4), round(hi, 4)]
    INDS.append(x); return x


# ---------- series armadas ----------
def fdol(casa): return (dt.datetime.fromisoformat(DOL[casa]["fechaActualizacion"].replace("Z", "+00:00")).astimezone(dt.timezone.utc) - dt.timedelta(hours=3))
def dol(casa, key):
    if casa not in DOL: return R[key]
    f_ = max(fdol(casa).date().isoformat(), U0(R[key])); s = [p for p in R[key] if p[0] < f_]
    return s + [[f_, DOL[casa]["venta"]]]
of, bl, mep, ccl, tar = (dol(a, b) for a, b in (("oficial", "dOficial"), ("blue", "dBlue"), ("bolsa", "dMep"), ("contadoconliqui", "dCcl"), ("tarjeta", "dTarjeta")))
dof = dict(map(tuple, of)); bre = [[a, (v / dof[a] - 1) * 100] for a, v in ccl if a in dof]
def hora(c):
    if c not in DOL: return None
    t = fdol(c); return f"hoy, {t:%H:%M}" if t.date().isoformat() == HOY else f"{t.day} {MES[t.month-1]}, {t:%H:%M}"
def vm(s): return [[s[i][0], (s[i][1] / s[i-1][1] - 1) * 100] for i in range(1, len(s))]
def real12(sal):
    ipc = {a[:7]: v for a, v in I["ipcGeneral"]}; sd = {a[:7]: v for a, v in sal}; o = []
    for a, v in sal:
        b = f"{int(a[:4])-1}{a[4:7]}"
        if b in ipc and b in sd and a[:7] in ipc: o.append([a, ((v / sd[b]) / (ipc[a[:7]] / ipc[b]) - 1) * 100])
    return o
yy = lambda s: (U(s) / en(s, anio_antes(s[-1][0]))[1] - 1) * 100
dy = lambda s: U(s) - en(s, anio_antes(s[-1][0]))[1]
infIA = U(I["infIA"])
subio = lambda v, d=1: "casi no cambió" if round(abs(v), d) == 0 else ("subió " if v > 0 else "bajó ") + n(v, d) + "%"
def contra(v, d=1, u="%"):  # "2,5% más" / "2,5% menos" / "lo mismo"
    return "lo mismo" if round(abs(v), d) == 0 else f"{n(v, d)}{u} {masmenos(v)}"
MIPC = mesde(I["infM"])

# ---------- 1. Dólar ----------
DA, CB_ = "DolarAPI (hoy) y ArgentinaDatos (historia)", "Cálculo de Econochanta con DolarAPI y ArgentinaDatos"
def rt(t, s): return t.replace("{v}", f"$ {n(U(s))}").replace("{an}", subio(yy(s))).replace("{dif}", contra((U(s) / U(of) - 1) * 100))
t_ = "El dólar oficial está a {v} para la venta. En un año {an}; los precios, " + n(infIA, 1) + "%."
gana = yy(of) < infIA
ind("oficial", "dolar", "Dólar oficial", "Oficial", of, "ars", "d", "pct", 0, DA, "Lo que cuesta un dólar por la vía formal, en bancos.", rt(t_, of),
    "Subió menos que los precios: medido contra el resto de las cosas, el dólar se abarató en el año. Eso ayuda a frenar la inflación y abarata viajar o importar, pero le complica vender a quien exporta." if gana else
    "Subió más que los precios: medido contra el resto de las cosas, el dólar se encareció en el año. Eso ayuda a quien exporta, pero encarece lo importado y puede empujar los precios.", per_=hora("oficial"), uni="para la venta", vivo="oficial", resp_t=t_)
for id_, nm, co, s, c, q, le in (
  ("blue", "Dólar blue", "Blue", bl, "blue", "El dólar del mercado informal. No es una cotización oficial.", "Cuando el blue se despega mucho del oficial suele haber restricciones o desconfianza. Cuanto más chica la distancia, menos tensión."),
  ("mep", "Dólar MEP", "MEP", mep, "bolsa", "Un dólar legal: se compra un bono en pesos y se vende en dólares, acá.", "Es el que usa quien ahorra en dólares por la bolsa. Si cuesta casi lo mismo que el oficial, hay poca tensión."),
  ("ccl", "Dólar CCL", "CCL", ccl, "contadoconliqui", "Como el MEP, pero los dólares quedan en una cuenta en el exterior.", "Lo miran sobre todo empresas e inversores. Comparado con el oficial, da la brecha."),
  ("tarjeta", "Dólar tarjeta", "Tarjeta", tar, "tarjeta", "El oficial más los impuestos que se cobran al pagar en dólares con tarjeta.", "Se mueve con el oficial. Si cambia la distancia entre los dos, cambió un impuesto, no el mercado.")):
    t_ = f"El {nm[0].lower() + nm[1:]} está a {{v}}: {{dif}} que el oficial. En un año {{an}}."
    ind(id_, "dolar", nm, co, s, "ars", "d", "pct", 0, DA, q, rt(t_, s), le, per_=hora(c), uni="para la venta", vivo=c, resp_t=t_)
ind("brecha", "dolar", "Brecha cambiaria", "Brecha", bre, "pct", "d", "pp", -1, CB_, "Cuánto más caro es el CCL que el oficial.",
    f"El CCL cuesta {contra(U(bre))} que el oficial. Hace un año la diferencia era de {n(en(bre, anio_antes(U0(bre)))[1],1)}%.", "Cerca de cero hay casi un solo precio. Cuando crece, mucha gente quiere dólares y no los consigue al precio oficial, o desconfía del peso.", vivo="ccl",
    resp_t=f"El CCL cuesta {{b}} que el oficial. Hace un año la diferencia era de {n(en(bre, anio_antes(U0(bre)))[1],1)}%.")

# ---------- 2. Precios ----------
IPC = "INDEC, Índice de precios al consumidor"
infm = I["infM"]; ia = I["infIA"]; im1, im0 = round(U(infm), 1), round(infm[-2][1], 1)
cmpm = "igual que" if im1 == im0 else "menos que" if im1 < im0 else "más que"
ind("infM", "precios", "Inflación del mes", "Del mes", infm, "pct", "m", "pp", -1, IPC, "Cuánto subieron los precios de un mes al otro.",
    f"En {MIPC} los precios {'subieron' if im1 >= 0 else 'bajaron'} {n(im1,1)}%: {cmpm} en {mesde(infm,-2)} ({neg(im0,1)}{n(im0,1)}%)." if im1 >= 0 else f"En {MIPC} los precios bajaron {n(im1,1)}%. En {mesde(infm,-2)} el cambio había sido de {neg(im0,1)}{n(im0,1)}%.", "Que la inflación baje no quiere decir que los precios bajen: suben más despacio. Y un mes solo no marca una tendencia: conviene mirar varios.", barras=True)
INDS[-1]["titIni"] = f"Los precios {'subieron' if im1 >= 0 else 'bajaron'} {n(im1,1)}% en {MIPC}"
INDS[-1]["subIni"] = f"En {mesde(infm,-2)} habían {'subido' if im0 >= 0 else 'bajado'} {n(im0,1)}%. " + ("Subieron más despacio, pero siguieron subiendo" if 0 < im1 < im0 else "Subieron más rápido" if im1 > im0 else "Subieron al mismo ritmo" if im1 == im0 else "Es una baja poco común") + f": en 12 meses, {n(infIA,1)}%."
dia_ = dy(ia); ref_ = en(ia, anio_antes(U0(ia)))[1]
ind("infIA", "precios", "Inflación en 12 meses", "En 12 meses", ia, "pct", "m", "pp", -1, IPC, "Cuánto subieron los precios contra el mismo mes del año anterior.",
    f"En los 12 meses a {MIPC} los precios subieron {n(infIA,1)}%. Un año antes, la misma cuenta daba {n(ref_,1)}%.",
    ("Casi no se movió en un año: los meses que entran a la cuenta se parecen a los que salen." if abs(dia_) < 1.5 else f"Está {n(dia_,1)} puntos por {'debajo' if dia_ < 0 else 'encima'} de hace un año.") + " Para que baje, los próximos meses tienen que ser menores que los de hace un año.")
for id_, nm, co, key, q, le in (
  ("nucleo", "Inflación núcleo", "Núcleo", "ipcNucleo", "Los precios sin tarifas ni productos de temporada: la tendencia de fondo.", "Si el núcleo baja varios meses seguidos, la inflación cede de verdad. Si solo baja el promedio, puede ser pasajero."),
  ("regulados", "Precios regulados", "Regulados", "ipcRegulados", "Los que fija o autoriza el Estado: luz, gas, agua, transporte, prepagas.", "Dependen de decisiones de gobierno y suelen ajustarse a los saltos."),
  ("estacionales", "Precios estacionales", "Estacionales", "ipcEstacionales", "Los que cambian con la época: frutas, verduras, ropa, turismo.", "Explican un mes puntual, no la tendencia.")):
    v = vm(I[key]); a = round(U(v), 1); g_ = en(infm, U0(v)[:8] + "31"); g_ = round(g_[1], 1)
    cmp_ = "igual que el promedio" if a == g_ else masmenos(a - g_) + f" que el promedio ({neg(g_,1)}{n(g_,1)}%)"
    ind(id_, "precios", nm, co, v, "pct", "m", "pp", -1, IPC, q, f"En {mesde(v)} {'subieron' if a >= 0 else 'bajaron'} {n(a,1)}%, {cmp_}." if id_ != "nucleo" else f"En {mesde(v)} la inflación núcleo fue de {neg(a,1)}{n(a,1)}%, {cmp_}.", le, barras=True, uni="en el mes")
cb = E["canastas"]["CBT H2|Hogar 2"]["puntos"]; ca = E["canastas"]["CBA H2|Hogar 2"]["puntos"]
ind("canasta", "precios", "Canasta de un hogar de 4", "Canasta, hogar de 4", cb, "ars", "m", "pct", -1, "INDEC, canasta básica total (Gran Buenos Aires)", "Lo que necesita por mes una familia de cuatro para no ser pobre.",
    f"En {mesde(cb)} una familia de cuatro necesitó $ {n(U(cb))} para no ser pobre y $ {n(U(ca))} solo para comer.", "Es la línea que usa el INDEC para medir la pobreza. Vale para el Gran Buenos Aires y para un hogar tipo: cada familia tiene su propia cuenta.")

# ---------- 3. Actividad ----------
em = I["emae"]; ev = U(vm(em)); ey = yy(em)
def mesymes(v, m): return f"casi igual que en {m} ({neg(v,1)}{n(v,1)}%)" if abs(v) < .15 else f"{n(v,1)}% por {'encima' if v > 0 else 'debajo'} de {m}"
ind("emae", "actividad", "Actividad económica (EMAE)", "Actividad total", em, "idx", "m", "pct", 1, "INDEC, Estimador mensual de actividad económica", "Cuánto produce el país, mes a mes, sin el efecto de la época del año.",
    f"En {mesde(em)} la actividad quedó {mesymes(ev, mesde(em,-2))} y {n(ey,1)}% por {'encima' if ey > 0 else 'debajo'} de {mesde(em)} de {int(U0(em)[:4])-1}.",
    f"La economía produce {'más' if ey > 0 else 'menos'} que un año atrás. Contra el mes anterior dice hacia dónde va; contra el año anterior, si estamos mejor que entonces. Las dos salen de la serie sin estacionalidad, y el INDEC suele corregirlas.", uni="índice, 2004 = 100")
INDS[-1]["valIni"] = ("+" if round(ev, 1) > 0 else neg(ev, 1)) + n(ev, 1) + "%"; INDS[-1]["perIni"] = f"{percorto(U0(em), 'm')} contra {mesde(em,-2)}"
ip = I["ipi"]; ce = R["cemento"]; pb = R["pbi"]
ind("ipi", "actividad", "Industria (IPI)", "Industria", ip, "idx", "m", "pct", 1, "INDEC, índice de producción industrial", "Cuánto producen las fábricas, sin el efecto de la época del año.",
    f"En {mesde(ip)} la industria produjo {contra(U(vm(ip)))} que en {mesde(ip,-2)} y {contra(yy(ip))} que un año antes.", "Es solo una parte de la economía: no incluye comercio ni servicios. Como salta de un mes a otro, conviene mirar varios juntos.", uni="índice, 2004 = 100")
ind("cemento", "actividad", "Construcción (cemento)", "Construcción", ce, "idx", "m", "pct", 1, "INDEC, indicador de la construcción (ISAC), vía datos.gob.ar", "Cuánto cemento se usa: una pista de cuánto se construye.",
    f"En {mesde(ce)} el uso de cemento {subio(U(vm(ce)))} contra {mesde(ce,-2)} y {subio(yy(ce))} contra un año antes.", "Mide un solo insumo, no toda la obra, y salta mucho de un mes a otro: conviene mirar varios meses.", uni="índice, 2004 = 100")

# ---------- 4. Trabajo y sueldos ----------
de = I["desocupacion"]; sr = real12(I["salarios"]); po = I["pobreza"]; sm = R["smvm"]; hb = R["haberMin"]
T_ = E["trabajo"]; pt = lambda o: o["puntos"] if isinstance(o, dict) else o
em_ = dict(map(tuple, pt(T_["tasa_de_empleo"]))); neg_ = [[a, v / em_[a] * 100] for a, v in pt(T_["tasa_de_empleo_informal"]) if a in em_]
ind("desoc", "trabajo", "Desocupación", "Desocupación", de, "pct", "q", "pp", -1, "INDEC, Encuesta permanente de hogares", "De cada 100 personas que trabajan o buscan trabajo, cuántas no lo consiguen.",
    f"En el {trim(de)} la desocupación fue de {n(U(de),1)}%: {'igual que' if round(abs(dy(de)),1) == 0 else n(dy(de),1) + ' puntos ' + masmenos(dy(de)) + ' que'} un año antes.", "No mide la informalidad: quien hace changas cuenta como ocupado. Por eso conviene mirarla junto con el trabajo informal y los sueldos.", barras=True)
sf_ = U0(sr); ipf = [p for p in I["ipcGeneral"] if p[0] <= sf_]; saf = [p for p in I["salarios"] if p[0] <= sf_]
ind("sueldo", "trabajo", "Poder de compra del sueldo", "Sueldo contra precios", sr, "pct", "m", "pp", 1, "Cálculo de Econochanta con el Índice de salarios y el IPC del INDEC", "Cuánto cambió en un año lo que se puede comprar con un sueldo en blanco.",
    f"En {mesde(sr)} los sueldos en blanco compraban {contra(U(sr))} que un año antes: subieron {n(yy(saf),1)}% y los precios {n(yy(ipf),1)}%.", "Por debajo de cero, el sueldo pierde contra los precios. Es un promedio: hay gremios que ganaron y otros que perdieron.", barras=True, uni="en 12 meses")
ind("informal", "trabajo", "Trabajo informal", "Trabajo informal", neg_, "pct", "q", "pp", -1, "Cálculo de Econochanta con la EPH del INDEC", "De cada 100 personas que trabajan, cuántas lo hacen de manera informal.",
    f"En el {trim(neg_)}, {n(U(neg_),0)} de cada 100 personas ocupadas tenían un trabajo informal.", "Sin aportes ni cobertura, un trabajo informal protege menos. El INDEC publica esta serie desde fines de 2023: no hay con qué compararla más atrás.", barras=True, uni="de los ocupados")
ind("pobreza", "trabajo", "Pobreza", "Pobreza", po, "pct", "s", "pp", -1, "INDEC, Encuesta permanente de hogares (31 ciudades)", "Personas en hogares que no llegan a cubrir la canasta básica.",
    f"En el {per(U0(po),'s').rsplit(' ',1)[0]} de {U0(po)[:4]}, {n(U(po),1)}% de las personas eran pobres. Un semestre antes era {n(po[-2][1],1)}% y un año antes, {n(en(po, anio_antes(U0(po)))[1],1)}%.", "Mide solo ingresos, no vivienda ni salud. Se publica dos veces por año, así que siempre llega con demora.", barras=True, uni="de las personas")
ind("smvm", "trabajo", "Salario mínimo", "Salario mínimo", sm, "ars", "m", "pct", 0, "Consejo del Salario, vía datos.gob.ar", "El piso legal para una jornada completa en blanco.",
    f"El salario mínimo de {mesde(sm)} es de $ {n(U(sm))}. En un año {subio(yy(sm))}; los precios, {n(infIA,1)}% a {MIPC}.", ("Subió menos que los precios en el año, así que perdió poder de compra." if yy(sm) < infIA else "Subió más que los precios en el año, así que ganó poder de compra.") + " Pocos cobran justo el mínimo, pero es la referencia de varios planes.")
ind("haber", "trabajo", "Jubilación mínima", "Jubilación mínima", hb, "ars", "m", "pct", 0, "ANSES, vía datos.gob.ar", "Lo mínimo que cobra por mes una persona jubilada, sin bonos.",
    f"En {mesde(hb)} la jubilación mínima fue de $ {n(U(hb))}, sin contar bonos. En un año {subio(yy(hb))}.", "Se actualiza todos los meses con la inflación de dos meses antes, por eso le sigue el paso a los precios con demora.")

# ---------- 5. Tasas ----------
BC = "BCRA, Estadísticas monetarias"
ba, ta, td, tp = R["badlar"], R["tamar"], R["tasaDep"], R["tasaPers"]; tm_ = round(U(td) / 12, 1)
ind("tasaDep", "tasas", "Plazo fijo a 30 días", "Plazo fijo", td, "pct", "d", "pp", 0, BC, "Lo que pagan en promedio los bancos por un plazo fijo común.",
    f"Un plazo fijo a 30 días paga en promedio {n(U(td),1)}% anual: cerca de {n(tm_,1)}% por mes.", f"Ese {n(tm_,1)}% mensual {'le gana al' if tm_ > im1 else 'empata con el' if tm_ == im1 else 'pierde contra el'} {n(im1,1)}% de inflación de {MIPC}, el último dato que hay. La inflación del mes en curso se conoce después.", uni="anual (TNA)")
ind("badlar", "tasas", "Tasa BADLAR", "BADLAR", ba, "pct", "d", "pp", 0, BC, "Lo que pagan los bancos privados por plazos fijos de más de un millón de pesos.",
    f"La BADLAR está en {n(U(ba),1)}% anual, {n(dy(ba),1)} puntos {masmenos(dy(ba))} que hace un año.", "Es la referencia de muchos créditos y bonos: si sube, se encarece todo lo que se ajusta con ella.", uni="anual (TNA)")
ind("tamar", "tasas", "Tasa TAMAR", "TAMAR", ta, "pct", "d", "pp", 0, BC, "Como la BADLAR, para depósitos de más de mil millones de pesos.",
    f"La TAMAR está en {n(U(ta),1)}% anual.", "Muestra qué consiguen las empresas y los inversores grandes. No es la tasa a la que ahorra una persona común.", uni="anual (TNA)")
ind("tasaPers", "tasas", "Préstamos personales", "Préstamo personal", tp, "pct", "d", "pp", 0, BC, "Lo que cobran los bancos por prestarle a una persona.",
    f"Un préstamo personal cuesta en promedio {n(U(tp),1)}% anual: {n(U(tp)/U(td),1)} veces lo que paga un plazo fijo.", "Al costo final hay que sumarle seguros, gastos e impuestos: para comparar préstamos se mira el CFT, no esta tasa.", uni="anual (TNA)")

# ---------- 6. Banco Central ----------
re_ = R["reservas"]; bm, dp, pr = R["baseMon"], R["depositos"], R["prestamos"]
ind("reservas", "bcra", "Reservas del Banco Central", "Reservas", re_, "usd", "d", "pct", 1, BC, "Dólares, oro y otros activos que tiene el Central, sin restar lo que debe.",
    f"El {int(U0(re_)[8:10])} de {mesde(re_)} las reservas brutas sumaban US$ {n(U(re_))} millones: {contra(yy(re_))} que un año antes.", "Que suban suele ser buena noticia, pero son brutas: incluyen dólares que el Central no puede usar libremente, como el swap con China. Econochanta todavía no publica reservas netas.", uni="brutas")
ind("base", "bcra", "Base monetaria", "Pesos emitidos", bm, "bill", "d", "pct", 0, BC, "Los billetes en la calle más lo que los bancos tienen en el Central.",
    f"Hay $ {n(U(bm)/1e6,1)} billones de base monetaria: {contra(yy(bm))} que un año antes.", f"En el año creció {'menos' if yy(bm)<infIA else 'más'} que los precios ({n(infIA,1)}%). Que haya más pesos no es malo en sí: importa si crecen más rápido que lo que la gente quiere tener.")
ind("depositos", "bcra", "Depósitos en los bancos", "Depósitos", dp, "bill", "d", "pct", 0, BC, "La plata que personas y empresas tienen en los bancos.",
    f"Los depósitos suman $ {n(U(dp)/1e6,1)} billones: {contra(yy(dp))} que un año antes, sin descontar la inflación.", f"Contra una inflación de {n(infIA,1)}%, crecieron {'más' if yy(dp)>infIA else 'menos'} que los precios.")
ind("prestamos", "bcra", "Préstamos a personas y empresas", "Préstamos", pr, "bill", "d", "pct", 0, BC, "Todo lo que los bancos le prestaron al sector privado.",
    f"Los préstamos suman $ {n(U(pr)/1e6,1)} billones: {contra(yy(pr))} que un año antes, sin descontar la inflación.", f"Contra una inflación de {n(infIA,1)}%, el crédito creció {'más' if yy(pr)>infIA else 'menos'} que los precios. Un salto muy rápido también puede esconder más gente que no puede pagar.")

# ---------- 7. Estado ----------
HA = "Secretaría de Hacienda (IMIG), vía datos.gob.ar"
rp, it, rc = R["resPrimario"], R["fIntereses"], R["recaudacionIA"]; itd = dict(map(tuple, it))
fin_ = [[a, v - itd[a]] for a, v in rp if a in itd]
ind("primario", "estado", "Resultado primario", "Antes de intereses", rp, "bill2", "m", "abs", 0, HA, "Lo que el Estado nacional cobra menos lo que gasta, sin contar intereses de la deuda.",
    f"En {mesde(rp)} al Estado nacional le {'sobraron' if U(rp) >= 0 else 'faltaron'} $ {n(U(rp)/1e6,2)} billones antes de pagar intereses.", "Superávit quiere decir que gastó menos de lo que cobró; déficit, que gastó más. No dice de dónde sale: puede ser por más ingresos, por menos gasto o por pagos que se patean para adelante.", barras=True)
ind("financiero", "estado", "Resultado financiero", "Después de intereses", fin_, "bill2", "m", "abs", 0, "Cálculo de Econochanta con datos de la Secretaría de Hacienda", "El resultado primario menos los intereses de la deuda.",
    f"Después de pagar $ {n(itd[U0(fin_)]/1e6,2)} billones de intereses, en {mesde(fin_)} {'quedaron' if U(fin_) >= 0 else 'faltaron'} $ {n(U(fin_)/1e6,2)} billones.", "Los intereses se concentran en enero y julio, así que el mes a mes salta mucho. Para ver la tendencia conviene mirar el año entero.", barras=True)
ind("recaud", "estado", "Recaudación de impuestos", "Recaudación", rc, "pct", "m", "pp", 0, "ARCA, vía datos.gob.ar", "Cuánto más se cobró de impuestos que en el mismo mes del año anterior.",
    f"En {mesde(rc)} se recaudó {contra(U(rc))} que un año antes, en pesos. Los precios subieron {n(en(ia, U0(rc)[:8] + '31')[1],1)}% en ese período.", "Si crece parecido a la inflación, el Estado cobra más o menos lo mismo en términos reales.", barras=True, uni="contra un año antes")
pts = DEU["puntos"]; deu = [[p["fecha"], p["privado"] + p["multi"] + p["bcra"]["total"]] for p in pts]
up = pts[-1]; S_ = U(deu); DP = per(up["fecha"], "m"); DPC = percorto(up["fecha"], "m"); DDE = f"{dia(up['fecha'])} {up['fecha'][:4]}"
pct_ = lambda s: float(s.replace("%", "").replace(",", ".")); PBI = up["total"] / (pct_(up["pbi"]["total"]) / 100)
ind("deuda", "estado", "Deuda con terceros", "Deuda", deu, "usd", "q", "pct", 0, "Secretaría de Finanzas y BCRA; suma de Econochanta", "Lo que el Tesoro y el Banco Central les deben a privados y a organismos internacionales.",
    f"A fin de {mesde(deu)} de {up['fecha'][:4]} el Tesoro y el Banco Central les debían US$ {n(S_/1000)} mil millones a terceros: el {n(S_/PBI*100,1)}% de lo que produce el país en un año.", "No cuenta lo que el Estado se debe a sí mismo. Tampoco entran el swap con China ni los préstamos REPO del Central, porque no aparecen como serie: con ellos sería mayor.", per_=DP)
INDS[-1]["pc"] = DPC; INDS[-1]["datoDe"] = DDE

# ---------- 8. Sector externo ----------
ICA = "INDEC, Intercambio comercial argentino"
def ica(key):  # datos.gob.ar llega tarde: hasta que alcance al informe cargado en manual.json, manda el informe
    m = [[f"{y}-{i+1:02d}-01", v] for y, l in sorted(MANU["comercio"][key].items()) for i, v in enumerate(l)]
    return R[key] if U0(R[key]) >= U0(m) else [p for p in R[key] if p[0] < m[0][0]] + m
ex, im = ica("expo"), ica("impo"); mi = dict(map(tuple, im)); sa = [[a, v - mi[a]] for a, v in ex if a in mi]; cc = R["bpCC"]
def entra(v): return ("entraron", "salieron") if v >= 0 else ("salieron", "entraron")
ind("saldo", "comercio", "Saldo comercial", "Saldo", sa, "usd", "m", "abs", 0, ICA, "Lo que el país les vende a otros países menos lo que les compra.",
    f"En {mesde(sa)} el país {'exportó' if U(sa) >= 0 else 'importó'} US$ {n(U(sa))} millones más de lo que {'importó' if U(sa) >= 0 else 'exportó'}.", "Saldo positivo quiere decir que el comercio deja dólares. Puede crecer porque se exporta más o porque se importa menos: conviene mirar los dos.", barras=True)
ind("expo", "comercio", "Exportaciones", "Exportaciones", ex, "usd", "m", "pct", 0, ICA, "Lo que el país le vendió al mundo en el mes.",
    f"En {mesde(ex)} se exportaron US$ {n(U(ex))} millones: {contra(yy(ex))} que un año antes.", "La cosecha concentra ventas en algunos meses: por eso se compara con el mismo mes del año anterior.", barras=True)
ind("impo", "comercio", "Importaciones", "Importaciones", im, "usd", "m", "pct", 0, ICA, "Lo que el país le compró al mundo en el mes.",
    f"En {mesde(im)} se importaron US$ {n(U(im))} millones: {contra(yy(im))} que un año antes.", "Suelen subir cuando la economía crece o cuando el dólar está barato.", barras=True)
ind("cc", "comercio", "Cuenta corriente", "Cuenta corriente", cc, "usd", "q", "abs", 0, "INDEC, Balance de pagos, vía datos.gob.ar", "Todos los dólares que entran y salen: comercio, servicios, turismo, intereses y ganancias.",
    f"En el {trim(cc)} de {U0(cc)[:4]} {entra(U(cc))[0]} US$ {n(U(cc))} millones más de los que {entra(U(cc))[1]}, contando también servicios, turismo e intereses.", "El 2.º trimestre suele dar bien por la cosecha. Para sacar conclusiones conviene sumar cuatro trimestres.", barras=True)

# ---------- 9. Riesgo y bolsa ----------
ri = R["riesgo"]; r3 = en(ri, menos(U0(ri), 91))
ind("riesgo", "mercados", "Riesgo país", "Riesgo país", ri, "pb", "d", "pb", -1, "J.P. Morgan (EMBI), vía ArgentinaDatos", "Cuánto más que EE.UU. paga la Argentina para endeudarse en dólares.",
    f"El riesgo país está en {n(U(ri))} puntos. Tres meses antes estaba en {n(r3[1])}.", f"{n(U(ri))} puntos quieren decir que la Argentina paga unos {n(U(ri)/100,0)} puntos porcentuales por año más que EE.UU. Cuanto más alto, más caro sale refinanciar la deuda.")

# ---------- listas de cada tema ----------
def filas(xs):  # xs: (nombre, valor, texto, tono)
    m = max(abs(x[1]) for x in xs) or 1; return [dict(n=a, w=round(max(1.5, abs(v) / m * 100), 1), t=t, c=c) for a, v, t, c in xs]
pc = lambda v, d=1: neg(v, d) + n(v, d) + "%"
def fdia(s): return f"{dia(U0(s))} {U0(s)[:4]}"
mas = {k: [] for k in ("dolar", "precios", "actividad", "trabajo", "tasas", "bcra", "estado", "comercio", "mercados")}
og = DEU["organismos"]; otr = up["multi"] - sum(og.values()); mm = lambda v: f"US$ {n(v/1000,1)} mil M"
qu = [("Privados", up["privado"])] + sorted(((k, v) for k, v in og.items()), key=lambda x: -x[1]) + [("Otros organismos", otr), ("Deuda del Banco Central", up["bcra"]["total"])]
an = DEU["vencimientos"]["anual"]
def fv_(a, i): return (("2.º semestre " if up["fecha"][5:7] == "06" else "Resto de ") + a) if i == 0 and up["fecha"][5:7] != "12" else ("Desde " + a.split("/")[0].strip()[:4]) if "/" in a else a
mas["estado"] = [dict(id="aquien", t="A quién le debe", filas=filas([(a, v, mm(v), "c") for a, v in qu]), nota=f"Deuda con terceros a fin de {mesan(deu)}.", fu=f"Secretaría de Finanzas y BCRA · {DDE}"),
  dict(id="cuando", t="Cuándo hay que pagar", filas=filas([(fv_(a, i), v, mm(v), "c") for i, (a, v) in enumerate(zip(an["anios"], an["total"]))]), nota=f"Capital e intereses de toda la deuda del Tesoro, incluida la que tiene el propio Estado, que suele renovarse. Foto al {DDE}.", fu="Secretaría de Finanzas")]

# ---------- más variables (v3) ----------
def sec(id, tema, g, nom, corto, s, k, u, tipo, dirr, fu, que, barras=False, uni="", per_=None, lect="", resp=None, vivo=None, resp_t=""):
    x = ind(id, tema, nom, corto, s, k, u, tipo, dirr, fu, que, "", lect, barras=barras, uni=uni, per_=per_, g=g, pri=0, vivo=vivo, resp_t=resp_t)
    x["resp"] = resp or f"{nom}: {x['val'].replace(' bill.', ' billones').replace(' M', ' millones')}{' ' + uni if uni else ''}."
    return x
# dólares
cri = dol("cripto", "dCripto"); brx = lambda s: [[a, (v / dof[a] - 1) * 100] for a, v in s if a in dof]
sec("cripto", "dolar", "Cotizaciones", "Dólar cripto", "Cripto", cri, "ars", "d", "pct", 0, DA, "Lo que cuesta comprar dólares digitales (USDT) con pesos. Funciona también de noche y los fines de semana.", uni="para la venta", per_=hora("cripto"), vivo="cripto", resp_t="El dólar cripto está a {v}: {dif} que el oficial. En un año {an}.")
sec("mayorista", "dolar", "Cotizaciones", "Dólar mayorista", "Mayorista", R["tcMay"], "ars", "d", "pct", 0, "BCRA, tipo de cambio mayorista de referencia", "El que usan bancos y empresas para importar y exportar. Sobre este precio se arma el resto.")
CB = CB_
sec("breBlue", "dolar", "Brechas", "Brecha del blue", "Blue contra oficial", brx(bl), "pct", "d", "pp", -1, CB, "Cuánto más caro es el dólar blue que el oficial.", vivo="blue")
sec("breMep", "dolar", "Brechas", "Brecha del MEP", "MEP contra oficial", brx(mep), "pct", "d", "pp", -1, CB, "Cuánto más caro es el dólar MEP que el oficial.", vivo="mep")
# precios
RU = "INDEC, IPC por división"; er = E["ipc_rubros"]
for id_, nm, s_, q in (
  ("rAlim", "Alimentos y bebidas", pt(er["01"]), "Alimentos y bebidas sin alcohol: lo que más pesa en la canasta."),
  ("rBeb", "Alcohol y tabaco", I["ipcBebidas"], "Bebidas alcohólicas y cigarrillos."), ("rRopa", "Ropa y calzado", I["ipcPrendas"], "Prendas de vestir y calzado. Cambia mucho con la temporada."),
  ("rViv", "Vivienda y servicios", pt(er["04"]), "Alquiler, expensas, agua, luz y gas."), ("rEqui", "Equipamiento del hogar", I["ipcEquipamiento"], "Muebles, electrodomésticos y mantenimiento de la casa."),
  ("rSalud", "Salud", I["ipcSalud"], "Prepagas, consultas y medicamentos."), ("rTrans", "Transporte", I["ipcTransporte"], "Boletos, nafta, autos y su mantenimiento."),
  ("rComu", "Comunicación", I["ipcComunicaciones"], "Teléfono e internet."), ("rRecr", "Recreación y cultura", pt(er["09"]), "Turismo, espectáculos, libros y equipos."),
  ("rEduc", "Educación", I["ipcEducacion"], "Cuotas de colegios y cursos. Salta al empezar las clases."), ("rRest", "Restaurantes y hoteles", pt(er["11"]), "Comer afuera y alojarse."), ("rVar", "Bienes y servicios varios", pt(er["12"]), "Cuidado personal y otros gastos.")):
    sec(id_, "precios", "Por rubro, suba del mes", nm, nm, vm(s_), "pct", "m", "pp", -1, RU, q, barras=True, uni="en el mes")
sec("canAlim", "precios", "Canastas y ajustes", "Canasta de alimentos, hogar de 4", "Comida, hogar de 4", ca, "ars", "m", "pct", -1, "INDEC, canasta básica alimentaria (Gran Buenos Aires)", "Lo que necesita por mes una familia de cuatro solo para comer. Por debajo de esa línea, el INDEC la cuenta como indigente.")
sec("uva", "precios", "Canastas y ajustes", "UVA", "UVA", R["uva"], "ars2", "d", "pct", 0, "BCRA, vía ArgentinaDatos", "La unidad con la que se ajustan los créditos hipotecarios y algunos plazos fijos. Sigue a la inflación con demora.")
# actividad
pbv = [[a, (v / en(pb, anio_antes(a))[1] - 1) * 100] for a, v in pb if en(pb, anio_antes(a)) and en(pb, anio_antes(a))[0] == anio_antes(a)]
sec("pbi", "actividad", "Principales", "Producto bruto interno (PBI)", "PBI", pbv, "pct", "q", "pp", 1, "Cálculo de Econochanta con Cuentas nacionales del INDEC, vía datos.gob.ar", "Cuánto creció o cayó, contra un año antes, todo lo que produce el país.", barras=True, uni="contra un año antes",
    resp=f"En el {trim(pbv)} de {U0(pbv)[:4]} el PBI {'creció' if U(pbv)>0 else 'cayó'} {n(U(pbv),1)}% contra un año antes.")
# consumo: cambio contra un año antes, en cantidades (sin la suba de precios). Es la comparación que publica el INDEC
def ia_(s): m = {a[:7]: v for a, v in s}; return [[a, round((v / m[f"{int(a[:4])-1}{a[4:7]}"] - 1) * 100, 1)] for a, v in s if m.get(f"{int(a[:4])-1}{a[4:7]}")]
def trims(s):  # suma por trimestre, solo los completos
    q = {}
    for a, v in s: q.setdefault(f"{a[:4]}-{(int(a[5:7])-1)//3*3+1:02d}-01", []).append(v)
    return [[a, sum(l)] for a, l in q.items() if len(l) == 3]
def racha(s):  # cuántos períodos seguidos lleva del mismo lado de cero
    k = 0
    for _, v in reversed(s):
        if (v > 0) != (U(s) > 0) or round(v, 1) == 0: break
        k += 1
    return k
def seguidos(s, sube, baja):  # la racha se cuenta desde tres períodos
    k = racha(s); return f"Van {k} meses seguidos de {sube if U(s) > 0 else baja}. " if k >= 3 else ""
va = lambda s: contra(U(s)) + " que un año antes"
G1 = "Consumo"; sup, may, sho = ia_(CO["superReal"]), ia_(CO["mayorReal"]), [p for p in ia_(CO["shopReal"]) if p[0] >= "2022-10"]
SA = "contra un año antes"; vs_ = CO["superVentas"]
sec("super", "actividad", G1, "Ventas en supermercados", "Supermercados", sup, "pct", "m", "pp", 1, "INDEC, Encuesta de supermercados", "Cuánta mercadería vendieron, comparada con el mismo mes del año anterior y sin contar la suba de precios.", barras=True, uni=SA,
    resp=f"En {mesde(sup)} los supermercados vendieron {va(sup)}, sin contar los aumentos.", lect=seguidos(sup, "suba", "baja") + f"Mide cantidades, no plata. En pesos vendieron {contra(yy(vs_))}, pero eso incluye los aumentos de precios. No abarca almacenes, ferias ni otros comercios de barrio.")
sec("mayor", "actividad", G1, "Ventas en mayoristas", "Mayoristas", may, "pct", "m", "pp", 1, "INDEC, Encuesta de autoservicios mayoristas", "Lo que los autoservicios mayoristas les vendieron a los consumidores, sin contar la suba de precios.", barras=True, uni=SA,
    resp=f"En {mesde(may)} los mayoristas vendieron {va(may)}, sin contar los aumentos.", lect=seguidos(may, "suba", "baja") + "Son las ventas a familias, no a otros comercios. Salta más que la de supermercados: conviene mirar varios meses.")
sec("shop", "actividad", G1, "Ventas en shoppings", "Shoppings", sho, "pct", "m", "pp", 1, "INDEC, Encuesta nacional de centros de compras", "Cuánto vendieron los centros de compras, sin contar la suba de precios.", barras=True, uni=SA,
    resp=f"En {mesde(sho)} los shoppings vendieron {va(sho)}, sin contar los aumentos.", lect=seguidos(sho, "suba", "baja") + "Pesa mucho la ropa, así que depende de la temporada y de las promociones. El gráfico empieza en octubre de 2022: antes, los cierres de la pandemia deforman la comparación.")
cof = CO["confianza"]
sec("confia", "actividad", G1, "Confianza de supermercados y mayoristas", "Confianza del comercio", cof, "pct", "m", "pp", 1, "INDEC, Encuesta de tendencia de negocios", "Cómo ven el negocio los directivos: las ventas de hoy, los stocks y lo que esperan para los próximos tres meses.", barras=True, uni="de −100 a 100",
    resp=f"En {mesde(cof)} la confianza de supermercados y mayoristas fue de {pc(U(cof))}, en una escala de −100 a 100.", lect=f"{'Por debajo de cero hay más respuestas pesimistas que optimistas' if U(cof) < 0 else 'Por encima de cero hay más respuestas optimistas que pesimistas'}. Es una opinión, no una venta: sirve para anticipar hacia dónde va el sector.")
for id_, key, nm, co_, pl in (("vTele", "uTele", "Televisores vendidos", "Televisores", "televisores"), ("vHela", "uHela", "Heladeras vendidas", "Heladeras", "heladeras"), ("vLava", "uLava", "Lavarropas vendidos", "Lavarropas", "lavarropas"), ("vCelu", "uCelu", "Celulares vendidos", "Celulares", "celulares")):
    un = trims(CO[key]); v_ = ia_(un)
    sec(id_, "actividad", "Electrodomésticos, en unidades", nm, co_, v_, "pct", "q", "pp", 1, "Cálculo de Econochanta con la Encuesta de electrodomésticos del INDEC", f"Cuántos {pl} vendieron los comercios en el trimestre, contra el mismo trimestre del año anterior.".replace("Cuántos heladeras", "Cuántas heladeras"), barras=True, uni=SA,
        resp=f"En el {trim(un)} de {U0(un)[:4]} se vendieron {n(U(un))} {pl}, {va(v_)}.", lect="Son unidades, así que los precios no influyen. Cuenta casas de electrodomésticos, supermercados y mayoristas, no todas las ventas del país." + (f" En el trimestre anterior, con el Mundial, se habían vendido {n(un[-2][1])}." if key == "uTele" and U0(un)[:7] == "2026-07" else ""))
G2 = "Cómo se paga en el súper"
for id_, key, nm, co_, q in (("pCre", "superCredito", "Pagos con tarjeta de crédito en el súper", "Tarjeta de crédito", "Compras en supermercados pagadas con crédito, en una o más cuotas."), ("pDeb", "superDebito", "Pagos con tarjeta de débito en el súper", "Tarjeta de débito", "Compras en supermercados pagadas con débito."),
  ("pOtr", "superOtros", "Pagos con billeteras y otros medios en el súper", "Billeteras, QR y otros", "Billeteras virtuales, códigos QR, vales y tarjetas de regalo."), ("pEfe", "superEfectivo", "Pagos en efectivo en el súper", "Efectivo", "Compras en supermercados pagadas con billetes.")):
    sec(id_, "actividad", G2, nm, co_, CO[key], "bill2", "m", "pct", 0, "INDEC, Encuesta de supermercados", q, resp=f"En {mesde(CO[key])} fueron $ {n(U(CO[key]) / 1e6, 2)} billones: {n(U(CO[key]) / U(vs_) * 100, 1)} de cada $ 100 que vendieron los supermercados.", lect="Está en pesos, así que sube con los precios. Para saber si un medio de pago gana lugar, mirá qué parte del total representa.")
# trabajo
EP = "INDEC, Encuesta permanente de hogares"
for id_, key, nm, co, d_, q in (("empleo", "tasa_de_empleo", "Tasa de empleo", "Empleo", 1, "De cada 100 habitantes, cuántos trabajan. Cuenta también a chicos y jubilados."),
  ("activ", "tasa_de_actividad", "Tasa de actividad", "Trabaja o busca", 0, "De cada 100 habitantes, cuántos trabajan o buscan trabajo."),
  ("subocu", "tasa_de_subocupacion", "Subocupación", "Trabaja pocas horas", -1, "De cada 100 personas activas, cuántas trabajan menos de 35 horas y querrían trabajar más."),
  ("demand", "tasa_de_ocupacion_demandante", "Ocupados que buscan otro trabajo", "Busca otro trabajo", -1, "De cada 100 personas activas, cuántas ya trabajan y buscan otro empleo.")):
    sec(id_, "trabajo", "Empleo", nm, co, pt(T_[key]), "pct", "q", "pp", d_, EP, q, barras=True)
for id_, key, nm, co, q in (("salPriv", "salPrivado", "Sueldo privado en blanco contra precios", "Privado en blanco", "Cuánto cambió en un año lo que compra un sueldo privado registrado."), ("salPub", "salPublico", "Sueldo público contra precios", "Sector público", "Cuánto cambió en un año lo que compra un sueldo estatal."), ("salInf", "salNoReg", "Sueldo informal contra precios", "Informal", "Cuánto cambió en un año lo que compra un sueldo sin registrar. Este dato llega con varios meses de demora.")):
    sec(id_, "trabajo", "Sueldos, descontada la inflación", nm, co, real12(I[key]), "pct", "m", "pp", 1, "Cálculo de Econochanta con el Índice de salarios y el IPC del INDEC", q, barras=True, uni="en 12 meses")
sec("ripte", "trabajo", "Montos en pesos", "Sueldo promedio en blanco (RIPTE)", "Sueldo promedio", R["ripte"], "ars", "m", "pct", 0, "Secretaría de Trabajo, vía datos.gob.ar", "El sueldo bruto promedio de quienes tienen un empleo estable en blanco. En junio y diciembre pesa el aguinaldo.")
sec("indig", "trabajo", "Pobreza", "Indigencia", "Indigencia", I["indigencia"], "pct", "s", "pp", -1, EP + " (31 ciudades)", "Personas en hogares que no llegan a cubrir ni la comida.", barras=True, uni="de las personas")
ph = E["pobreza_hogares"]
sec("pobHog", "trabajo", "Pobreza", "Hogares pobres", "Hogares pobres", pt(ph["tasa_pobreza_hogares"]), "pct", "s", "pp", -1, EP + " (31 ciudades)", "Hogares que no llegan a la canasta básica. Da menos que en personas porque los hogares pobres suelen ser más grandes.", barras=True, uni="de los hogares")
# tasas
sec("adel", "tasas", "Lo que cobran los bancos", "Adelanto en cuenta", "Adelanto en cuenta", R["tasaAdelantos"], "pct", "d", "pp", 0, BC, "Lo que se paga por girar en descubierto en una cuenta corriente.", uni="anual (TNA)")
sec("baibar", "tasas", "Entre bancos", "Préstamos entre bancos (BAIBAR)", "Entre bancos", R["tasaBaibar"], "pct", "d", "pp", 0, BC, "Lo que se cobran los bancos entre sí por prestarse plata de un día para el otro.", uni="anual (TNA)")
sec("pases", "tasas", "Entre bancos", "Pases entre terceros", "Pases", R["tasaPases"], "pct", "d", "pp", 0, BC, "Préstamos de un día con bonos en garantía. Marca cuánto vale la plata a muy corto plazo.", uni="anual (TNA)")
# banco central
sec("compras", "bcra", "Principales", "Compras de dólares del Central", "Compras del día", R["comprasDivisas"], "usd", "d", "abs", 1, BC, "Dólares que el Central compró, o vendió si es negativo, en el mercado de cambios ese día.", barras=True)
for id_, key, g_, nm, co, q in (("circ", "circulacion", "Pesos", "Billetes y monedas en circulación", "Billetes en la calle", "Los pesos en efectivo que tienen personas, empresas y bancos."),
  ("dPlazo", "depPlazo", "Depósitos", "Depósitos a plazo", "A plazo", "Plazos fijos y otras colocaciones a término."), ("dAho", "depCA", "Depósitos", "Cajas de ahorro", "Caja de ahorro", "La plata en cajas de ahorro."), ("dCta", "depCC", "Depósitos", "Cuentas corrientes", "Cuenta corriente", "La plata en cuentas corrientes, sobre todo de empresas."),
  ("cHip", "credHipotecarios", "Préstamos", "Créditos hipotecarios", "Hipotecarios", "Préstamos para comprar o construir una vivienda."), ("cPre", "credPrendarios", "Préstamos", "Créditos prendarios", "Prendarios", "Préstamos con un bien en garantía, casi siempre un auto."), ("cDoc", "credDocumentos", "Préstamos", "Documentos", "Documentos", "Préstamos y descuento de cheques, sobre todo a empresas."), ("cAde", "credAdelantos", "Préstamos", "Adelantos", "Adelantos", "Descubiertos en cuenta corriente."),
  ("cPer", "credPersonales", "Préstamos", "Préstamos personales, total prestado", "Personales", "Lo que deben las personas por préstamos personales."), ("cTar", "credTarjetas", "Préstamos", "Deuda con tarjetas de crédito", "Tarjetas", "Consumos con tarjeta de crédito que todavía no se pagaron.")):
    sec(id_, "bcra", g_, nm, co, R[key], "bill", "d", "pct", 0, BC, q + (" Solo en pesos, sin descontar la inflación." if g_ == "Préstamos" else ""))
sec("m2", "bcra", "Pesos", "Crecimiento del dinero (M2)", "Dinero, en un año", R["m2IA"], "pct", "d", "pp", 0, BC, "Cuánto creció en un año la plata disponible: efectivo más cuentas a la vista.", uni="en un año")
# estado
for id_, key, g_, nm, co, q in (("iAport", "fAportes", "De dónde sale la plata", "Aportes y contribuciones", "Aportes", "Lo que pagan empleados y empleadores para jubilaciones y seguridad social."), ("iIva", "fIva", "De dónde sale la plata", "IVA", "IVA", "La parte del impuesto al consumo que queda en la Nación."), ("iGan", "fGanancias", "De dónde sale la plata", "Ganancias", "Ganancias", "La parte del impuesto a los ingresos que queda en la Nación."), ("iCheq", "fDebCred", "De dónde sale la plata", "Impuesto al cheque", "Impuesto al cheque", "El impuesto a los débitos y créditos bancarios."), ("iRet", "fDerExp", "De dónde sale la plata", "Retenciones", "Retenciones", "Los derechos que se cobran a las exportaciones."), ("iBp", "fBienesPers", "De dónde sale la plata", "Bienes personales", "Bienes personales", "El impuesto al patrimonio."), ("iImp", "fImpoDer", "De dónde sale la plata", "Aranceles a la importación", "Aranceles", "Los derechos que se cobran a lo que entra del exterior."),
  ("gJub", "fJubil", "En qué se gasta", "Jubilaciones y pensiones", "Jubilaciones", "El gasto más grande del Estado nacional."), ("gSal", "fSalarios", "En qué se gasta", "Sueldos del Estado", "Sueldos", "Sueldos de la administración nacional."), ("gAsi", "fAsig", "En qué se gasta", "Asignaciones familiares", "Asignaciones", "Asignaciones por hijo y familiares."), ("gPam", "fPami", "En qué se gasta", "PAMI", "PAMI", "Prestaciones de la obra social de jubilados."), ("gPnc", "fPensNC", "En qué se gasta", "Pensiones no contributivas", "Pensiones no contrib.", "Pensiones por discapacidad, vejez y otras que no exigen aportes."), ("gSub", "fSubsidios", "En qué se gasta", "Subsidios económicos", "Subsidios", "Lo que pone el Estado en energía, transporte y otros servicios para que cuesten menos."), ("gObr", "fObra", "En qué se gasta", "Obra pública y otros gastos de capital", "Obra pública", "Rutas, agua, vivienda, energía y otras inversiones, incluidas las que se hacen por medio de las provincias."),
  ("gUni", "fUniversidades", "En qué se gasta", "Universidades nacionales", "Universidades", "Lo que la Nación les transfiere a las universidades."), ("gPro", "fProvincias", "En qué se gasta", "Transferencias a provincias", "Provincias", "Lo que la Nación les envía para gastos corrientes. No incluye la coparticipación."),
  ("gInt", "fIntereses", "En qué se gasta", "Intereses de la deuda", "Intereses", "Se concentran en enero y julio: un mes suelto dice poco.")):
    sec(id_, "estado", g_, nm, co, R[key], "bill2", "m", "pct", 0, HA, q + " En pesos de cada mes, sin descontar la inflación.", barras=True)
tot_ = [[p["fecha"], p["total"] + p["bcra"]["total"]] for p in pts]; ST = U(tot_); INT = up["agencias"]
FD = "Secretaría de Finanzas y BCRA; suma de Econochanta"
sec("deudaTot", "estado", "Deuda", "Deuda total, con la que el Estado se debe a sí mismo", "Intra-Estado y terceros", tot_, "usd", "q", "pct", 0, FD, "Toda la deuda del Tesoro y del Banco Central, incluida la que está en manos de otros organismos públicos.", per_=DP,
    resp=f"El Tesoro y el Banco Central deben US$ {n(ST/1000)} mil millones, pero {n(INT/ST*100,0)} de cada 100 se los deben a otros organismos del propio Estado.", lect="El total sirve para saber cuánto papel hay emitido. Para saber cuánto hay que pagarle a alguien de afuera del Estado, conviene mirar solo a los terceros: la parte intra-Estado suele renovarse.")
sec("deudaInt", "estado", "Deuda", "Lo que el Estado se debe a sí mismo", "Solo intra-Estado", [[p["fecha"], p["agencias"]] for p in pts], "usd", "q", "pct", 0, "Secretaría de Finanzas", "Deuda del Tesoro en manos de organismos públicos. La fuente trimestral no separa cuánto tiene cada uno.", per_=DP)
for x in INDS[-2:]: x["pc"] = DPC; x["datoDe"] = DDE
for x in INDS:
    if x["id"] == "deuda": x.update(g="Deuda", nom="Deuda solo con terceros", corto="Solo terceros")
# ---------- balance cambiario del BCRA ----------
BASE_CAM = "https://api.bcra.gob.ar/indicadorescambiarios/v1/"
COD = ["1013", "1014", "1017", "1020", "1021", "1027", "2003", "3014", "3021", "3024", "3027", "3030", "3034", "4002"]
GUARDADO = J("cambios.json", {"meses": {}})
def baja_cam(ym):
    o = {}
    def pl(z): o[str(z["codigo"])] = z["monto"]; [pl(h) for h in z.get("hijos") or []]
    for z in get(BASE_CAM + "balance?periodo=" + ym.replace("-", ""))["rubros"]: pl(z)
    return {c: round(o[c], 3) for c in COD} if any(o.values()) else None   # todo en cero: mes todavía sin cargar
def cambios():
    y, m = AHORA.year, AHORA.month; lista = []
    for _ in range(64): m -= 1; y, m = (y - 1, 12) if m == 0 else (y, m); lista.append(f"{y}-{m:02d}")
    g = dict(GUARDADO["meses"]); faltan = [k for i, k in enumerate(lista) if i < 8 or k not in g]   # los últimos 8 se revisan siempre
    with ThreadPoolExecutor(4) as ex:
        for k, v in zip(faltan, ex.map(lambda k: intenta("BCRA cambios " + k, lambda: baja_cam(k), None), faltan)):
            if v: g[k] = v
    if g != GUARDADO["meses"]:
        with open(os.path.join(DIR, "cambios.json"), "w", encoding="utf-8") as fh: json.dump({"fuente": "BCRA, API de indicadores cambiarios v1 (balance cambiario, millones de dólares, provisorio)", "meses": dict(sorted(g.items()))}, fh, ensure_ascii=False, separators=(",", ":"))
    return g
CAM = [[k + "-01", v] for k, v in sorted(cambios().items())]
cs_ = lambda c: [[a, o[c]] for a, o in CAM]
FB = "BCRA, Balance cambiario (datos provisorios)"; GB = "Dólares que pasan por el mercado de cambios"
u_ = CAM[-1][1]; assert abs(u_["1013"] + u_["2003"] + u_["3014"] - u_["4002"]) < 5
sec("camCC", "comercio", GB, "Cuenta corriente cambiaria", "Cuenta corriente cambiaria", cs_("1013"), "usd", "m", "abs", 0, FB, "Dólares que entraron menos los que salieron por comercio, servicios, intereses y ganancias. Cuenta lo que se pagó y se cobró de verdad, no lo que se embarcó.", barras=True,
    resp=f"En {mesde(CAM)} {'entraron' if u_['1013'] >= 0 else 'salieron'} US$ {n(u_['1013'])} millones más de los que {'salieron' if u_['1013'] >= 0 else 'entraron'} por comercio, servicios e intereses.", lect="No es lo mismo que el saldo comercial: un barco puede salir en un mes y cobrarse en otro. Y no incluye la compra de dólares para ahorrar, que va en la cuenta financiera.")
for id_, c, nm, co, q in (("camBie", "1014", "Cobros menos pagos por bienes", "Bienes", "Lo que se cobró por exportar menos lo que se pagó por importar."), ("camSer", "1017", "Servicios: cobros menos pagos", "Servicios", "Turismo, tarjetas en el exterior, fletes, software y otros servicios."),
  ("camInt", "1021", "Intereses", "Intereses", "Intereses cobrados menos pagados al exterior, incluidos los del Gobierno y el FMI."), ("camAho", "3030", "Dólares que compran personas y empresas", "Compra para ahorro", "Compra de billetes y transferencias sin un destino específico, menos lo que se vendió. Negativo: se compró más de lo que se vendió."),
  ("camPre", "3021", "Préstamos y líneas de crédito", "Préstamos", "Préstamos que entraron menos los que se devolvieron."), ("camFmi", "3024", "Operaciones con el FMI", "FMI", "Desembolsos del Fondo menos los pagos de capital."), ("camRes", "4002", "Efecto sobre las reservas", "Efecto en reservas", "La suma de todo lo que entró y salió. No incluye el cambio de valor del oro y otras monedas.")):
    sec(id_, "comercio", GB, nm, co, cs_(c), "usd", "m", "abs", 1 if c == "4002" else 0, FB, q, barras=True)
INDS[-1]["resp"] = f"En {mesde(CAM)} {'salieron' if u_['4002'] < 0 else 'entraron'} US$ {n(u_['4002'])} millones más de los que {'entraron' if u_['4002'] < 0 else 'salieron'}."
for id_, key, nm, co, q in (("bpB", "bpBienes", "Bienes, balance de pagos", "Bienes", "Exportaciones menos importaciones de bienes en el trimestre."), ("bpS", "bpServicios", "Servicios, balance de pagos", "Servicios", "Turismo, fletes, software y otros servicios."), ("bpF", "bpCF", "Cuenta financiera", "Cuenta financiera", "Cómo se financió el trimestre: inversiones, préstamos y reservas.")):
    sec(id_, "comercio", "Balance de pagos del INDEC", nm, co, R[key], "usd", "q", "abs", 0, "INDEC, Balance de pagos, vía datos.gob.ar", q, barras=True)
FL = [("Bienes", ["1014"], "Exportaciones cobradas menos importaciones pagadas"), ("Servicios", ["1017"], "Turismo, tarjetas, fletes, software"), ("Intereses y ganancias", ["1020", "1027"], "Intereses de deuda, utilidades y transferencias"),
  ("Compra para ahorro", ["3030"], "Personas y empresas que compran dólares sin un destino específico"), ("Préstamos", ["3021"], "Los que entran menos los que se devuelven"), ("FMI y organismos", ["3024", "3027"], "Desembolsos menos pagos de capital"), ("Bancos", ["3034"], "Dólares propios que suman o reducen los bancos")]
flujo = []
for a, o in CAM[-25:]:
    v = [round(sum(o[c] for c in cs)) for _, cs, _ in FL]; t = round(o["4002"]); flujo.append([a, v + [t - sum(v)], t])
FLU = dict(pasos=[[a, d] for a, _, d in FL] + [["Otros", "Inversiones, títulos y movimientos del Estado"]], meses=[[per(a, "m"), v, t] for a, v, t in flujo])
for x in INDS:
    if x["id"] == "cc": x["g"] = "Balance de pagos del INDEC"
    if x["id"] in ("saldo", "expo", "impo"): x["g"] = "Comercio de bienes"
    if x["id"] in ("oficial", "blue", "mep", "ccl", "tarjeta"): x["g"] = "Cotizaciones"
    if x["id"] == "brecha": x["g"] = "Brechas"
    if x["id"] == "canasta": x["g"] = "Canastas y ajustes"
    if x["tema"] == "precios" and x["g"] == "Principales": x["g"] = "Inflación"
    if x["id"] in ("desoc", "informal"): x["g"] = "Empleo"
    if x["tema"] == "actividad" and x["g"] == "Principales": x["g"] = "Producción"
    if x["id"] == "sueldo": x["g"] = "Sueldos, descontada la inflación"
    if x["id"] in ("smvm", "haber"): x["g"] = "Montos en pesos"
    if x["id"] == "pobreza": x["g"] = "Pobreza"
    if x["id"] in ("tasaDep", "badlar", "tamar"): x["g"] = "Lo que pagan por depósitos"
    if x["id"] == "tasaPers": x["g"] = "Lo que cobran los bancos"
    if x["id"] in ("primario", "financiero", "recaud"): x["g"] = "Resultado"
    if x["id"] == "base": x["g"] = "Pesos"
    if x["id"] == "depositos": x["g"] = "Depósitos"
    if x["id"] == "prestamos": x["g"] = "Préstamos"
CL = dict(cPer="Préstamos personales", cTar="Tarjetas de crédito", gSub="Subsidios", gObr="Obra pública", gUni="Universidades", gPro="Envíos a provincias", iImp="Aranceles", infM="Inflación del mes", infIA="Inflación en 12 meses", nucleo="Inflación núcleo", regulados="Precios regulados", estacionales="Precios estacionales", salPriv="Sueldo privado en blanco", salPub="Sueldo público", salInf="Sueldo informal", sueldo="Sueldo en blanco", ripte="Sueldo promedio, en pesos", informal="Trabajo informal", dPlazo="Depósitos a plazo", dAho="Cajas de ahorro", dCta="Cuentas corrientes", cHip="Créditos hipotecarios", cPre="Créditos prendarios", cDoc="Préstamos con documentos", cAde="Préstamos por adelantos",
  deuda="Deuda, solo terceros", deudaTot="Deuda total", deudaInt="Deuda intra-Estado", gSal="Sueldos del Estado", gInt="Intereses de la deuda", iAport="Aportes", primario="Resultado primario", financiero="Resultado financiero", saldo="Saldo comercial", cc="Cuenta corriente", camCC="Cta. corriente cambiaria", camBie="Dólares por bienes", camSer="Dólares por servicios", camInt="Dólares por intereses", camAho="Dólares para ahorro", camPre="Dólares por préstamos", camFmi="Dólares con el FMI", camRes="Efecto en reservas", bpB="Bienes (trimestre)", bpS="Servicios (trimestre)", breBlue="Brecha del blue", breMep="Brecha del MEP", brecha="Brecha del CCL", compras="Compras del Central", m2="Dinero (M2)")

for x in INDS: x["cl"] = CL.get(x["id"], x["corto"])

# ---------- desgloses ----------
# cada uno reemplaza en la web a las tarjetas de su grupo: una lista ordenada, con el peso de cada parte y cuánto cambió
XI = {x["id"]: x for x in INDS}; _ia = {a[:7]: v for a, v in ia}
DE12 = dict(rAlim=pt(er["01"]), rBeb=I["ipcBebidas"], rRopa=I["ipcPrendas"], rViv=pt(er["04"]), rEqui=I["ipcEquipamiento"], rSalud=I["ipcSalud"], rTrans=I["ipcTransporte"], rComu=I["ipcComunicaciones"], rRecr=pt(er["09"]), rEduc=I["ipcEducacion"], rRest=pt(er["11"]), rVar=pt(er["12"]))
for k, s_ in DE12.items(): XI[k]["ia"] = float(Decimal(repr(yy(s_))).quantize(Decimal("0.1"), ROUND_HALF_UP))
def real(s_, px=None):  # px: índice de precios propio, si no es la inflación general; cambio en 12 meses, descontada la inflación del mismo período (o de los últimos 12 meses publicados)
    return round(((1 + yy(s_) / 100) / (1 + (yy(px) if px else _ia.get(U0(s_)[:7], infIA)) / 100) - 1) * 100, 1)
def suma(*ss):  # suma por fecha, solo donde están todas
    ms = [{a[:10]: v for a, v in z} for z in ss]; return [[a, sum(m[a] for m in ms)] for a in sorted(ms[0]) if all(a in m for m in ms)]
def resta(a, b): mb = {x[:10]: v for x, v in b}; return [[x, v - mb[x[:10]]] for x, v in a if x[:10] in mb]
# grupos de cada desglose: (nombre, nombre corto, color, ids). El color dice de qué se trata y se repite en toda la web: 1 trabajo y personas, 2 precios y consumo, 3 bancos y finanzas, 4 dólares y exterior, 5 Estado
GRU = {"Depósitos": [("A plazo", "A plazo", 3, ["dPlazo"]), ("A la vista", "A la vista", 1, ["dAho", "dCta"])],
  "Préstamos": [("Tarjetas y personales", "Tarjetas", 1, ["cTar", "cPer"]), ("Documentos y adelantos", "Documentos", 3, ["cDoc", "cAde"]), ("Con garantía", "Garantía", 2, ["cHip", "cPre"]), ("En dólares", "Dólares", 4, [])],
  "De dónde sale la plata": [("Aportes", "Aportes", 1, ["iAport"]), ("Consumo y pagos", "Consumo", 2, ["iIva", "iCheq"]), ("Ganancias y patrimonio", "Ganancias", 5, ["iGan", "iBp"]), ("Comercio exterior", "Exterior", 4, ["iRet", "iImp"])],
  "Cómo se paga en el súper": [("Tarjetas", "Tarjetas", 3, ["pCre", "pDeb"]), ("Billeteras, QR y otros", "Billeteras", 1, ["pOtr"]), ("Efectivo", "Efectivo", 2, ["pEfe"])],
  "En qué se gasta": [("Jubilaciones y ayuda social", "Jubilaciones", 1, ["gJub", "gAsi", "gPam", "gPnc"]), ("Sueldos y universidades", "Sueldos", 5, ["gSal", "gUni"]), ("Subsidios y obra pública", "Subsidios", 2, ["gSub", "gObr"]), ("Provincias", "Provincias", 4, ["gPro"]), ("Intereses de la deuda", "Intereses", 3, ["gInt"])]}
def parte(tema, g, t, total, partes, resto, de, k, dec, cola, px=None):  # partes: (id, serie, cómo se dice en la frase)
    fe = min(U0(z)[:10] for z in [total] + [q[1] for q in partes] + [q[1] for q in resto]); c = lambda z: [p for p in z if p[0][:10] <= fe]
    T = U(c(total)); fs = []
    for id_, z, _ in partes: XI[id_]["part"] = round(U(c(z)) / T * 100, 1); XI[id_]["real"] = real(c(z), px); fs.append(id_)
    rs = [dict(n=a, d=d, v=f(U(c(z)), k), part=round(U(c(z)) / T * 100, 1), real=real(c(z), px)) for a, z, d, _ in resto]
    if abs(sum(XI[i]["part"] for i in fs) + sum(z["part"] for z in rs) - 100) > 1: AVISOS.append(f"{g}: las partes no suman el total, no se arma el desglose"); return None
    top = sorted([(XI[a]["part"], b) for a, _, b in partes] + [(z["part"], q[3]) for z, q in zip(rs, resto) if q[3]], key=lambda q: -q[0])[:2]
    mv = sorted([(XI[a]["real"], XI[a]["corto"]) for a, _, _ in partes if XI[a]["part"] >= 1]); hi, lo = mv[-1], mv[0]
    baja = lambda t_: t_ if t_[:2].isupper() else t_[0].lower() + t_[1:]
    dice = lambda q: f"{baja(q[1])}, {n(q[0], 1)}% {'por encima de' if q[0] > 0 else 'por debajo de'} {'los precios' if px else 'la inflación'}"
    fr2 = f"Lo que más creció en un año: {dice(hi)}." if hi[0] > 0 else f"Todo creció menos que {'los precios' if px else 'la inflación'}. Lo que menos perdió: {dice(hi)}."
    if lo[0] < 0 and lo != hi: fr2 += f" Lo que más cayó: {dice(lo)}."
    rt = real(c(total), px); ZS = {a: c(z) for a, z, _ in partes}; gs = []
    assert sorted(i for *_, q in GRU[g] for i in q) == sorted(fs), g  # cada parte está en un grupo, y en uno solo
    for a, co_, col, q in GRU[g]:
        if len(q) > 1: z = suma(*[ZS[i] for i in q]); gs.append(dict(n=a, k=co_, c=col, ids=q, v=f(U(z), k), part=round(U(z) / T * 100, 1), real=real(z, px)))
        else: gs.append(dict(n=a, k=co_, c=col, ids=q))  # un solo dato: la fila es ese dato
    return dict(tema=tema, g=g, tipo="parte", t=t, ids=fs, grupos=gs, resto=rs, f1=f"De cada $ 100 {de}, {n(top[0][0])} {top[0][1]} y {n(top[1][0])} {top[1][1]}.", f2=fr2,
        nota=f"Total: $ {n(T / 1e6, dec)} billones, {per(fe, "m" if k == "bill2" else "d")}. Contra un año antes, {contra(rt)} {'sin contar los aumentos' if px else 'descontada la inflación'}. {cola}", **(dict(px=True) if px else {}))
ORO = lambda t_: "BCRA. El cambio descuenta la inflación de los 12 meses a " + mesan(ia) + "." + t_
gt = suma(R["fGastoPrim"], R["fIntereses"]); ING = [("iAport", "fAportes", "son aportes"), ("iIva", "fIva", "son IVA"), ("iGan", "fGanancias", "son Ganancias"), ("iCheq", "fDebCred", "son impuesto al cheque"), ("iRet", "fDerExp", "son retenciones"), ("iImp", "fImpoDer", "son aranceles"), ("iBp", "fBienesPers", "son Bienes personales")]
GAS = [("gJub", "fJubil", "van a jubilaciones"), ("gSal", "fSalarios", "a sueldos"), ("gSub", "fSubsidios", "a subsidios"), ("gAsi", "fAsig", "a asignaciones"), ("gPam", "fPami", "al PAMI"), ("gObr", "fObra", "a obra pública"), ("gUni", "fUniversidades", "a universidades"), ("gPnc", "fPensNC", "a pensiones no contributivas"), ("gPro", "fProvincias", "a provincias"), ("gInt", "fIntereses", "a intereses")]
DEP = [("dPlazo", "depPlazo", "están a plazo"), ("dAho", "depCA", "en cajas de ahorro"), ("dCta", "depCC", "en cuentas corrientes")]
CRE = [("cDoc", "credDocumentos", "con documentos"), ("cTar", "credTarjetas", "con tarjeta"), ("cPer", "credPersonales", "son préstamos personales"), ("cAde", "credAdelantos", "son adelantos"), ("cHip", "credHipotecarios", "son hipotecarios"), ("cPre", "credPrendarios", "son prendarios")]
L_ = lambda q: [(a, R[b], c) for a, b, c in q]; S_u = lambda q: suma(*[R[b] for _, b, _ in q]); HC = "Secretaría de Hacienda (IMIG), vía datos.gob.ar; las partes y el cambio los calcula Econochanta."
PAG = [("pCre", CO["superCredito"], "se pagan con crédito"), ("pDeb", CO["superDebito"], "con débito"), ("pOtr", CO["superOtros"], "con billeteras, QR y otros"), ("pEfe", CO["superEfectivo"], "en efectivo")]
DESG = [
  dict(tema="precios", g="Por rubro, suba del mes", tipo="precio", t="Por rubro", ids=list(DE12)),
  dict(tema="trabajo", g="Sueldos, descontada la inflación", tipo="signo", t="Sueldos contra precios", ids=["sueldo", "salPriv", "salPub", "salInf"], nota=f"Cambio en 12 meses, a {mesan(sr)}. A la derecha de la línea, el sueldo le ganó a los precios. El dato del sector informal llega con más demora que los otros. Cálculo de Econochanta con datos del INDEC."),
  dict(tema="tasas", g="Lo que pagan por depósitos", junta=["Lo que cobran los bancos", "Entre bancos"], tipo="tasa", t="Lo que pagan y lo que cobran los bancos", ids=["tasaDep", "badlar", "tamar", "tasaPers", "adel", "baibar", "pases"], f1=f"Por un plazo fijo pagan {pc(U(td))} al año. Por un préstamo personal cobran {pc(U(tp))}.", nota="Tasas nominales anuales, sin gastos ni impuestos. BCRA, al " + fdia(td) + "."),
  parte("actividad", G2, G2, vs_, PAG, [], "que se gastan en el súper", "bill2", 2, "Los aumentos son los de los propios supermercados, según el INDEC. Encuesta de supermercados.", CO["superPrecios"]),
  parte("bcra", "Depósitos", "Depósitos", dp, L_(DEP), [("Otros depósitos", resta(dp, S_u(DEP)), "", "")], "depositados", "bill", 1, ORO(" Incluye los depósitos en dólares, pasados a pesos.")),
  parte("bcra", "Préstamos", "Préstamos", pr, L_(CRE), [("En dólares", resta(pr, suma(S_u(CRE), R["credOtros"])), "Pasados a pesos", "son en dólares"), ("Otros en pesos", R["credOtros"], "", "")], "prestados", "bill", 1, ORO(" «En dólares» es el total menos los préstamos en pesos.")),
  parte("estado", "De dónde sale la plata", "De dónde sale la plata", R["fIngresos"], L_(ING), [("Todo lo demás", resta(R["fIngresos"], S_u(ING)), "", "")], "que entran al Estado", "bill2", 2, HC),
  parte("estado", "En qué se gasta", "En qué se gasta", gt, L_(GAS), [("Todo lo demás", resta(gt, S_u(GAS)), "", "")], "que gasta el Estado", "bill2", 2, HC)]
DESG = [z for z in DESG if z]

# ---------- deuda, precios, región, mandatos y preguntas ----------
DEUX = dict(hist=[[(MESL[int(up["fecha"][5:7])-1].capitalize() + " " + up["fecha"][:4]) if not h["anio"].isdigit() else h["anio"], h["total"], h["neta"]] for h in DEU["historia"]], tot=round(ST), ter=round(S_),
  partes=[["El Estado a sí mismo", round(INT), "Deuda del Tesoro en manos de organismos públicos. Suele renovarse."], ["Privados", round(up["privado"]), "Bonos y letras en manos de personas, empresas, bancos y fondos."], ["Organismos internacionales", round(up["multi"]), "FMI, BID, Banco Mundial y otros."], ["Deuda del Banco Central", round(up["bcra"]["total"]), "Títulos y letras propios del Central."]],
  pbi=[round(ST / PBI * 100, 1), round(S_ / PBI * 100, 1)], fecha=DDE, intro=f"De cada 100 dólares de deuda, {n(INT/ST*100)} están en manos de otros organismos públicos. Por eso hay dos números, y los dos son ciertos.")
DIV = [("Alimentos y bebidas", pt(E["ipc_rubros"]["01"])), ("Bebidas alcohólicas y tabaco", I["ipcBebidas"]), ("Ropa y calzado", I["ipcPrendas"]), ("Vivienda, agua, luz y gas", pt(E["ipc_rubros"]["04"])), ("Equipamiento del hogar", I["ipcEquipamiento"]), ("Salud", I["ipcSalud"]), ("Transporte", I["ipcTransporte"]), ("Comunicación", I["ipcComunicaciones"]), ("Recreación y cultura", pt(E["ipc_rubros"]["09"])), ("Educación", I["ipcEducacion"]), ("Restaurantes y hoteles", pt(E["ipc_rubros"]["11"])), ("Bienes y servicios varios", pt(E["ipc_rubros"]["12"]))]
ult_ = max(U0(s) for _, s in DIV); RG = {"GBA": "Gran Buenos Aires"}
PREC = dict(mes=MIPC, anio=U0(infm)[:4], prom=[im1, round(infIA, 1)], rubros=[[a, round(U(vm(s)), 3), round(yy(s), 3)] for a, s in DIV if U0(s) == ult_],
  regiones=[[RG.get(k, k), U(v["infM"]), U(v["infIA"])] for k, v in E["ipc_regiones"].items() if k != "Nacional" and U0(v["infM"]) == U0(infm)])
rg = MANU["region"]; fr = rg["mes"]; am = next(v for a, v in infm if a[:7] == fr); aa = next(v for a, v in ia if a[:7] == fr); mr = MESL[int(fr[5:7])-1]
ot = [p["ia"] for p in rg["paises"]]; om = [p["m"] for p in rg["paises"]]
rango = lambda l: f"entre {n(min(l),1)}% y {n(max(l),1)}%"
REG = dict(paises=[dict(n="Argentina", m=am, ia=aa, tM=pc(am), tIa=pc(aa))] + rg["paises"], titIa=f"En un año los precios subieron {n(aa,1)}% acá y {rango(ot)} en los países vecinos", titM=f"En {mr} los precios subieron {n(am,1)}% acá y {rango(om)} en los países vecinos",
  baseIa=f"{mr.capitalize()} {fr[:4]} contra {mr} {int(fr[:4])-1}.", baseM=f"{mr.capitalize()} {fr[:4]} contra el mes anterior.", fuente="INDEC, " + rg["fuente"])

MA = MANU["mandatos"]; b_ = MA["base"]; ini = "2023-11"; mi_ = {m["id"]: m for m in MA["inds"]}
def fila_(k, v, s, d): m = mi_[k]; m["v"].append(round(v, 1)); m["s"].append(s); m["d"].append(d)
sg = lambda v, d=1, u="%": ("+" if v > 0 else neg(v, d)) + n(v, d) + u
cad = [v for a, v in infm if a[:7] > ini]; p_ = 1
for v in cad: p_ *= 1 + v / 100
inf_ = (p_ - 1) * 100; fila_("inf", inf_, sg(inf_, 0), f"{n((p_ ** (1 / len(cad)) - 1) * 100, 1)}% por mes, a {percorto(U0(infm),'m')[:3]} {U0(infm)[:4]}")
v = (U(of) / b_["dolar"] - 1) * 100; fila_("dol", v, sg(v, 0), f"de $ {n(b_['dolar'])} a $ {n(U(of))}"); rl = ((1 + v / 100) / p_ - 1) * 100
mi_["dol"]["nota"] = f"Es la suba en pesos, sin descontar la inflación. Descontándola, el dólar se encareció 43,7% y 66,5% en los dos primeros períodos, se abarató 38,1% en el tercero y se {'abarató' if rl < 0 else 'encareció'} {n(rl,1)}% en el actual."
v = U(ri) - b_["riesgo"]; fila_("rie", v, sg(v, 0, " pb"), f"de {n(b_['riesgo'])} a {n(U(ri))}, al {fdia(ri)}")
v = (U(re_) / b_["reservas"] - 1) * 100; fila_("res", v, sg(v, 0 if abs(v) >= 100 else 1), f"de US$ {n(b_['reservas'])} M a {n(U(re_))} M, al {fdia(re_)}")
ed = {a[:7]: v for a, v in em}; ks = ["2011-11", "2015-11", "2019-11", "2023-11", U0(em)[:7]]   # el INDEC corrige la serie: se recalculan los cuatro
mi_["act"].update(v=[], s=[], d=[])
for i in range(4):
    a, b = ed[ks[i]], ed[ks[i+1]]; v = (b / a - 1) * 100; fila_("act", v, sg(v), f"índice de {n(a,1)} a {n(b,1)}" + (f", a {percorto(U0(em),'m')[:3]} {U0(em)[:4]}" if i == 3 else ""))
v = U(de) - b_["desocupacion"]; fila_("des", v, sg(v, 1, " pp"), f"de {n(b_['desocupacion'],1)}% a {n(U(de),1)}%, {per(U0(de),'q')}")
act_ = [[a, x] for a, x in po if a >= "2024-01"]; mxp = max(act_, key=lambda z: z[1]); v = U(po) - b_["pobreza"]
fila_("pob", v, sg(v, 1, " pp"), f"de {n(b_['pobreza'],1)}% a {n(U(po),1)}%; máximo {n(mxp[1],1)}%"); mi_["pob"]["nota"] = f"Se publica por semestre. El máximo del período actual fue {n(mxp[1],1)}%, en el {per(mxp[0],'s').rsplit(' ',1)[0]} de {mxp[0][:4]}."
ipm = {a[:7]: v for a, v in I["ipcGeneral"]}; sam = {a[:7]: v for a, v in I["salarios"]}; uk = max(set(ipm) & set(sam))
v = ((sam[uk] / sam[ini]) / (ipm[uk] / ipm[ini]) - 1) * 100; fila_("sal", v, sg(v), f"descontada la inflación, a {MES[int(uk[5:7])-1]} {uk[:4]}")
MAND = dict(gob=MA["gob"], inds=MA["inds"])

fl_ = dict(zip([a for a, _, _ in FL] + ["Otros"], flujo[-1][1])); tot_f = flujo[-1][2]; mf_ = mesde(CAM); ymc = U0(I["ipcGeneral"])[:4]
acum = (U(I["ipcGeneral"]) / next(v for a, v in I["ipcGeneral"] if a[:7] == f"{int(ymc)-1}-12") - 1) * 100
ent = [f"US$ {n(v)} millones por {a[0].lower() + a[1:] if a != 'FMI y organismos' else a}" for a, v in fl_.items() if v > 0 and a != "Otros"]; sal = [f"{n(v)} por {a[0].lower() + a[1:] if a != 'FMI y organismos' else a}" for a, v in fl_.items() if v < 0 and a != "Otros"]
Y = lambda l: l[0] if len(l) == 1 else ", ".join(l[:-1]) + " y " + l[-1]
PREG = [
 ["Si las exportaciones dejan dólares, ¿por qué bajan las reservas?" if fl_["Bienes"] > 0 and tot_f < 0 else "¿Qué movió las reservas del Banco Central?",
  ("Porque el comercio es una parte. " if fl_["Bienes"] > 0 and tot_f < 0 else "") + f"En {mf_} entraron {Y(ent) if ent else 'pocos dólares'}. Salieron {Y(sal) if sal else 'pocos'}. Con otros movimientos menores, las reservas {'perdieron' if tot_f < 0 else 'sumaron'} US$ {n(tot_f)} millones por estas operaciones."],
 [f"¿La deuda es de {n(ST/1000)} mil o de {n(S_/1000)} mil millones?", f"Las dos. El Tesoro y el Banco Central deben US$ {n(ST/1000)} mil millones en total. De eso, {n(INT/1000)} mil se los deben a otros organismos del Estado. Con terceros quedan {n(S_/1000)} mil millones. Datos a {mesan(deu)}."],
 ["¿Por qué la actividad tiene dos porcentajes?", f"Son dos comparaciones. Contra {mesde(em,-2)}, {mesde(em)} dio {sg(ev)}. Contra {mesde(em)} de {int(U0(em)[:4])-1}, {sg(ey)}. La primera dice hacia dónde va; la segunda, si se produce más o menos que hace un año. Pueden ir en sentidos distintos."],
 ["¿Por qué hay tres porcentajes de inflación?", f"Los tres llegan a {mesan(infm)} pero arrancan en lugares distintos: {pc(im1)} contra {mesde(infm,-2)}, {pc(acum)} contra diciembre de {int(ymc)-1} y {pc(infIA)} contra {MIPC} de {int(U0(infm)[:4])-1}. Las tasas mensuales se encadenan, no se suman."] if U0(infm)[5:7] != "12" else
 ["¿Por qué hay dos porcentajes de inflación?", f"Los dos llegan a {mesan(infm)} pero arrancan en lugares distintos: {pc(im1)} contra {mesde(infm,-2)} y {pc(infIA)} contra diciembre de {int(ymc)-1}. Las tasas mensuales se encadenan, no se suman."],
 ["¿El Central puede usar todas las reservas?", "No. Las brutas suman todo lo que tiene. Para saber cuánto puede usar hay que restar lo que debe a corto plazo. Econochanta todavía no publica reservas netas."]]

TE = [("dolar", "Dólar"), ("precios", "Precios"), ("actividad", "Actividad"), ("trabajo", "Trabajo y sueldos"), ("tasas", "Tasas"), ("bcra", "Banco Central"), ("estado", "Estado y deuda"), ("comercio", "Sector externo"), ("mercados", "Riesgo y bolsa")]
acc = [[x["symbol"], x["c"], x["pct_change"], round(x["v"] * x["c"])] for x in ACC if len(x["symbol"]) <= 5] if ACC else (PREVIO.get("acc") or [])
accH = f"{AHORA:%H:%M}" + f" del {dia(HOY)}" if ACC else PREVIO.get("accH", "")
ORDEN = {t: i for i, (t, _) in enumerate(TE)}; INDS.sort(key=lambda x: ORDEN[x["tema"]])
for x in INDS:
    for k in ("ant", "pri", "aprox"): x.pop(k, None)
out = dict(generado=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), consultado=CONS, hoy=HOY, F=F, temas=[dict(id=a, nom=b, mas=mas[a]) for a, b in TE], inds=INDS, flujo=FLU, deudaX=DEUX, precios=PREC, desgloses=DESG, region=REG, mandatos=MAND, preguntas=PREG, dolares=[{k: x.get(k) for k in ("casa", "compra", "venta", "fechaActualizacion")} for x in DOL.values()], acc=acc, accH=accH)
if len(INDS) < 95: sys.exit("Faltan indicadores, no se guarda")
txt = json.dumps(out, ensure_ascii=False, separators=(",", ":"))
if "NaN" in txt or "Infinity" in txt: sys.exit("Hay valores inválidos, no se guarda")
with open(OUT, "w", encoding="utf-8") as fh: fh.write(txt)
print(f"{len(INDS)} indicadores, {len(txt)//1024} KB, {CONS}")
for a in AVISOS: print("AVISO", a)
