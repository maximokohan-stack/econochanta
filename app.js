/*
 * Econochanta: navegación, datos en vivo y armado de cada pantalla.
 *
 *  - Los datos vienen armados en data/indicadores.json (scripts/build_indicadores.py, cada hora) y acá se
 *    pisan con las cotizaciones del momento: DolarAPI (dólares) y data912 (acciones y bonos, con demora).
 *  - La plantilla está en index.html y la pinta motor.js. Cada pantalla es una función que devuelve sus valores.
 *  - Si una fuente falla, queda el último dato real con su fecha. Nunca se completa con un valor inventado.
 */
(function () {
"use strict";

const KEY_TEMA = "econochanta:v1:tema";
const CADA_MS = 5 * 60 * 1000;
const MES3 = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];
const MESL = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"];

// direcciones: #indicadores/<dato o vista>. Las viejas (de versiones anteriores y accesos directos) siguen andando.
const VISTAS = { movimientos: "mov", mandatos: "man", tabla: "tab" };
const TEMAS_VIEJOS = { dolares: "oficial", inflacion: "infM", tasas: "tasaDep", estado: "primario", actividad: "emae", bcra: "reservas", mercados: "riesgo", argentina: "", recientes: "movimientos", mandatos: "mandatos", tabla: "tabla", tablero: "" };
const PAGINAS_VIEJAS = { metodologia: "fuentes", glosario: "fuentes" };
// nombres de datos que cambiaron: los usan las notas de Análisis, el glosario y los enlaces viejos
const ID_NUEVO = { transporte: "rTrans", salud: "rSalud", educacion: "rEduc", prendas: "rRopa", equipamiento: "rEqui", comunicaciones: "rComu", bebidas: "rBeb", tcMay: "mayorista", circ: "circ", tasaPases: "pases", tasaBaibar: "baibar", tasaAdelantos: "adel", depCC: "dCta", depCA: "dAho", depPlazo: "dPlazo", credAdelantos: "cAde", credDocumentos: "cDoc", credHipotecarios: "cHip", credPrendarios: "cPre", salarios: "sueldo", salNoReg: "salInf", resPrim: "primario", resFin: "financiero", intereses: "gInt", iva: "iIva", ganancias: "iGan", aportes: "iAport", derExp: "iRet", debCred: "iCheq", bienesPers: "iBp", jubil: "gJub", pami: "gPam", asig: "gAsi", pensNC: "gPnc", salEstado: "gSal", recaudIA: "recaud", bpCC: "cc", bpCF: "bpF", bpBienes: "bpB", bpServicios: "bpS" };
const GLOSA_NO = ["salarios", "salNoReg", "salPriv", "salPub", "pbi", "recaud"]; // el dato de ahora se calcula distinto que el que explica el glosario
const CINTA = [["riesgo", "Riesgo país"], ["oficial", "Dólar oficial"], ["blue", "Dólar blue"], ["mep", "Dólar MEP"], ["ccl", "Dólar CCL"], ["tarjeta", "Dólar tarjeta"], ["cripto", "Dólar cripto"], ["brecha", "Brecha"], ["reservas", "Reservas"], ["compras", "Compras del día"], ["badlar", "BADLAR"], ["tasaDep", "Plazo fijo"], ["uva", "UVA"]];
const RARO = ["bolsa", "contadoconliqui", "cripto"]; // si la compra y la venta están muy separadas no hay un precio real (pasa en feriados): se descarta
const EMPRESA = { GGAL: "Galicia", YPFD: "YPF", PAMP: "Pampa", BMA: "Macro", TXAR: "Ternium", ALUA: "Aluar", CEPU: "Central Puerto", TGSU2: "TGS", BBAR: "Francés", LOMA: "Loma Negra", TGNO4: "TGN", SUPV: "Supervielle", TECO2: "Telecom", EDN: "Edenor", TRAN: "Transener", CRES: "Cresud", COME: "Comercial del Plata", VALO: "Grupo Valores", BYMA: "BYMA", METR: "Metrogas", IRSA: "IRSA", MIRG: "Mirgor", AGRO: "Agrometal", CVH: "Cablevisión Holding", BHIP: "Banco Hipotecario", ECOG: "Ecogas", MOLI: "Molinos", LEDE: "Ledesma", HARG: "Holcim", TS: "Tenaris" };

const nb = (t) => t.replace(/\$ /g, "$\u00a0").replace(/ bill\./g, "\u00a0bill.").replace(/ pp/g, "\u00a0pp").replace(/ pb"/g, '\u00a0pb"'); // el número no se corta de su unidad
const bsas = (t) => new Date(t - 3 * 3600000).toISOString(); // fecha y hora de Buenos Aires (UTC-3)
const diaMes = (f) => Number(f.slice(8, 10)) + " " + MES3[Number(f.slice(5, 7)) - 1];
const pedir = (url, ms) => { const c = new AbortController(); const t = setTimeout(() => c.abort(), ms || 15000); return fetch(url, { signal: c.signal }).then((r) => { if (!r.ok) throw new Error("HTTP " + r.status); return r.text(); }).finally(() => clearTimeout(t)); };

// cada color dice de qué se trata: f1 producción, trabajo y personas; f2 precios y consumo; f3 bancos y finanzas; f4 dólares y exterior; f5 Estado
const FAM = { dolar: "f4", precios: "f2", actividad: "f1", trabajo: "f1", tasas: "f3", bcra: "f3", estado: "f5", comercio: "f4", mercados: "f3" };
class App {
  constructor() {
    this.state = {}; this.scrolls = {};
    this.pintar = window.Motor(document.getElementById("vista"), document.getElementById("app"));
  }
  setState(o) { Object.assign(this.state, o); if (!this._cola) { this._cola = true; Promise.resolve().then(() => { this._cola = false; this.render(); }); } }
  render() { if (this._i) this.pintar(this.renderVals()); }

  /* ---------- navegación ---------- */

  leerRuta() {
    let h = ""; try { h = decodeURIComponent(location.hash.slice(1)); } catch (e) { /* dirección mal escrita: va al inicio */ }
    let [a, b] = h.split(/[:/]/); a = PAGINAS_VIEJAS[a] || a;
    if (a in TEMAS_VIEJOS) { b = b || TEMAS_VIEJOS[a]; a = "indicadores"; }
    if (a === "indicadores") {
      if (VISTAS[b]) return { pantalla: a, ver: VISTAS[b] };
      const id = this._x[b] ? b : ID_NUEVO[b]; return id && this._x[id] ? { pantalla: a, ver: "tema", ind: id } : { pantalla: a, ver: "todos" };
    }
    if (a === "analisis") return { pantalla: a, nota: b || null };
    if (a === "noticias" || a === "fuentes") return { pantalla: a };
    return { pantalla: "inicio", ancla: a === "region" ? "region" : null };
  }
  ruta(p, e, ancla) { return "#" + (ancla || p) + (p !== "indicadores" || !e || e.ver === "todos" ? "" : "/" + (e.ind || Object.keys(VISTAS).find((k) => VISTAS[k] === e.ver))); }
  ir(p, extra, ancla) {
    return (e) => {
      if (e && e.preventDefault) e.preventDefault();
      const { ver, ind, ...resto } = extra || {}; const h = this.ruta(p, extra, ancla);
      Object.assign(this.state, { busca: false }, resto); this._nuevo = true;
      if (location.hash === h) this.alNavegar(); else location.hash = h;
    };
  }
  alNavegar() {
    if (this._hash !== undefined) this.scrolls[this._hash] = window.scrollY; // para que «atrás» vuelva a la misma altura
    const antes = this.state.pantalla, r = this.leerRuta(), nuevo = this._nuevo; this._nuevo = false;
    if (r.ind !== this.state.ind || r.pantalla !== antes) Object.assign(this.state, { i: null, rg: null, fmt: "g" });
    Object.assign(this.state, r); this.render(); this.titulo();
    if (r.pantalla === "noticias") this.traerNoticias();
    if (r.ind && this._x[r.ind].tema === "mercados") this.traerBonos();
    const a = r.ancla && document.getElementById(r.ancla);
    if (a) a.scrollIntoView(); else window.scrollTo(0, nuevo ? 0 : this.scrolls[location.hash] || 0);
    if (antes && (antes !== r.pantalla || r.nota || document.activeElement === document.body)) { const m = document.getElementById("main"); if (m) m.focus({ preventScroll: true }); }
    // en el celular la fila de secciones se desliza: la elegida queda a la vista
    const t = document.querySelector(".secs [aria-pressed=true]"); if (t) { const c = t.parentNode; c.scrollLeft += t.getBoundingClientRect().left - c.getBoundingClientRect().left - (c.clientWidth - t.offsetWidth) / 2; }
    this._hash = location.hash;
  }
  titulo() {
    const s = this.state; const n = s.nota && this.notas().find((x) => x.id === s.nota);
    const t = { indicadores: s.ver === "tema" ? this._x[s.ind].nom : { mov: "Qué se movió", man: "Mandatos", tab: "Tabla" }[s.ver] || "Indicadores", analisis: n ? n.titulo : "Análisis", noticias: "Noticias", fuentes: "Fuentes y criterio" }[s.pantalla];
    document.title = (t ? t + " · " : "") + "Econochanta";
  }
  foco(id) { setTimeout(() => { const e = document.getElementById(id); if (e) e.focus(); }, 30); }
  abre(id) { return this.ir("indicadores", { ver: "tema", ind: id }); }

  /* ---------- datos ---------- */

  async traer() {
    const [base, dia, dol, acc] = await Promise.allSettled([pedir("data/indicadores.json"), pedir("data/diaria.json"), pedir("https://dolarapi.com/v1/dolares"), pedir("https://data912.com/live/arg_stocks")]);
    if (base.status === "rejected" && !this._txt) throw base.reason;
    if (base.status === "fulfilled") { JSON.parse(base.value); this._txt = base.value; }
    const I = JSON.parse(nb(this._txt)); const X = {}; I.inds.forEach((x) => { X[x.id] = x; });
    const ahora = Date.now(), hoy = bsas(ahora).slice(0, 10);
    // el archivo dice «hoy» por el día en que se armó: si es de otro día, va la fecha
    if (I.hoy !== hoy) I.inds.forEach((x) => { if (x.pc === "hoy") { x.pc = diaMes(I.hoy); x.per = x.per === "hoy" ? x.datoDe : x.per.replace("hoy", diaMes(I.hoy)); } });
    this._i = I; this._x = X; this._t = ahora;
    if (dia.status === "fulfilled") this._dia = this.intenta(() => JSON.parse(nb(dia.value)).notas.filter((z) => z.fecha <= hoy && X[z.id])) || this._dia;
    const lista = dol.status === "fulfilled" ? this.intenta(() => JSON.parse(dol.value)) : null;
    if (Array.isArray(lista)) this.intenta(() => this.dolaresEnVivo(lista, hoy, ahora));
    const ac = acc.status === "fulfilled" ? this.intenta(() => this.especies(acc.value)) : null;
    if (ac && ac.length) { I.acc = ac; I.accH = bsas(ahora).slice(11, 16); }
  }
  intenta(f) { try { return f(); } catch (e) { return null; } }
  especies(txt) { return JSON.parse(txt).filter((x) => x.c > 0 && x.v > 0 && isFinite(x.pct_change)).map((x) => [x.symbol, x.c, x.pct_change, x.v * x.c]); }
  refrescar() {
    return this.traer().then(() => { this.render(); if (this.state.pantalla === "noticias") this.traerNoticias(); if (this._bonos) { this._bonos = null; if (this.state.ver === "tema" && this._x[this.state.ind].tema === "mercados") this.traerBonos(); } });
  }
  dolaresEnVivo(lista, hoy, ahora) {
    const C = {}; lista.forEach((d) => { if (d.venta > 0 && d.fechaActualizacion && !(RARO.includes(d.casa) && d.compra && d.venta / d.compra > 1.06)) C[d.casa] = d; });
    const cons = diaMes(hoy) + " " + hoy.slice(0, 4) + ", " + bsas(ahora).slice(11, 16); const of = C.oficial;
    this._i.inds.forEach((x) => {
      const V = x.vivo, c = V && C[V.casa]; if (!c) return;
      const bre = x.k === "pct"; if (bre && !of) return;
      const v = bre ? (c.venta / of.venta - 1) * 100 : c.venta; const f = bsas(new Date(c.fechaActualizacion).getTime()); const dia = f.slice(0, 10);
      if (!isFinite(v) || dia < V.f) return; // más viejo que lo que ya hay
      this.poner(x, v, dia, of && !bre ? (c.venta / of.venta - 1) * 100 : v);
      x.pc = dia === hoy ? "hoy" : diaMes(dia); x.per = bre ? (dia === hoy ? "hoy" : diaMes(dia) + " " + dia.slice(0, 4)) : x.pc + ", " + f.slice(11, 16); x.cons = cons;
    });
  }
  // reemplaza el último valor de un dato y rehace todo lo que depende de él: comparaciones, texto, gráfico y rango del año
  poner(x, v, dia, dif) {
    const V = x.vivo, refs = { ...V.refs }; if (dia > V.f) refs.hoy = [V.f, V.v];
    const claves = ["hoy", "mes", "anio"].filter((k) => V.refs[k]);
    Object.keys(x.mov).forEach((k) => {
      const r = refs[k]; if (!r) return; const c = this.cambio(v, r[1], x); const igual = c.t.startsWith("="); const tono = igual || !x.dirr ? "neutro" : (c.c > 0) === (x.dirr > 0) ? "bien" : "mal"; const pal = igual ? "" : { bien: "mejor", mal: "peor", neutro: "neutral" }[tono]; const a = Math.abs(c.c), sd = V.sd[k];
      x.mov[k] = { txt: c.t, tono, pal, n: igual || a < sd * 0.75 ? 1 : a < sd * 1.75 ? 2 : 3, c: c.c };
      const p = x.comps[claves.indexOf(k)]; if (claves.includes(k) && p) { Object.assign(p, { val: this.fv(r[1], x.k), txt: c.t, tono, pal }); if (k === "hoy") p.etq = "Dato anterior (" + diaMes(r[0]) + ")"; }
    });
    const viejo = x.val; x.val = this.fv(v, x.k); const an = refs.anio && this.cambio(v, refs.anio[1], x);
    const contra = (w) => (/^[^1-9]*$/.test(this.num(w, 1)) ? "lo mismo" : this.num(w, 1) + "% " + (w > 0 ? "más" : "menos"));
    x.resp = V.t ? V.t.replace("{v}", x.val).replace("{dif}", contra(dif)).replace("{b}", contra(v)).replace("{an}", !an || !an.c ? "casi no cambió" : (an.c > 0 ? "subió " : "bajó ") + this.num(an.c, 1) + "%") : x.resp.replace(viejo, x.val);
    const D = x.ser.d, W = x.ser.w; if (dia > V.f) { D.v.push(v); D.v.shift(); D.fin = dia; W.fin = dia; } else D.v[D.v.length - 1] = v; W.v[W.v.length - 1] = v;
    const lo = Math.min(V.mm[0], v), hi = Math.max(V.mm[1], v); x.mn = this.fv(lo, x.k); x.mx = this.fv(hi, x.k); x.pos = Math.round(((v - lo) / ((hi - lo) || 1)) * 100);
    x.datoDe = diaMes(dia) + " " + dia.slice(0, 4);
  }
  traerBonos() {
    if (this._bonos) return; this._bonos = { xs: null };
    pedir("https://data912.com/live/arg_bonds").then((t) => { this._bonos = { xs: this.especies(t), h: bsas(Date.now()).slice(11, 16) }; }, () => { this._bonos = { xs: [], falla: true }; }).then(() => this.setState({}));
  }
  traerNoticias() {
    if (this._notiT && Date.now() - this._notiT < CADA_MS) return; this._notiT = Date.now();
    pedir("news.json").then((t) => { const n = JSON.parse(t); if (!Array.isArray(n.items)) throw new Error("news.json inválido"); this._noti = n; }).catch(() => { this._notiT = 0; this._noti = this._noti || { items: [], falla: true }; }).then(() => this.setState({}));
  }
  bajarCSV(x, filas) {
    const txt = "\ufefffecha;" + x.nom + "\n" + filas.map(([f, v]) => f + ";" + String(v).replace(".", ",")).join("\n") + "\n\nFuente: " + x.fuente + "\n";
    const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([txt], { type: "text/csv;charset=utf-8" })); a.download = "econochanta-" + x.id + ".csv"; document.body.appendChild(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }

  /* ---------- formato ---------- */

  num(v, d) { const p = Math.abs(v).toFixed(d).split('.'); return p[0].replace(/\B(?=(\d{3})+$)/g, '.') + (p[1] ? ',' + p[1] : ''); }
  fv(v, k) { const [p, s, d, q] = this._i.F[k]; const w = v / q; return (w < 0 && Number(Math.abs(w).toFixed(d)) > 0 ? '−' : '') + p + this.num(w, d) + s; }
  fecha(fin, u, atras) {
    const M = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'sep', 'oct', 'nov', 'dic'];
    const [y, m, d] = fin.split('-').map(Number);
    if (u === 'd' || u === 'w') { const t = new Date(Date.UTC(y, m - 1, d - atras * (u === 'w' ? 7 : 1))); return t.getUTCDate() + ' ' + M[t.getUTCMonth()] + ' ' + t.getUTCFullYear(); }
    const t = y * 12 + m - 1 - atras * { m: 1, q: 3, s: 6 }[u]; const yy = Math.floor(t / 12), mm = t % 12;
    if (u === 'm') return M[mm] + ' ' + yy;
    if (u === 'q') return (Math.floor(mm / 3) + 1) + '.º trim ' + yy;
    return (mm < 6 ? '1' : '2') + '.º sem ' + yy;
  }
  cambio(a, b, x) {
    const c = x.tipo === 'pct' ? (a / b - 1) * 100 : a - b;
    const t = x.tipo === 'pct' ? this.num(c, 1) + '%' : x.tipo === 'pp' ? this.num(c, 1) + ' pp' : x.tipo === 'pb' ? this.num(c, 0) + ' pb' : this.fv(Math.abs(c), x.k);
    if (/^[^1-9]*$/.test(t)) return { t: '= sin cambios', c: 0 };
    return { t: (c > 0 ? '▲ ' : '▼ ') + t, c };
  }
  norm(t) { return t.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, ''); }
  grafico(x, s) {
    const rg = s.rg === undefined || s.rg === null ? x.rIni : Math.min(s.rg, x.rangos.length - 1);
    const [, clave, cuantos] = x.rangos[rg]; const S = x.ser[clave]; const v = S.v.slice(-cuantos); const n = v.length;
    const i = s.i === undefined || s.i === null || s.i >= n ? n - 1 : s.i;
    const F = (j) => this.fecha(S.fin, S.u, n - 1 - j); const q = this._i.F[x.k][3];
    let lo = Math.min(...v) / q, hi = Math.max(...v) / q; if (x.barras) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
    const bruto = ((hi - lo) || Math.abs(hi) || 1) / 3; const p10 = Math.pow(10, Math.floor(Math.log10(bruto))); const paso = [1, 2, 2.5, 5, 10].map((k) => k * p10).find((k) => k >= bruto * 0.98);
    const a = Math.floor(lo / paso + 1e-9) * paso, b = Math.ceil(hi / paso - 1e-9) * paso; const dec = paso >= 1 && paso % 1 === 0 ? 0 : paso * 10 % 1 < 1e-9 ? 1 : 2;
    const Y = (w) => 200 - ((w - a) / (b - a)) * 200; const X = (j) => (j / (n - 1)) * 600;
    const ticks = []; for (let w = a; w <= b + paso / 2; w += paso) { const z = Math.abs(w) < paso / 1000 ? 0 : w; ticks.push({ y: (Y(z) / 2).toFixed(2) + '%', t: (z < 0 ? '−' : '') + this.num(z, dec) + (x.k === 'pct' ? '%' : ''), c: z === 0 && x.barras ? 'var(--suave)' : 'var(--linea)' }); }
    const an = 600 / n; const barra = (j) => { const y0 = Y(0), y1 = Y(v[j] / q); const h = Math.max(1.5, Math.abs(y1 - y0)); return 'M' + (j * an + an * 0.12).toFixed(1) + ' ' + Math.min(y0, y0 === y1 ? y0 - 1.5 : y1).toFixed(1) + 'h' + (an * 0.76).toFixed(1) + 'v' + h.toFixed(1) + 'h-' + (an * 0.76).toFixed(1) + 'Z'; };
    const pts = v.map((w, j) => X(j).toFixed(1) + ',' + Y(w / q).toFixed(1));
    const fija = (j) => this.setState({ i: Math.max(0, Math.min(n - 1, j)) });
    const UN = { ars: 'En pesos.', ars2: 'En pesos.', pct: '', pb: 'En puntos básicos: 100 equivalen a 1 punto porcentual.', idx: 'Índice: 2004 = 100.', usd: 'En millones de dólares.', bill: 'En billones de pesos.', bill2: 'En billones de pesos.' }[x.k];
    const ult = i === n - 1; const dif = this.cambio(v[n - 1], v[i], x);
    const vista = s.fmt || 'g';
    const kk = x.id + rg; if (kk !== this._gk) { this._gk = kk; this._gn = (this._gn || 0) + 1; }
    return {
      an: this._gn % 2 ? 'anA' : 'anB', tramo: x.barras || ult ? '' : 'M' + X(i).toFixed(1) + ',200L' + pts.slice(i).join('L') + 'L600,200Z',
      rangos: x.rangos.map((r, j) => ({ t: r[0], pr: j === rg ? 'true' : 'false', ir: () => this.setState({ rg: j, i: null }) })),
      verG: vista === 'g', verT: vista === 't', esLinea: !x.barras, ticks,
      linea: x.barras ? '' : pts.join(' '), area: x.barras ? '' : 'M0,200L' + pts.join('L') + 'L600,200Z',
      barras: x.barras ? v.map((_, j) => (j === i ? '' : barra(j))).join('') : '', barraSel: x.barras ? barra(i) : '',
      px: (X(i) / 6).toFixed(2) + '%', py: (Y(v[i] / q) / 2).toFixed(2) + '%',
      sv: this.fv(v[i], x.k), sf: F(i), desde: ult ? 'Último dato' + (S.u === 'w' ? ' · un punto por semana' : '') : 'Desde entonces: ' + dif.t,
      x1: F(0), xm: F(Math.floor((n - 1) / 2)), x2: F(n - 1), n: n - 1, i, vt: F(i) + ': ' + this.fv(v[i], x.k),
      menos: () => fija(i - 1), mas: () => fija(i + 1), desliza: (e) => fija(Number(e.target.value)),
      mover: (e) => { const r = e.currentTarget.getBoundingClientRect(); const f = (e.clientX - r.left) / r.width; const j = Math.max(0, Math.min(n - 1, x.barras ? Math.floor(f * n) : Math.round(f * (n - 1)))); if (j !== i) this.setState({ i: j }); },
      alt: x.nom + ', de ' + F(0) + ' a ' + F(n - 1) + '. Mínimo: ' + this.fv(Math.min(...v), x.k) + '. Máximo: ' + this.fv(Math.max(...v), x.k) + '. Último: ' + this.fv(v[n - 1], x.k) + '.',
      pie: ('Pasá por el gráfico o mové la barra para ver otra fecha. ' + UN + (x.barras ? '' : ' El eje no empieza en cero.')).replace('  ', ' '),
      csv: () => this.bajarCSV(x, v.map((w, j) => [F(j), w])),
      tabla: v.map((w, j) => ({ f: F(j), v: this.fv(w, x.k), c: j ? this.cambio(w, v[j - 1], x).t : '—' })).reverse(),
    };
  }
  chico(x, valores) {
    const S = x.ser.w || x.ser.b; const v = valores || S.v.slice(x.ser.w ? -53 : -25); const n = v.length; let lo = Math.min(...v), hi = Math.max(...v); if (x.barras) { lo = Math.min(0, lo); hi = Math.max(0, hi); }
    const Y = (w) => 44 - ((w - lo) / ((hi - lo) || 1)) * 42;
    if (x.barras) { const a = 200 / n; const B = (w, j) => { const y0 = Y(0), y1 = Y(w), h = Math.max(1.2, Math.abs(y1 - y0)); return 'M' + (j * a + a * 0.12).toFixed(1) + ' ' + Math.min(y0, y1).toFixed(1) + 'h' + (a * 0.76).toFixed(1) + 'v' + h.toFixed(1) + 'h-' + (a * 0.76).toFixed(1) + 'Z'; }; const p = v.map(B); return { b: p.slice(0, -1).join(''), u: p[n - 1], a: '', l: '' }; }
    const p = v.map((w, j) => ((j / (n - 1)) * 200).toFixed(1) + ',' + Y(w).toFixed(1)); return { b: '', u: '', a: 'M0,46L' + p.join('L') + 'L200,46Z', l: p.join(' ') };
  }
  anual(x) { const c = x.comps[x.comps.length - 1]; return { t: c.txt, col: 'var(--' + c.tono + ')' }; }
  ficha(x) {
    const e = (c) => c.etq.split(' ('); const G = window.EconoGlosario || {}; const gk = Object.keys(ID_NUEVO).find((k) => ID_NUEVO[k] === x.id && G[k] && !GLOSA_NO.includes(k)) || (GLOSA_NO.includes(x.id) ? '' : x.id); const g = G[gk];
    return { ...x, cons: x.cons || this._i.consultado, hayComo: !!g, como: g ? g.c : '', ojo: g && g.o ? g.o : '', gc: x.val.length > 8 ? 'cif gran lar' : 'cif gran', uniT: x.uni ? ', ' + x.uni : '', tit: x.resp.split(/(?<=\.) /)[0].replace(/\.$/, ''), hayLect: !!x.lect, pos: x.pos + '%', dona: x.pos >= 97 ? 'Está en el máximo del año.' : x.pos <= 3 ? 'Está en el mínimo del año.' : 'El punto blanco marca dónde está hoy entre esos dos valores.',
      cs: x.comps.map((c) => ({ e1: e(c)[0], e2: (e(c)[1] || '').replace(')', ''), val: c.val, col: 'var(--' + c.tono + ')', t: c.txt.replace('= ', '') + (c.pal && c.pal !== 'neutral' ? ', ' + c.pal : '') })) };
  }
  renderVals() {
    const s = this.state || {}; const I = this._i, XX = this._x;
    const pant = s.pantalla || 'inicio';
    const oscuro = document.documentElement.className === 'oscuro';
    const q = this.norm(s.q || '').trim(); const nomT = {}; I.temas.forEach((t) => { nomT[t.id] = t.nom; });
    const casa = (x, z) => this.norm(x.nom + ' ' + x.corto + ' ' + nomT[x.tema] + ' ' + x.que).includes(z);
    const hall = q ? I.inds.filter((x) => casa(x, q)).sort((a, b) => (this.norm(b.nom).includes(q) ? 1 : 0) - (this.norm(a.nom).includes(q) ? 1 : 0)) : ['oficial', 'infM', 'desoc', 'sueldo', 'reservas', 'deuda'].map((k) => XX[k]);
    const cur = (p) => (pant === p ? 'page' : 'false'); const col = (t) => 'var(--' + t + ')';
    const base = {
      etqTema: oscuro ? 'Cambiar a tema claro' : 'Cambiar a tema oscuro', otroTema: oscuro ? 'Claro' : 'Oscuro', alternarTema: () => { const t = oscuro ? 'light' : 'dark'; try { localStorage.setItem(KEY_TEMA, t); } catch (e) { /* sin storage */ } document.documentElement.className = oscuro ? 'claro' : 'oscuro'; this.setState({}); },
      consultado: I.consultado, viejo: this._t - Date.parse(I.generado) > 26 * 3600000 ? 'Hace más de un día que no se actualizan los datos: puede haber más nuevos.' : '', total: I.inds.length, esIni: pant === 'inicio', esInd: pant === 'indicadores', esFue: pant === 'fuentes', esAna: pant === 'analisis', esNot: pant === 'noticias', nA: cur('analisis'), nO: cur('noticias'), nI: cur('inicio'), nN: cur('indicadores'), nF: cur('fuentes'),
      irIni: this.ir('inicio', { i: null, rg: null }), irInd: this.ir('indicadores', { ver: 'todos', i: null, rg: null }), irFue: this.ir('fuentes'), irAna: this.ir('analisis'), irNot: this.ir('noticias'), irReg: this.ir('inicio', { i: null, rg: null }, 'region'),
      cin: { cls: s.quieta ? 'cin par' : 'cin', pr: s.quieta ? 'true' : 'false', bot: s.quieta ? 'Seguir' : 'Pausar', alt: () => this.setState({ quieta: !s.quieta }),
        xs: CINTA.filter(([id]) => XX[id]).map(([id, n]) => { const m = XX[id].mov.hoy || { txt: '', tono: 'neutro' }; return { n, v: XX[id].val, t: m.txt.replace('= sin cambios', '='), col: col(m.tono), ir: this.abre(id) }; }), ac: I.acc.filter((a) => EMPRESA[a[0]]).sort((a, b) => b[3] - a[3]).slice(0, 10).map((a) => ({ n: EMPRESA[a[0]], v: '$\u00a0' + this.num(a[1], a[1] < 1000 ? 2 : 0), ...this.dia(a[2]), ir: this.abre('riesgo') })) },
      busca: !!s.busca, abrirBusca: () => { this.setState({ busca: true, q: '' }); this.foco('q'); }, cerrarBusca: () => { this.setState({ busca: false }); this.foco('b-abrir'); },
      teclaBusca: (e) => { if (e.key === 'Escape') { this.setState({ busca: false }); this.foco('b-abrir'); } }, q: s.q || '', escribeQ: (e) => this.setState({ q: e.target.value }),
      hallados: hall.slice(0, 7).map((x) => ({ nom: x.nom, det: nomT[x.tema], val: x.val, per: x.pc, ir: this.abre(x.id) })),
      qTit: !q ? 'Para empezar' : hall.length ? (hall.length === 1 ? '1 resultado' : hall.length + ' resultados') + (hall.length > 7 ? ', se muestran 7' : '') : 'Ningún dato coincide. Probá con «sueldo», «dólar» o «deuda».',
      aIG: () => this.setState({ fmt: 'g' }), aIT: () => this.setState({ fmt: 't' }),
    };
    return { ...base, ...(pant === 'inicio' ? this.inicio(s, I, XX) : pant === 'fuentes' ? this.fuentes(I) : pant === 'analisis' ? this.analisis(s) : pant === 'noticias' ? this.noticias(s) : this.indicadores(s, I, XX)) };
  }
  dia(c) { const z = this.num(c, 1); const cero = /^[^1-9]*$/.test(z); return { t: cero ? '=' : (c > 0 ? '▲ ' : '▼ ') + z + '%', col: cero ? 'var(--neutro)' : c > 0 ? 'var(--bien)' : 'var(--mal)' }; }
  flujo(s, I) {
    const F = I.flujo, M = F.meses, n = M.length; const k = s.fm === undefined || s.fm === null ? n - 1 : s.fm; const [mes, v, tot] = M[k];
    let ac = 0; const ps = v.map((w) => { const a = ac; ac += w; return [a, ac]; }); const ex = ps.flat().concat([0, tot]); const lo = Math.min(...ex), hi = Math.max(...ex); const P = (w) => ((w - lo) / (hi - lo)) * 100;
    const g = Math.max(...M.map((m) => Math.max(0, m[2]))), b = Math.min(...M.map((m) => Math.min(0, m[2]))); const H = (w) => (w / (g - b)) * 100; const cero = H(g);
    const sg = (w) => (w > 0 ? '+' : w < 0 ? '−' : '') + this.num(w, 0); const fija = (j) => this.setState({ fm: Math.max(0, Math.min(n - 1, j)) });
    const fila = (nom, d, a, c, w, col) => ({ n: nom, d, l: Math.min(P(a), P(c)).toFixed(2) + '%', w: Math.max(0.4, Math.abs(P(c) - P(a))).toFixed(2) + '%', v: sg(w), col });
    const m1 = mes.split(' ')[0];
    return { mes, tit: tot < 0 ? 'En ' + m1 + ' se fueron US$\u00a0' + this.num(tot, 0) + ' millones más de los que entraron' : 'En ' + m1 + ' entraron US$\u00a0' + this.num(tot, 0) + ' millones más de los que se fueron',
      txt: 'El comercio ' + (v[0] > 0 ? 'dejó' : 'se llevó') + ' ' + this.num(v[0], 0) + ' millones, y la compra de dólares para ahorrar ' + (v[3] < 0 ? 'se llevó' : 'dejó') + ' ' + this.num(v[3], 0) + '. El resultado es lo que suman o pierden las reservas por estas operaciones.',
      cero: P(0).toFixed(2) + '%', fs: ps.map(([a, c], j) => fila(F.pasos[j][0], F.pasos[j][1], a, c, v[j], v[j] >= 0 ? 'var(--serie)' : 'var(--propio)')).concat([fila('Efecto en las reservas', 'La suma de todo lo anterior', 0, tot, tot, tot >= 0 ? 'var(--bien)' : 'var(--mal)')]),
      meses: M.map((m, j) => ({ lab: m[0] + ': ' + sg(m[2]) + ' millones de dólares', pr: j === k ? 'true' : 'false', ir: () => fija(j), t: (m[2] >= 0 ? cero - H(m[2]) : cero).toFixed(1) + '%', h: Math.max(1.5, Math.abs(H(m[2]))).toFixed(1) + '%', col: m[2] >= 0 ? 'var(--bien)' : 'var(--mal)' })),
      m0: M[0][0], m1: M[n - 1][0], menos: () => fija(k - 1), mas: () => fija(k + 1) };
  }
  // noticia del día: la elige scripts/build_diaria.py; acá solo se muestra, con el gráfico cortado en la fecha de su dato
  hoy(s, XX) {
    const N = this._dia; if (!N || !N.length) return null;
    const k = Math.min(s.nd || 0, N.length - 1), z = N[k], x = XX[z.id], S = x.ser.d || x.ser.b;
    const u = S.u; let v = S.v.slice(), at = 0; const D = (f) => Date.parse(f), ME = (f) => Number(f.slice(0, 4)) * 12 + Number(f.slice(5, 7));
    at = u === "d" ? Math.round((D(S.fin) - D(z.dato)) / 86400000) : Math.round((ME(S.fin) - ME(z.dato)) / { m: 1, q: 3, s: 6 }[u]);
    if (at > 0 && at < v.length - 8) v = v.slice(0, v.length - at); else at = 0;
    v = v.slice(u === "d" ? -61 : -25); const F = (f) => { const d = new Date(D(f)); return ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"][d.getUTCDay()] + " " + d.getUTCDate() + " de " + MESL[d.getUTCMonth()]; };
    const esHoy = z.fecha === bsas(this._t).slice(0, 10), ab = !!s.nab; const va = (j) => () => this.setState({ nd: Math.max(0, Math.min(N.length - 1, j)) });
    return { fam: FAM[x.tema], que: { "Dato nuevo": "Dato nuevo", "Operación": "Operación del día", "Movimiento": "Movimiento del día" }[z.tipo] || "Último dato publicado", fecha: (esHoy ? "Hoy, " : "") + F(z.fecha), tit: z.tit, txt: z.txt, nom: x.corto + ", " + z.per, val: z.val, ...this.chico(x, v), x1: this.fecha(S.fin, u, at + v.length - 1), x2: this.fecha(S.fin, u, at), ir: this.abre(z.id), lab: "Ver " + x.nom + " en detalle. " + z.val + ", " + z.per,
      fu: "Fuente: " + z.fuente + ".", uno: z.medios[0] && /^https:/.test(z.medios[0].u) ? { t: z.medios[0].t, m: z.medios[0].m, u: z.medios[0].u } : null, ab: ab ? "true" : "false", abierta: ab, abT: ab ? "Ver menos" : "Cómo leerlo", abre: () => this.setState({ nab: !ab }), lee: z.lee || x.lect || x.que,
      cs: z.comps.map((c) => ({ etq: c.etq, val: c.val, t: c.txt.replace("= ", "") + (c.pal && c.pal !== "neutral" ? ", " + c.pal : ""), col: "var(--" + c.tono + ")" })), hayMed: z.medios.length > 0, med: z.medios.filter((m) => /^https:/.test(m.u)).map((m) => ({ t: m.t, u: m.u, m: m.m, f: diaMes(bsas(D(m.f))) })),
      varias: N.length > 1, menos: va(k + 1), mas: va(k - 1), noMenos: k >= N.length - 1 ? "true" : "false", noMas: k ? "false" : "true" };
  }
  inicio(s, I, XX) {
    const R = I.region, C = I.preguntas;
    const hi = s.hi || (this._dia && this._dia[0] && this._dia[0].id === 'infM' ? 'oficial' : 'infM'), x = XX[hi]; // si la noticia de hoy es la inflación, el gráfico grande abre con otro dato
    const f = this.ficha(x); const rk = s.reg || 'ia'; const mx = Math.max(...R.paises.map((p) => p[rk]));
    const L = ['infM', 'infIA', 'oficial', 'emae', 'desoc', 'reservas', 'badlar', 'riesgo', 'camRes', 'deuda']; const FU = { oficial: 'DolarAPI', reservas: 'BCRA', badlar: 'BCRA', riesgo: 'ArgentinaDatos', camRes: 'BCRA', deuda: 'Finanzas y BCRA' };
    const k = s.clave || 0;
    return { x: f, gr: this.grafico(x, s), fl: this.flujo(s, I), hoy: this.hoy(s, XX),
      fam: FAM[x.tema], foco: { nom: x.nom.charAt(0).toLowerCase() + x.nom.slice(1), ir: this.abre(x.id), tit: x.titIni || f.tit, sub: x.subIni || x.que },
      lista: L.map((id) => { const y = XX[id]; const c = y.comps[y.comps.length - 1]; return { ...this.chico(y), fam: FAM[y.tema], nom: { emae: 'Actividad económica', reservas: 'Reservas brutas', oficial: 'Dólar oficial', camRes: 'Dólares: entran menos salen' }[id] || y.nom, val: y.valIni || y.val, per: y.perIni || y.pc, fu: FU[id] || 'INDEC', t: c.txt + (c.pal && c.pal !== 'neutral' ? ', ' + c.pal : ''), col: 'var(--' + c.tono + ')', pr: id === x.id ? 'true' : 'false', ir: () => this.setState({ hi: id, i: null, rg: null, fmt: 'g' }) }; }),
      reg: { tit: rk === 'ia' ? R.titIa : R.titM, fu: R.fuente, pA: rk === 'ia' ? 'true' : 'false', pM: rk === 'm' ? 'true' : 'false', aA: () => this.setState({ reg: 'ia' }), aM: () => this.setState({ reg: 'm' }), base: rk === 'ia' ? R.baseIa : R.baseM,
        fs: R.paises.map((p, j) => ({ n: p.n, t: rk === 'ia' ? p.tIa : p.tM, w: Math.max(1, (p[rk] / mx) * 100).toFixed(1) + '%', col: j ? 'var(--barra)' : 'var(--serie)', fw: j ? '500' : '700' })) },
      claves: C.map(([p], j) => ({ p, pr: j === k ? 'true' : 'false', ir: () => this.setState({ clave: j }) })), resp: C[k][1] };
  }
  indicadores(s, I, XX) {
    const ver = s.ver || 'todos'; const x = XX[s.ind] || XX.oficial; const tm = I.temas.find((t) => t.id === x.tema); const de = (id) => I.inds.filter((k) => k.tema === id); const si = (b) => (b ? 'true' : 'false');
    const CT = { trabajo: 'Trabajo y sueldos', mercados: 'Riesgo y bolsa', comercio: 'Sector externo', estado: 'Estado y deuda' };
    const DE = { dolar: 'Seis cotizaciones, el mayorista y las brechas', precios: 'Inflación, los 12 rubros, canastas y UVA', actividad: 'Producción, consumo y cómo se paga en el súper', trabajo: 'Empleo, informalidad, sueldos y pobreza', tasas: 'Lo que pagan y lo que cobran los bancos', bcra: 'Reservas, pesos, depósitos y préstamos', estado: 'Resultado, ingresos, gastos y deuda', comercio: 'Comercio, dólares que entran y salen, balance de pagos', mercados: 'Riesgo país, acciones y bonos' };
    const out = {
      secs1: [{ t: 'Todos', fam: '', pr: si(ver === 'todos'), ir: this.ir('indicadores', { ver: 'todos' }) }].concat(I.temas.map((t) => ({ t: CT[t.id] || t.nom, fam: FAM[t.id], pr: si(ver === 'tema' && t.id === tm.id), ir: this.abre(de(t.id)[0].id) }))),
      secs2: [['mov', 'Qué se movió'], ['man', 'Mandatos'], ['tab', 'Tabla']].map(([k, t]) => ({ t, pr: si(ver === k), ir: this.ir('indicadores', { ver: k }) })),
      fam: ver === 'tema' ? FAM[tm.id] : '', vTodos: ver === 'todos', vTema: ver === 'tema', vMov: ver === 'mov', vMan: ver === 'man', vTab: ver === 'tab',
    };
    const plega = (k, n) => { const ab = !!s[k]; return { ab: si(ab), abierto: ab, fle: ab ? 'fle si' : 'fle', mas: ab ? 'Cerrar' : 'Ver ' + n, abre: () => this.setState({ [k]: !ab }) }; };
    const todas = (ks) => { const ab = ks.every((k) => s[k]); return { t: ab ? 'Cerrar todo' : 'Abrir todo', ir: () => this.setState(Object.fromEntries(ks.map((k) => [k, !ab]))) }; };
    if (ver === 'todos') {
      const ren = (k) => { const a = this.anual(k); return { n: k.cl, v: k.val, col: a.col, t: a.t.replace('= sin cambios', '=').replace(/(US)?\$\s/, '').replace(' M', ''), ir: this.abre(k.id) }; };
      out.todos = I.temas.map((t) => { const xs = de(t.id), gs = []; xs.forEach((k) => { let g = gs.find((z) => z.n === k.g); if (!g) gs.push(g = { n: k.g, xs: [] }); g.xs.push(ren(k)); });
        return { nom: t.nom, fam: FAM[t.id], d: DE[t.id], ir: this.abre(xs[0].id), ver: 'Ver los gráficos de este tema', id: 'rub-' + t.id, k: { ...ren(xs[0]), ...this.chico(xs[0]) }, gs, ...plega('t_' + t.id, xs.length) }; });
      out.todosAb = todas(I.temas.map((t) => 't_' + t.id));
    }
    else if (ver === 'tema') {
      const gs = []; de(tm.id).forEach((k) => { let g = gs.find((z) => z.n === k.g); if (!g) gs.push(g = { n: k.g, xs: [] }); g.xs.push({ n: k.corto, v: k.val, p: k.pc, ...this.anual(k), ...this.chico(k), pr: si(k.id === x.id), ir: this.abre(k.id) }); });
      const DS = (I.desgloses || []).filter((d) => d.tema === tm.id); gs.forEach((g) => { g.cels = true; });
      DS.forEach((d) => { const g = gs.find((z) => z.n === d.g); if (!g) return; Object.assign(g, this.desglose(s, I, XX, d, x.id), { des: true, cels: false }); (d.junta || []).forEach((n) => { const h = gs.find((z) => z.n === n); if (h) h.cels = false; });
        if (d.tipo === 'precio') gs.splice(gs.indexOf(g) + 1, 0, { n: 'Por región', des: true, xs: [], ...this.desglose(s, I, XX, { g: d.g, tipo: 'precio', t: 'Por región', ids: [], filas: I.precios.regiones }, x.id), hayTabs: false }); });
      // los grupos sin desglose también se despliegan; si el tema tiene uno solo, queda a la vista
      const uno = gs.length < 2; gs.forEach((g) => { if (g.des || !g.cels) return; g.solo = uno; g.plg = !uno; if (uno) return; const m = g.xs.slice(0, 2).map((z) => z.n + ': ' + z.v.replace(/\.$/, '') + '.').join(' '), q = g.xs.length - 2; Object.assign(g, plega('o_' + g.n, g.xs.length), { t: g.n, f: m + (q > 0 ? ' Y ' + q + ' más.' : ''), mini: g.xs.slice(0, 4).map((z) => ({ b: z.b, u: z.u, a: z.a, l: z.l })), id: 'des-' + this.norm(g.n).replace(/[^a-z]+/g, '-') }); });
      if (tm.id === 'precios') gs.push(...gs.splice(gs.findIndex((g) => g.n === 'Canastas y ajustes'), 1)); // las canastas, después de los rubros
      const kk = gs.filter((g) => g.des || g.plg).map((g) => 'o_' + g.t);
      Object.assign(out, { x: this.ficha(x), gr: this.grafico(x, s), esEstado: tm.id === 'estado', esSector: tm.id === 'comercio', esBolsa: tm.id === 'mercados',
        t: { tit: 'Todo sobre ' + { dolar: 'el dólar', precios: 'los precios', actividad: 'la actividad', trabajo: 'trabajo y sueldos', tasas: 'las tasas', bcra: 'el Banco Central', estado: 'el Estado y su deuda', comercio: 'el sector externo', mercados: 'riesgo y bolsa' }[tm.id], grs: gs, hayAb: kk.length > 0, ab: todas(kk), ayu: kk.length ? 'Tocá la flechita para desplegar cada parte, y un dato para verlo en grande.' : 'Tocá uno para verlo en grande.', hayGr: de(tm.id).length > 1 || !!DS.length, ...(() => { const g = gs.find((z) => z.n === x.g).xs; const j = g.findIndex((z) => z.pr === 'true'); const a = Math.max(0, Math.min(j - 3, g.length - 7)); return { cor: g.slice(a, a + 7), hayCor: g.length > 1, corT: x.g }; })(), hayMas: tm.mas.length > 0, mas: tm.mas.map((m) => ({ t: m.t, nota: m.nota, fu: m.fu, fs: m.filas.map((f) => ({ n: f.n, t: f.t, w: f.w + '%', col: f.c === 'c' ? 'var(--serie)' : 'var(--' + f.c + ')' })) })) } });
      if (tm.id === 'comercio') out.fl = this.flujo(s, I);
      if (tm.id === 'estado') out.de = this.deuda(s, I);
      if (tm.id === 'mercados') out.bo = this.bolsa(s, I);
    } else if (ver === 'mov') {
      const p = s.per || 'mes', fi = s.mf || 'todo'; const xs = I.inds.filter((k) => k.mov[p]); const cu = (t) => xs.filter((k) => k.mov[p].tono === t).length; const L = { bien: 'b', mal: 'm', neutro: 'n' }; const falta = I.inds.length - xs.length;
      const NP = { hoy: 'contra el dato anterior', sem: 'contra una semana antes', mes: 'contra un mes antes', anio: 'contra un año antes' }[p];
      out.mov = { titulo: { hoy: 'Qué se movió desde el dato anterior', sem: 'Qué se movió en la última semana', mes: 'Qué se movió en el último mes', anio: 'Qué se movió en el último año' }[p],
        resumen: cu('bien') + ' mejoraron, ' + cu('mal') + ' empeoraron y ' + cu('neutro') + ' no cambiaron o dependen de quién seas.' + (falta ? ' Faltan ' + falta + ' que no se publican con esa frecuencia.' : ''),
        pers: [['hoy', 'Último dato'], ['sem', 'Semana'], ['mes', 'Mes'], ['anio', 'Año']].map(([k, t]) => ({ t, pr: si(p === k), ir: () => this.setState({ per: k }) })),
        fil: [['todo', 'Todo'], ['bien', 'Mejoró'], ['mal', 'Empeoró'], ['neutro', 'Depende']].map(([k, t]) => ({ t, pr: si(fi === k), ir: () => this.setState({ mf: k }) })),
        grupos: I.temas.map((t) => ({ nom: t.nom, xs: xs.filter((k) => k.tema === t.id && (fi === 'todo' || k.mov[p].tono === fi)).map((k) => { const m = k.mov[p]; return { corto: k.cl, txt: m.txt.replace('= ', ''), bg: 'var(--' + L[m.tono] + m.n + ')', lab: k.nom + ': ' + m.txt.replace('▲', 'subió').replace('▼', 'bajó').replace('= ', '') + ' ' + NP + (m.pal ? ', ' + m.pal : '') + '. Ver detalle', ir: this.abre(k.id) }; }) })).filter((g) => g.xs.length) };
    } else if (ver === 'man') {
      const M = I.mandatos; const m = M.inds.find((k) => k.id === s.man) || M.inds[0]; const vs = m.v.filter((v) => v !== null); const lo = Math.min(0, ...vs), hi = Math.max(0, ...vs); const P = (v) => ((v - lo) / (hi - lo)) * 100;
      out.man = { fam: { inf: 'f2', dol: 'f4', rie: 'f3', res: 'f3' }[m.id] || 'f1', t: m.t, nota: m.nota, fu: m.fu, cero: P(0).toFixed(2) + '%', ops: M.inds.map((k) => ({ t: k.c, pr: si(k.id === m.id), ir: () => this.setState({ man: k.id }) })),
        fs: M.gob.map(([n, a], j) => { const v = m.v[j]; return v === null ? { n, a, l: '0%', w: '0%', v: 'Sin dato', d: m.d[j] } : { n, a, l: Math.min(P(0), P(v)).toFixed(2) + '%', w: Math.max(0.4, Math.abs(P(v) - P(0))).toFixed(2) + '%', v: m.s[j], d: m.d[j] }; }) };
    } else {
      const f = this.norm(s.f || '').trim(), te = s.ft || 'todos'; const nom = {}; I.temas.forEach((t) => { nom[t.id] = t.nom; });
      const fs = I.inds.filter((k) => (te === 'todos' || k.tema === te) && (!f || this.norm(k.nom + ' ' + k.corto + ' ' + nom[k.tema]).includes(f)));
      out.tab = { q: s.f || '', escribe: (e) => this.setState({ f: e.target.value }), limpia: () => this.setState({ f: '', ft: 'todos' }), hay: fs.length > 0, nada: fs.length === 0, cuenta: fs.length === I.inds.length ? I.inds.length + ' datos de ' + I.temas.length + ' temas. Tocá uno para ver su gráfico, su fuente y qué mide.' : 'Se muestran ' + fs.length + ' de ' + I.inds.length + '.',
        ops: [['todos', 'Todos']].concat(I.temas.map((t) => [t.id, t.nom])).map(([k, t]) => ({ t, pr: si(te === k), ir: () => this.setState({ ft: k }) })),
        fs: fs.map((k) => { const a = k.comps[0], b = k.comps[k.comps.length - 1]; return { nom: k.nom, pc: k.pc, val: k.val, t1: a.txt, c1: 'var(--' + a.tono + ')', t2: b.txt, c2: 'var(--' + b.tono + ')', mn: k.mn, mx: k.mx, ir: this.abre(k.id) }; }) };
    }
    return out;
  }
  deuda(s, I) {
    const X = I.deudaX, so = s.deu === 't'; const BG = ['var(--propio)', 'var(--c1)', 'var(--c4)', 'var(--c3)'], CO = ['#0A0F20', 'var(--sobre)', '#0A0F20', '#FFFFFF']; const mil = (v) => this.num(v / 1000, 1) + ' mil M'; const k = s.dp === undefined || s.dp === null || (so && s.dp === 0) ? -1 : s.dp;
    const ps = X.partes.map(([n, v, d], j) => ({ n, v, d, j })).filter((p) => !so || p.j); const T = so ? X.ter : X.tot; const H = X.hist, hk = s.dh === undefined || s.dh === null ? H.length - 1 : s.dh; const mx = Math.max(...H.map((h) => (so ? h[2] : h[1]))); const h = H[hk]; const pc = (v) => this.num(v, 1) + '%';
    const sel = X.partes[k];
    return { intro: X.intro, fecha: X.fecha, h0: H[0][0], h1: H[H.length - 1][0].toLowerCase(), pT: so ? 'false' : 'true', pS: so ? 'true' : 'false', aT: () => this.setState({ deu: 'a', dp: null }), aS: () => this.setState({ deu: 't', dp: null }), val: this.num(T / 1000, 0) + ' mil', uni: 'millones de dólares, el ' + pc(X.pbi[so ? 1 : 0]) + ' de lo que produce el país en un año',
      txt: sel ? sel[0] + ': US$ ' + this.num(sel[1], 0) + ' millones, ' + this.num((sel[1] / T) * 100, 0) + ' de cada 100. ' + sel[2] : so ? 'Es lo que el Tesoro y el Banco Central les deben a personas, empresas, bancos, fondos y organismos internacionales. Es la que hay que pagar o renovar con alguien de afuera del Estado.' : 'Suma todo lo que emitieron el Tesoro y el Banco Central, incluido lo que está en manos de otros organismos públicos.',
      ps: ps.map((p) => ({ c: p.v / T > 0.25 ? ['Estado', 'Privados', 'Organismos'][p.j] : '', lab: p.n + ': US$ ' + this.num(p.v, 0) + ' millones', pr: k === p.j ? 'true' : 'false', ir: () => this.setState({ dp: k === p.j ? null : p.j }), w: ((p.v / T) * 100).toFixed(2) + '%', bg: BG[p.j], co: CO[p.j] })),
      ls: X.partes.map(([n, v, d], j) => ({ n, v: so && !j ? 'no se cuenta' : 'US$ ' + mil(v), d, bg: BG[j], op: so && !j ? '0.6' : '1' })),
      ha: h[0], ht: so ? pc(h[2]) + ' del PBI con terceros.' : pc(h[1]) + ' del PBI en total; ' + pc(h[2]) + ' con terceros y ' + pc(h[1] - h[2]) + ' dentro del Estado.',
      hs: H.map((a, j) => ({ lab: a[0] + ': ' + pc(a[1]) + ' en total, ' + pc(a[2]) + ' con terceros', pr: j === hk ? 'true' : 'false', ir: () => this.setState({ dh: j }), h1: so ? '0%' : (((a[1] - a[2]) / mx) * 100).toFixed(1) + '%', h2: ((a[2] / mx) * 100).toFixed(1) + '%' })) };
  }
  // desglose: las partes de un total (o los rubros de un índice) en una sola lista ordenada, que reemplaza a las tarjetas del grupo
  _parte(f, D) { return f.x ? f.x.part : (D.resto.find((r) => f.lab.startsWith(r.n + ":")) || {}).part || 0; }
  desglose(s, I, XX, D, sel) {
    const alt = s["m_" + D.g] === "b", xs = D.ids.map((i) => XX[i]).filter(Boolean); const pc = (v, sg) => (v < 0 && /[1-9]/.test(this.num(v, 1)) ? "−" : sg && /[1-9]/.test(this.num(v, 1)) ? "+" : "") + this.num(v, 1) + "%"; const ult = (x) => { const S = x.ser.b || x.ser.d; return S.v[S.v.length - 1]; };
    const infl = D.px ? (v) => (/^[^1-9]*$/.test(this.num(v, 1)) ? "Igual que hace un año" : (v > 0 ? "Subió " : "Bajó ") + this.num(v, 1) + "%") + ", sin contar los aumentos" : (v) => (/^[^1-9]*$/.test(this.num(v, 1)) ? "Empató con la inflación" : v > 0 ? "Le ganó " + this.num(v, 1) + "% a la inflación" : "Perdió " + this.num(v, 1) + "% contra la inflación"); const T = D.tipo, P = I.precios;
    let o = { t: D.t, nota: D.nota || "", c0: "", c2: "", ref: "cero", cero: "0%", f: D.f1 || "" }, fs, vmin = 0, marca = 0;
    if (T === "precio") {
      const pr = P.prom[alt ? 1 : 0]; const dos = D.filas ? D.filas.map((r) => ({ n: r[0], a: r[1], b: r[2] })) : xs.map((x) => ({ x, n: x.corto, d: x.que.split(/[.:]/)[0], a: ult(x), ta: x.val, b: x.ia }));
      fs = dos.map((r) => { const v = alt ? r.b : r.a; const c = v > pr + 0.05 ? "mal" : v < pr - 0.05 ? "bien" : "neutro"; return { ...r, v, v1: alt ? pc(r.b) : r.ta || pc(r.a), v2: alt ? r.ta || pc(r.a) : pc(r.b), bg: "var(--" + c + ")", col: "var(--" + c + ")", lab: r.n + ": " + (r.ta || pc(r.a)) + " en el mes, " + pc(r.b) + " en 12 meses" }; });
      marca = pr; Object.assign(o, { ref: "prom", c1: alt ? "En 12 meses" : "En el mes", c2: alt ? "En el mes" : "En 12 meses", c3: D.filas ? "" : "2 años", tabs: ["En el mes", "En 12 meses"] });
      const m = fs.slice().sort((a, b) => b.v - a.v); const q = (r) => r.n.charAt(0).toLowerCase() + r.n.slice(1), Q = (r) => (D.filas ? r.n : q(r)); o.f = "Lo que más subió fue " + Q(m[0]) + ", " + m[0].v1 + ". Lo que menos, " + Q(m[m.length - 1]) + ", " + m[m.length - 1].v1 + ".";
      if (D.filas) o.f = "Donde más subió fue en " + m[0].n + ", " + m[0].v1 + ". Donde menos, en " + m[m.length - 1].n + ", " + m[m.length - 1].v1 + ".";
      o.nota = "La línea marca el promedio, " + pc(pr) + ". Rojo: subió más. Verde: subió menos. INDEC, IPC de " + P.mes + " de " + P.anio + ".";
    } else if (T === "parte") {
      const G = (r, x) => { const v = alt ? r.real : r.part; return { x, n: r.n, d: [r.d, alt ? pc(r.part) + " del total" : infl(r.real)].filter(Boolean).join(". "), v, v1: pc(v, alt), v2: r.v, bg: alt && v < 0 ? "var(--propio)" : x ? "var(--serie)" : "var(--barra)", col: "var(--tinta)", lab: r.n + ": " + r.v + ", " + pc(r.part) + " del total. En un año, " + infl(r.real).toLowerCase() }; };
      fs = xs.map((x) => G({ n: x.corto, v: x.val, part: x.part, real: x.real }, x)).concat(D.resto.map((r) => G(r, null)));
      Object.assign(o, { c1: alt ? (D.px ? "Sin los aumentos" : "Descontada la inflación") : "Del total", c2: "Monto", c3: XX[D.ids[0]].ser.w ? "1 año" : "2 años", tabs: ["Cuánto pesa", "Cuánto cambió"], f: alt ? D.f2 : D.f1 });
    } else {
      fs = xs.map((x) => { const v = ult(x), c = x.comps[x.comps.length - 1], sg = T === "signo"; const lado = { "Lo que pagan por depósitos": "Lo que pagan", "Lo que cobran los bancos": "Lo que cobran", "Entre bancos": "Entre ellos" }[x.g]; const n = x.id === "sueldo" ? "Promedio en blanco" : x.corto; const co = sg ? "var(--" + (/^[^1-9]*$/.test(this.num(v, 1)) ? "neutro" : v > 0 ? "bien" : "mal") + ")" : "";
        return { x, n, d: sg ? "" : lado, v, v1: (sg && v > 0 && /[1-9]/.test(x.val) ? "+" : "") + x.val, v2: sg ? c.val : c.txt, bg: sg ? co : lado === "Lo que pagan" ? "var(--c1)" : lado === "Lo que cobran" ? "var(--c2)" : "var(--propio)", col: sg ? co : "var(--tinta)", lab: n + ": " + x.val + ". Un año antes, " + c.val }; });
      Object.assign(o, T === "signo" ? { c1: "En 12 meses", c2: "Un año antes", c3: "2 años" } : { c1: "Tasa anual", c2: "Contra un año antes", c3: "1 año" });
      if (T === "signo") { const g = fs.filter((f) => f.v > 0.04).map((f) => ({ sueldo: "promedio en blanco", salPriv: "privado en blanco", salPub: "público", salInf: "informal" })[f.x.id]); o.f = !g.length ? "Ningún sueldo les ganó a los precios en el último año." : g.length === fs.length ? "Todos los sueldos les ganaron a los precios en el último año." : g.length === 1 ? "Solo el sueldo " + g[0] + " le ganó a los precios en el último año." : "Les ganaron a los precios los sueldos " + g.slice(0, -1).join(", ") + " y " + g[g.length - 1] + ". Los demás perdieron."; }
    }
    const vs = fs.map((f) => f.v).concat((D.grupos || []).filter((g) => g.part).map((g) => (alt ? g.real : g.part))), lo = Math.min(0, marca, ...vs), hi = Math.max(0, marca, ...vs), W = (v) => ((v - lo) / ((hi - lo) || 1)) * 100;
    o.cero = W(marca).toFixed(2) + "%"; const alFinal = (f) => T === "parte" && !alt && !f.x && !f.hs && /demás|Otros/.test(f.n) ? 1 : 0; // «todo lo demás» va al final
    const orden = (z) => z.slice().sort((a, b) => alFinal(a) - alFinal(b) || b.v - a.v);
    const fila = (f) => { const g = f.x ? this.chico(f.x) : { b: "", u: "", l: "" }; return { n: f.n, d: f.d || "", v1: f.v1, v2: f.v2, bg: f.bg, sc: T === "parte" ? f.bg : "var(--serie)", col: f.col, lab: f.lab, l: Math.min(W(0), W(f.v)).toFixed(2) + "%", w: Math.max(0.5, Math.abs(W(f.v) - W(0))).toFixed(2) + "%", b: g.b, u: g.u, p: g.l, ir: f.x ? this.abre(f.x.id) : null, fijo: !f.x, pr: f.x && f.x.id === sel ? "true" : "false" }; };
    const pide = (k, v) => () => this.setState({ [k]: v }), abierto = (k, def) => (s[k] === undefined ? def : s[k]);
    if (T === "parte") { // un grupo con varias partes se abre; uno con una sola es directamente ese dato
      const gs = orden(D.grupos.map((g) => { const c = "var(--c" + g.c + ")"; if (!g.part) return { ...fs.find((f) => (g.ids.length ? f.x && f.x.id === g.ids[0] : f.n === g.n)), n: g.n, k: g.k, bg: c };
        return { n: g.n, k: g.k, bg: c, v: alt ? g.real : g.part, v1: pc(alt ? g.real : g.part, alt), v2: g.v, col: "var(--tinta)", d: alt ? pc(g.part) + " del total" : infl(g.real), hs: orden(fs.filter((f) => f.x && g.ids.includes(f.x.id))).map((f) => ({ ...f, bg: c })) }; }).concat(fs.filter((f) => !f.x && !D.grupos.some((g) => g.n === f.n)).map((f) => ({ ...f, bg: "var(--propio)" }))));
      o.fs = gs.map((f) => { if (!f.hs) return fila(f); const k = "g_" + D.g + f.n, ab = abierto(k, f.hs.some((h) => h.x.id === sel)); return { ...fila(f), fijo: false, gru: true, ab: ab ? "true" : "false", mas: ab ? "Cerrar" : "Ver " + f.hs.length, fle: ab ? "fle si" : "fle", ir2: pide(k, !ab), hs: ab ? f.hs.map(fila) : [], hayHs: ab }; });
      const peso = (f) => (f.hs ? f.hs.reduce((z, h) => z + this._parte(h, D), 0) : this._parte(f, D)); const gris = (f) => (f.bg === "var(--propio)" ? 1 : 0);
      o.tira = gs.slice().sort((a, b) => gris(a) - gris(b) || peso(b) - peso(a)).map((f) => { const w = peso(f), k = f.k || ""; return { w: w.toFixed(2), bg: f.bg, co: /c[24]\)/.test(f.bg) ? "#0A0F20" : /c3/.test(f.bg) ? "#FFFFFF" : "var(--sobre)", k: w * 3.3 > k.length * 8 + 14 ? k : "" }; }); o.hayTira = true;
    } else {
      o.fs = orden(fs).map(fila); const base = T === "precio" ? W(marca) : W(0);
      o.cols = orden(fs).map((f) => { const y = W(f.v); return { t: (100 - Math.max(y, base)).toFixed(1) + "%", h: Math.max(3, Math.abs(y - base)).toFixed(1) + "%", bg: f.bg }; }); o.hayCols = true;
    }
    const kb = "o_" + D.t, ab = abierto(kb, false); Object.assign(o, { ab: ab ? "true" : "false", abre: pide(kb, !ab), abierto: ab, fle: ab ? "fle si" : "fle", mas: ab ? "Cerrar" : "Ver " + o.fs.length, id: "des-" + this.norm(D.t).replace(/[^a-z]+/g, "-") });
    const tb = o.tabs || []; o.tabs = tb.map((t, j) => ({ t, pr: (j === 1) === alt ? "true" : "false", ir: () => this.setState({ ["m_" + D.g]: j ? "b" : "a" }) })); o.hayTabs = tb.length > 0;
    return o;
  }
  bolsa(s, I) {
    const bon = s.bq === 'b', o = s.bo || 'v', B = this._bonos; const si = (b) => (b ? 'true' : 'false'); const xs = bon ? (B && B.xs) || [] : I.acc; const h = bon ? B && B.h : I.accH;
    const op = xs.slice().sort((a, b) => b[3] - a[3]); const base = o === 'v' ? op : op.slice(0, 60).sort((a, b) => (o === 's' ? b[2] - a[2] : a[2] - b[2])); const n = s.bt ? base.length : 12;
    const pide = (k) => () => this.setState(k);
    return { tit: bon ? 'Bonos y letras, hoy' : 'Acciones argentinas, hoy', pA: si(!bon), pB: si(bon), aA: pide({ bq: 'a', bt: false }), aB: () => { this.traerBonos(); this.setState({ bq: 'b', bt: false }); }, oV: si(o === 'v'), oS: si(o === 's'), oB: si(o === 'b'), aV: pide({ bo: 'v' }), aSu: pide({ bo: 's' }), aBa: pide({ bo: 'b' }),
      hay: xs.length > 0, mas: base.length > 12, ver: pide({ bt: !s.bt }), verT: s.bt ? 'Ver menos' : 'Ver las ' + base.length,
      nota: xs.length ? (bon ? 'Precio cada 100 de valor nominal, en la moneda de cada especie. ' : 'Precio en pesos. ') + (o === 'v' ? '' : 'Entre las 60 más operadas. ') + 'Verde subió, rojo bajó en el día. data912, con demora' + (h ? '; consultado ' + h : '') + '. No es una recomendación de inversión.' : bon && !(B && B.falla) ? 'Cargando los precios…' : 'No pudimos traer los precios ahora. Probá de nuevo en unos minutos.',
      fs: base.slice(0, n).map((a) => { const d = this.dia(a[2]); return { n: (!bon && EMPRESA[a[0]]) || a[0], s: !bon && EMPRESA[a[0]] ? a[0] : '', p: (bon ? '' : '$\u00a0') + this.num(a[1], a[1] < 1000 ? 2 : 0), c: d.t, col: d.col, o: this.num(a[3] / 1e6, 0) }; }) };
  }

  /* ---------- análisis y noticias ---------- */

  // los borradores y las notas programadas solo se ven en la computadora local o con ?borradores
  notas() {
    const ver = (/^(localhost|127\.0\.0\.1)$/.test(location.hostname) || /borradores/.test(location.search)) && !/publico/.test(location.search); const hoy = bsas(Date.now()).slice(0, 10);
    return (window.EconoAnalisis || []).filter((a) => ver || (a.publicado && (!a.desde || a.desde <= hoy))).sort((a, b) => (a.fecha < b.fecha ? 1 : -1));
  }
  analisis(s) {
    const hoy = bsas(Date.now()).slice(0, 10); const F = (f) => Number(f.slice(8)) + ' de ' + MESL[Number(f.slice(5, 7)) - 1] + ' de ' + f.slice(0, 4);
    const cab = (a) => ({ tema: a.tema + (!a.publicado ? ' · borrador' : a.desde > hoy ? ' · se publica el ' + F(a.desde) : ''), fecha: F(a.fecha), min: a.minutos, tit: a.titulo, baj: a.bajada });
    const N = this.notas(), n = s.nota && N.find((a) => a.id === s.nota); if (!n) return { an: { lista: true, xs: N.map((a) => ({ ...cab(a), h: '#analisis/' + a.id })) } };
    const bs = n.bloques.map((b) => {
      if (b.t === 'h') return { h: b.x }; if (b.t === 'p') return { p: b.x.split('**').map((z, i) => (i % 2 ? { f: z } : { t: z })) }; if (b.t === 'aviso') return { av: b.x };
      if (b.t === 'datos') { const ids = [...new Set(b.ids.map((i) => ID_NUEVO[i] || i))].filter((i) => this._x[i]); return { h: b.titulo, nota: b.nota || '', ds: ids.map((i) => { const x = this._x[i], c = x.comps[x.comps.length - 1]; return { n: x.nom, p: x.pc, v: x.val, t: c.txt, col: 'var(--' + c.tono + ')', ir: this.abre(i) }; }) }; }
      if (b.t === 'quien') return { h: b.titulo, gs: b.grupos, matiz: b.matiz || '' }; if (b.t === 'mirar') return { h: 'Qué mirar', l: b.l }; if (b.t === 'fuentes') return { h: 'Fuentes', fs: b.l.filter((f) => /^https?:/.test(f.u)) }; return {};
    });
    return { an: { nota: true, n: { ...cab(n), bs } } };
  }
  noticias(s) {
    const n = this._noti, te = s.nt || 'todos', me = s.nm || 'todos'; const si = (b) => (b ? 'true' : 'false');
    if (!n || !n.items.length) return { no: { sub: n ? 'No pudimos traer los titulares. Probá de nuevo en unos minutos.' : 'Cargando los titulares…', temas: [], medios: [], xs: [], nota: '' } };
    const nom = {}; n.temas.forEach((t) => { nom[t.id] = t.label; }); const V = n.items.filter((x) => /^https?:/i.test(x.url || '')); const xs = V.filter((x) => (te === 'todos' || x.tema === te) && (me === 'todos' || x.medio === me)); const top = s.nn || 25;
    const hace = (f) => { const m = Math.max(0, Math.round((Date.now() - Date.parse(f)) / 60000)); return m < 60 ? 'hace ' + m + ' min' : m < 1440 ? 'hace ' + Math.round(m / 60) + ' h' : m < 2880 ? 'hace 1 día' : 'hace ' + Math.floor(m / 1440) + ' días'; };
    const op = (k, act, l) => l.map(([id, t]) => ({ t, pr: si(act === id), ir: () => this.setState({ [k]: id, nn: 25 }) }));
    return { no: { sub: xs.length === 1 ? '1 titular.' : xs.length + ' titulares de economía de los últimos días. Se abren en el sitio de cada medio.', temas: op('nt', te, [['todos', 'Todos los temas']].concat(n.temas.filter((t) => V.some((x) => x.tema === t.id)).map((t) => [t.id, t.label]))), medios: op('nm', me, [['todos', 'Todos los medios']].concat([...new Set(V.map((x) => x.medio))].map((m) => [m, m]))),
      xs: xs.slice(0, top).map((x) => ({ u: x.url, m: x.medio, h: hace(x.fecha), t: x.titulo, tema: nom[x.tema] || '' })), mas: xs.length > top, ver: () => this.setState({ nn: top + 25 }), nota: 'El tema se asigna por palabras del título. Actualizado ' + hace(n.actualizado) + '.' } };
  }

  /* ---------- fuentes ---------- */

  fuentes(I) {
    const L = (d) => I.inds.filter((x) => x.dirr === d).map((x) => x.nom).join(', ') + '.';
    return { crit: [['Mejor si sube', L(1), 'var(--bien)'], ['Mejor si baja', L(-1), 'var(--bien)'], ['Depende de quién seas', L(0), 'var(--neutro)']].map(([t, xs, col]) => ({ t, xs, col })),
      fues: [
        ['INDEC', 'https://www.indec.gob.ar', 'Precios, canastas, actividad, industria, consumo, trabajo, sueldos, pobreza y comercio exterior.'],
        ['Banco Central (BCRA)', 'https://www.bcra.gob.ar', 'Reservas, base monetaria, depósitos, préstamos, tasas, dólar mayorista y deuda propia del Central.'],
        ['BCRA, Indicadores cambiarios', 'https://www.bcra.gob.ar', 'Dólares que entran y salen por el mercado de cambios, mes a mes. Datos provisorios: el último mes cargado es ' + I.flujo.meses[I.flujo.meses.length - 1][0].replace(' ', ' de ') + '.'],
        ['Secretaría de Finanzas', 'https://www.argentina.gob.ar/economia/finanzas', 'Deuda del Tesoro: a quién le debe, cuándo vence y cuánto pesa sobre el PBI.'],
        ['datos.gob.ar', 'https://datos.gob.ar', 'Series de la Secretaría de Hacienda, ARCA, ANSES y el Consejo del Salario.'],
        ['DolarAPI', 'https://dolarapi.com', 'Cotizaciones del dólar durante el día. No es una fuente oficial.'],
        ['ArgentinaDatos', 'https://argentinadatos.com', 'Historia del dólar y riesgo país. No es una fuente oficial; el riesgo país lo calcula J.P. Morgan.'],
        ['data912', 'https://data912.com', 'Acciones y bonos, con demora. No es una fuente oficial.'],
        ['INE Uruguay', 'https://www.gub.uy/instituto-nacional-estadistica', 'Inflación de Uruguay. Se carga a mano: el último mes es el que dice la comparación.'],
        ['IBGE', 'https://www.ibge.gov.br', 'Inflación de Brasil (IPCA). Se carga a mano.'],
        ['INE Chile', 'https://www.ine.gob.cl', 'Inflación de Chile. Se carga a mano.'],
      ].map(([n, u, d]) => ({ n, u, d })) };
  }
}

