# Econochanta

La economía argentina explicada en lenguaje común: 124 indicadores con su período, su comparación y su fuente al lado de cada cifra.

PWA estática (HTML, CSS y JS, sin build ni librerías). Los datos salen de fuentes públicas. Si una fuente falla se muestra el último dato real, con su fecha; nunca se completa con valores de ejemplo.

## Probarlo

```bash
python -m http.server 8770 --directory .
```

Abrí `http://localhost:8770`. En el celular, desde la misma red: `http://<ip-de-tu-pc>:8770`.

## Qué tiene

| Sección | Contenido | Dirección |
|---|---|---|
| **Inicio** | Cinta con pausa, un dato en foco con su gráfico y «Argentina en cifras»: al tocar una cifra cambia el gráfico | `#inicio` |
| **Indicadores** | 9 temas (Dólar, Precios, Actividad, Trabajo y sueldos, Tasas, Banco Central, Estado y deuda, Sector externo, Riesgo y bolsa), con todos los gráficos chicos de cada tema a la vista | `#indicadores`, `#indicadores/<id>` |
| Qué se movió | Mapa de cambios desde el dato anterior, en la semana, el mes o el año | `#indicadores/movimientos` |
| Mandatos | El mismo indicador en los últimos cuatro mandatos | `#indicadores/mandatos` |
| Tabla | Todos los indicadores juntos, con filtro | `#indicadores/tabla` |
| **Región** | Inflación de Argentina y países vecinos | `#region` |
| **Análisis** | Notas con hechos, fuentes e interpretación por separado | `#analisis`, `#analisis/<id>` |
| **Noticias** | Titulares por tema y por medio | `#noticias` |
| **Fuentes** | De dónde sale cada dato y con qué criterio se lee | `#fuentes` |

Las direcciones viejas (`#dolares`, `#inflacion:infM`, `#tablero:id`, `#glosario`…) llevan a su lugar nuevo. Las de las secciones que ya no existen (Calculadoras, Tu plata, perfil) llevan al Inicio.

**Cómo se lee**

- **Colores.** Verde: el cambio es mejor para la mayoría. Rojo: es peor. Gris: depende de quién seas, como el dólar y las tasas. No indican si el número subió o bajó: eso lo dice la flecha.
- **Un color por tema.** Turquesa: dólares y exterior. Ámbar: precios y consumo. Azul: producción, trabajo y personas. Violeta: bancos y finanzas. Fucsia: Estado. Se definen una sola vez en `styles.css` (`.f1` a `.f5`) y qué tema usa cada uno está en `FAM`, en `app.js`.
- **Dato e interpretación.** «Qué mide» describe el dato. «Cómo lo leemos» es interpretación de Econochanta y lo aclara.
- **Dos fechas.** Junto a cada cifra va el período del dato; aparte, cuándo se consultó.
- **Gráficos.** Se recorren con el mouse, el dedo, la barra o los botones, y tienen una tabla equivalente que se descarga en CSV.
- **Buscador.** Ctrl+K desde cualquier pantalla.
- **Tema.** Sigue al del sistema hasta que se elige claro u oscuro.

## Cómo se arman los datos

```
APIs públicas ─► build_resumen.py ─► data/resumen.json ─┐
API del INDEC ─► fetch_indec.py ──► data/indec*.json ───┤
Finanzas y BCRA ► build_deuda.py ─► data/deuda.json ────┼─► build_indicadores.py ─► data/indicadores.json ─► web
A mano ──────────────────────────► data/manual.json ────┤
DolarAPI, data912, balanza del BCRA ────────────────────┘
```

La web lee `data/indicadores.json` y, para la noticia del día del Inicio, `data/diaria.json`. Encima, el navegador actualiza cada 5 minutos los dólares (DolarAPI) y las acciones y bonos (data912, con demora).

| Archivo | Quién lo actualiza |
|---|---|
| `data/resumen.json`, `data/indicadores.json`, `data/cambios.json` | Action `resumen.yml`, cada hora de 8 a 23 |
| `data/indec.json`, `data/indec_extra.json` | Action `indec.yml`, de lunes a viernes, varias veces por día |
| `data/consumo.json` | La misma Action: `fetch_consumo.py` baja las cinco encuestas de comercio del INDEC. La historia inicial salió de sus planillas públicas |
| `data/diaria.json` | Action `resumen.yml`: `build_diaria.py` elige una noticia por día |
| `news.json` | Action `news.yml`, cada hora |
| `data/deuda.json` | **A mano**, cuando Finanzas publica un trimestre: `python scripts/build_deuda.py` |
| `data/manual.json` | **A mano**: inflación de los países vecinos, exportaciones e importaciones recientes y valores de mandatos terminados |

