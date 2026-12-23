/*
 * Motor de plantillas de Econochanta: lee la plantilla de index.html y la pinta con los datos de app.js.
 * Al cambiar un dato solo toca en la página lo que cambió, así no se pierden el foco, el cursor ni el scroll.
 *
 *   {{a.b}}                          valor (siempre como texto, nunca como HTML)
 *   <template each="lista" as="x">   repite el contenido por cada elemento
 *   <template if="condicion">        muestra el contenido solo si se cumple
 *   on-click="{{fn}}"                evento (click, input, keydown, mousemove)
 */
(function () {
  "use strict";

  function leer(txt) { // "a {{b.c}} d" -> ["a ", ["b","c"], " d"]
    return txt.split(/\{\{\s*([\w.]+)\s*\}\}/).map(function (p, i) { return i % 2 ? p.split(".") : p; });
  }
  function valor(ruta, amb) {
    var v = amb;
    for (var i = 0; i < ruta.length && v !== undefined && v !== null; i++) v = v[ruta[i]];
    return v;
  }
  function unir(partes, amb) {
    if (partes.length === 1) return partes[0];
    var o = "";
    for (var i = 0; i < partes.length; i++) {
      if (i % 2 === 0) { o += partes[i]; continue; }
      var v = valor(partes[i], amb);
      o += v === undefined || v === null ? "" : v;
    }
    return o;
  }

  function compilar(nodo) {
    if (nodo.nodeType === 3) return { txt: leer(nodo.data) };
    if (nodo.nodeType !== 1) return null;
    var hijos = Array.prototype.map.call((nodo.localName === "template" && nodo.content || nodo).childNodes, compilar).filter(Boolean);
    if (nodo.localName === "template") {
      if (nodo.hasAttribute("each")) return { each: nodo.getAttribute("each").split("."), as: nodo.getAttribute("as"), hijos: hijos };
      return { si: nodo.getAttribute("if").split("."), hijos: hijos };
    }
    var at = [], ev = [];
    Array.prototype.forEach.call(nodo.attributes, function (a) {
      if (a.name.indexOf("on-") === 0) ev.push([a.name.slice(3), leer(a.value)[1]]);
      else at.push([a.name, leer(a.value)]);
    });
    return { tag: nodo.localName, ns: nodo.namespaceURI, at: at, ev: ev, hijos: hijos };
  }

  function armar(plan, amb, sale) {
    plan.forEach(function (p) {
      if (p.txt) sale.push({ t: unir(p.txt, amb) });
      else if (p.each) (valor(p.each, amb) || []).forEach(function (x) { var a = Object.create(amb); a[p.as] = x; armar(p.hijos, a, sale); });
      else if (p.si) { if (valor(p.si, amb)) armar(p.hijos, amb, sale); }
      else {
        var n = { p: p, at: p.at.map(function (a) { return unir(a[1], amb); }), ev: p.ev.map(function (e) { return valor(e[1], amb); }), h: [] };
        armar(p.hijos, amb, n.h); sale.push(n);
      }
    });
    return sale;
  }

  function poner(el, nombre, v) {
    if (nombre === "value" && "value" in el) { if (el.value !== v) el.value = v; if (el.type !== "range") return; }
    el.setAttribute(nombre, v);
  }
  function crear(n) {
    if (!n.p) return (n.d = document.createTextNode(n.t));
    var el = n.d = document.createElementNS(n.p.ns, n.p.tag);
    n.p.at.forEach(function (a, i) { if (a[0] !== "value") poner(el, a[0], n.at[i]); });
    el._f = n.ev;
    n.p.ev.forEach(function (e, i) { el.addEventListener(e[0], function (x) { if (el._f[i]) el._f[i](x); }); });
    n.h.forEach(function (h) { el.appendChild(crear(h)); });
    n.p.at.forEach(function (a, i) { if (a[0] === "value") poner(el, "value", n.at[i]); }); // al final: el rango ya tiene su máximo
    return el;
  }
  function comparar(padre, antes, ahora) {
    for (var i = 0; i < ahora.length; i++) {
      var a = antes[i], n = ahora[i];
      if (!a) { padre.appendChild(crear(n)); continue; }
      if (a.p !== n.p) { padre.replaceChild(crear(n), a.d); continue; }
      n.d = a.d;
      if (!n.p) { if (a.t !== n.t) n.d.data = n.t; continue; }
      for (var j = 0; j < n.at.length; j++) if (a.at[j] !== n.at[j] || n.p.at[j][0] === "value") poner(n.d, n.p.at[j][0], n.at[j]);
      n.d._f = n.ev;
      comparar(n.d, a.h, n.h);
    }
    for (var k = antes.length - 1; k >= ahora.length; k--) padre.removeChild(antes[k].d);
  }

  window.Motor = function (plantilla, raiz) {
    var plan = Array.prototype.map.call(plantilla.content.childNodes, compilar).filter(Boolean), previo = null;
    return function (datos) {
      var ahora = armar(plan, datos, []);
      if (!previo) { raiz.textContent = ""; previo = []; }
      comparar(raiz, previo, ahora); previo = ahora;
    };
  };
})();