/* ---------- arranque ---------- */

const app = new App();
history.scrollRestoration = "manual";

function falla() {
  const c = document.getElementById("carga"); if (!c) return;
  c.textContent = "No pudimos cargar los datos. Revisá tu conexión. ";
  const b = document.createElement("button"); b.type = "button"; b.className = "enl"; b.textContent = "Probar de nuevo"; b.onclick = () => { c.textContent = "Cargando los datos…"; arrancar(); }; c.appendChild(b);
}
// Si la página y los scripts quedaron de versiones distintas (caché del navegador), se limpia y se recarga una sola vez.
function recuperar(err) {
  console.error(err);
  try { if (sessionStorage.getItem("econochanta:recuperado")) return falla(); sessionStorage.setItem("econochanta:recuperado", "1"); } catch (e) { return falla(); }
  const limpiar = window.caches ? caches.keys().then((ks) => Promise.all(ks.map((k) => caches.delete(k)))) : Promise.resolve();
  Promise.all([limpiar, fetch("index.html", { cache: "reload" }).catch(() => {})]).then(() => location.reload());
}
function arrancar() {
  app.traer().then(() => {
    try { app.alNavegar(); } catch (e) { return recuperar(e); }
    window.addEventListener("hashchange", () => app.alNavegar());
    const toca = () => { if (!document.hidden && Date.now() - app._t >= CADA_MS) app.refrescar().catch(() => {}); };
    setInterval(toca, 30000); document.addEventListener("visibilitychange", toca);
    document.addEventListener("keydown", (e) => { if ((e.key === "k" && (e.ctrlKey || e.metaKey)) || (e.key === "/" && !/INPUT|TEXTAREA/.test(e.target.tagName))) { e.preventDefault(); app.setState({ busca: true, q: "" }); app.foco("q"); } });
  }, falla);
}
if (window.matchMedia) matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => { try { if (localStorage.getItem(KEY_TEMA)) return; } catch (x) { /* sin storage */ } document.documentElement.className = e.matches ? "oscuro" : "claro"; app.render(); });
document.querySelector(".salto").addEventListener("click", (e) => { e.preventDefault(); const m = document.getElementById("main"); if (m) { m.focus(); m.scrollIntoView(); } });
arrancar();
if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("sw.js", { updateViaCache: "none" }).catch(() => {}));
})();