Los textos con cifras se arman desde las series, así que cambian con el dato. Si quedan menos de 95 indicadores o aparece un valor inválido, `build_indicadores.py` termina con error y no pisa el archivo anterior.

**Noticia del día.** `build_diaria.py` mira qué dato es nuevo, qué operación hizo el Banco Central y qué se movió más que de costumbre, y se queda con una por día. No repite el mismo dato y guarda las últimas 60. El texto sale de las series; los titulares de los medios van aparte, con su link. No usa claves ni inteligencia artificial.

**Desgloses.** Las partes de un total (ingresos, gastos, depósitos, préstamos) se calculan en una misma fecha y tienen que sumar 100%. Si no suman, el desglose no se muestra y quedan las tarjetas. Como todo en Indicadores, arrancan cerrados y se despliegan con la flechita (tema, parte y subparte); el estado se guarda en `t_`, `o_` y `g_` mientras la página está abierta. Las partes van en grupos (`GRU`, en `scripts/build_indicadores.py`), cada uno con el color de su tema.

### Fuentes

| Dato | Fuente |
|---|---|
| Dólares de hoy | DolarAPI |
| Historia del dólar, inflación, UVA, riesgo país | ArgentinaDatos |
| Reservas, dinero, depósitos, préstamos y tasas | BCRA, API de estadísticas v4.0 |
| Entrada y salida de dólares | BCRA, API de indicadores cambiarios (datos provisorios) |
| Precios, canastas, actividad, trabajo, pobreza | API del INDEC y datos.gob.ar |
| Supermercados, mayoristas, shoppings, electrodomésticos y confianza del comercio | API del INDEC; historia inicial, planillas de indec.gob.ar |
| Comercio exterior y balance de pagos | INDEC, vía datos.gob.ar |
| Resultado fiscal, ingresos y gastos | Secretaría de Hacienda, vía datos.gob.ar |
| Deuda | Secretaría de Finanzas y BCRA |
| Acciones y bonos | data912 (con demora) |

**Cuentas propias:** las brechas, los sueldos contra precios, el resultado después de intereses y la suma de deuda Tesoro + BCRA las calcula Econochanta; no las publica así ninguna fuente. La deuda «intra-Estado» va como un solo total porque la planilla oficial no la abre por organismo, y no incluye el swap con China ni los préstamos REPO del Central.

### Token del INDEC

`api.indec.gob.ar` exige un token personal y la web es pública, así que no puede estar en el navegador. Está en el secreto `INDEC_TOKEN` del repositorio y lo usa solo la Action, que guarda los datos sin el token. En local: `INDEC_TOKEN=... python scripts/fetch_indec.py`.

### Noticias

`scripts/fetch_news.py` lee los RSS de Ámbito, Infobae, La Nación, iProfesional y Perfil. Solo se guarda título, medio, fecha y link.

### Análisis

Las notas viven en `analisis.js`, en bloques: párrafos, indicadores con el valor actual, quién se beneficia o se perjudica, qué mirar y fuentes con enlace. La regla es separar hechos de interpretación, no tomar partido, no recomendar inversiones y no escribir en el texto cifras que cambian.

Con `publicado: true` y un `desde`, la nota aparece sola ese día. Los borradores se ven en la computadora local o con `?borradores`; con `?publico` se ve lo que ve el público.

## Estructura

```
index.html     cáscara de la página y plantilla de las vistas
styles.css     colores de los dos temas, componentes y adaptaciones a pantallas chicas
motor.js       plantillas: convierte la vista y los datos en HTML y actualiza solo lo que cambió
app.js         estado, navegación, gráficos, buscador y cotizaciones en vivo
glosario.js    qué mide y cómo se calcula cada indicador
analisis.js    notas de Análisis
sw.js          copia para abrir sin conexión
data/          datos que lee la web y sus insumos
scripts/       los que arman esos datos; catalogo.json es la lista de series
.github/       las tres Actions
```

Al cambiar CSS o JS hay que subir el número de versión en `sw.js` (`V`) y en los `?v=` de `index.html`.

## Accesibilidad

El contraste de los textos se midió en los dos temas (mínimo 4,5:1; 3:1 en los grandes), y se probó el uso con teclado del buscador y del gráfico. No se hizo una auditoría WCAG ni pruebas con lector de pantalla.
