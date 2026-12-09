// Mi hacienda: juego de administrar una finca lechera. Todo ocurre en el navegador; el progreso se guarda en el servidor.
(function () {
  "use strict";
  var raiz = document.getElementById("hacienda");
  if (!raiz) { return; }
  var $ = function (id) { return document.getElementById(id); };

  // ---- Mejoras ----
  var MEJORAS = [
    { id: "vacas", icono: "🐄", nombre: "Vaca lechera", base: 50, g: 1.18, info: function (n) { return "+0,4 L/s cada una · tienes " + n; } },
    { id: "ordenadores", icono: "🧑‍🌾", nombre: "Ordeñador", base: 120, g: 1.22, info: function (n) { return "+1 L/s cada uno · tienes " + n; } },
    { id: "balde", icono: "🪣", nombre: "Balde grande", base: 40, g: 1.4, info: function (n) { return "+1 L por toque · nivel " + n; } },
    { id: "potrero", icono: "🌱", nombre: "Potrero mejorado", base: 300, g: 1.6, info: function (n) { return "+10% de producción · nivel " + n; } },
    { id: "tanque", icono: "❄️", nombre: "Tanque de frío", base: 500, g: 1.7, info: function (n) { return "+5% al precio · nivel " + n; } },
    { id: "veterinario", icono: "💉", nombre: "Veterinario", base: 400, g: 1.7, info: function (n) { return "−20% al costo de tratamientos · nivel " + n; }, tope: 4 },
    { id: "mayordomo", icono: "🧢", nombre: "Mayordomo", base: 900, g: 1, info: function (n) { return n ? "Vende la leche solo cada 10 s" : "Vende la leche por ti cada 10 s"; }, tope: 1 }
  ];
  var LOGROS = [
    { id: "primera", t: "Primera vaca", f: function (s) { return s.vacas >= 1; } },
    { id: "hato", t: "10 vacas", f: function (s) { return s.vacas >= 10; } },
    { id: "hacienda", t: "30 vacas", f: function (s) { return s.vacas >= 30; } },
    { id: "mil", t: "1.000 litros", f: function (s) { return s.totalLitros >= 1000; } },
    { id: "diez", t: "$10.000 ganados", f: function (s) { return s.totalGanado >= 10000; } },
    { id: "cien", t: "$100.000 ganados", f: function (s) { return s.totalGanado >= 100000; } },
    { id: "millon", t: "$1.000.000 ganados", f: function (s) { return s.totalGanado >= 1000000; } },
    { id: "equipo", t: "Equipo completo", f: function (s) { return s.vacas && s.ordenadores && s.veterinario && s.mayordomo && s.tanque; } },
    { id: "cuidado", t: "Cuidas a tus vacas", f: function (s) { return s.tratamientos >= 3; } }
  ];

  function nuevo() {
    return { litros: 0, pesos: 0, totalGanado: 0, totalLitros: 0, vacas: 0, ordenadores: 0, balde: 0, potrero: 0, veterinario: 0, tanque: 0,
      mayordomo: 0, precioBase: 1, eventoEn: 50, t: Date.now(), autoVenta: 0, tratamientos: 0, logros: [] };
  }
  var s = nuevo(), buffs = { lluvia: 0, enfermas: 0 }, evento = null, tendencia = 0, sucio = false, mensajes = [];

  // ---- Utilidades ----
  function fmt(n, dec) { return Number(n).toLocaleString("es-CO", { maximumFractionDigits: dec || 0, minimumFractionDigits: 0 }); }
  function dinero(n) { return "$" + fmt(n, n < 100 && n % 1 ? 1 : 0); }
  function coste(m) { var n = s[m.id]; return Math.ceil(m.base * Math.pow(m.g, n)); }
  function precio() { return Math.round(s.precioBase * (1 + 0.05 * s.tanque) * 100) / 100; }
  function produccion() {
    var base = s.vacas * 0.4 + s.ordenadores * 1.0;
    var mult = (1 + 0.1 * s.potrero) * (buffs.lluvia > 0 ? 1.5 : 1) * (buffs.enfermas > 0 ? 0.6 : 1);
    return base * mult;
  }
  function poderClic() { return 1 + s.balde; }
  function avisar(texto) { mensajes.unshift(texto); mensajes = mensajes.slice(0, 5); pintarRegistro(); }

  // ---- Acciones ----
  function ordenar(x, y) {
    var g = poderClic(); s.litros += g; s.totalLitros += g; sucio = true; flotar("+" + g + " L", x, y); pintar();
  }
  function vender(factor, silencioso) {
    if (s.litros < 1) { return 0; }
    var ganancia = Math.floor(s.litros * precio() * (factor || 1));
    s.pesos += ganancia; s.totalGanado += ganancia; s.litros = 0; sucio = true;
    if (!silencioso) { avisar("Vendiste la leche por " + dinero(ganancia) + "."); }
    comprobarLogros(); pintar(); return ganancia;
  }
  function comprar(id) {
    var m = MEJORAS.filter(function (x) { return x.id === id; })[0], c = coste(m);
    if (s.pesos < c || (m.tope && s[id] >= m.tope)) { return; }
    s.pesos -= c; s[id] += 1; sucio = true; comprobarLogros(); pintarTienda(); pintar();
  }
  function comprobarLogros() {
    LOGROS.forEach(function (l) {
      if (s.logros.indexOf(l.id) < 0 && l.f(s)) { s.logros.push(l.id); avisar("🏅 Logro: " + l.t); pintarLogros(); }
    });
  }

  // ---- Eventos ----
  function nuevoEvento() {
    var azar = Math.random(), costo;
    if (azar < 0.4 && s.vacas >= 2 && buffs.enfermas <= 0) {
      costo = Math.max(30, Math.round((s.pesos * 0.08 + s.vacas * 6) * (1 - 0.2 * s.veterinario)));
      evento = { tipo: "sanidad", resta: 20, total: 20, costo: costo };
    } else if (azar < 0.75 && s.litros >= 20) {
      evento = { tipo: "comprador", resta: 15, total: 15 };
    } else {
      buffs.lluvia = 30; avisar("🌧️ Llovió: hay pasto abundante, +50% de leche por 30 s."); evento = null;
    }
    s.eventoEn = 45 + Math.random() * 35;
  }
  function resolver(opcion) {
    if (!evento) { return; }
    if (evento.tipo === "sanidad") {
      if (opcion === "tratar" && s.pesos >= evento.costo) { s.pesos -= evento.costo; s.tratamientos += 1; avisar("💉 Trataste a la vaca enferma (" + dinero(evento.costo) + "). ¡Se recuperó!"); comprobarLogros(); }
      else { buffs.enfermas = 45; avisar("⚠️ La vaca enferma no fue tratada: −40% de leche por 45 s."); }
    } else if (evento.tipo === "comprador") {
      if (opcion === "aceptar") { var g = vender(1.5, true); avisar("🚚 El comprador pagó " + dinero(g) + " (+50%)."); }
    }
    evento = null; sucio = true; pintarEvento(); pintar();
  }

  // ---- Reloj del juego ----
  function paso(dt) {
    var p = produccion() * dt; s.litros += p; s.totalLitros += p;
    if (s.mayordomo) { s.autoVenta += dt; if (s.autoVenta >= 10) { s.autoVenta = 0; vender(1, true); } }
    if (buffs.lluvia > 0) { buffs.lluvia -= dt; } if (buffs.enfermas > 0) { buffs.enfermas -= dt; }
    s.precioBase += (Math.random() - 0.5) * 0.04 * dt * 3; s.precioBase = Math.max(0.7, Math.min(1.6, s.precioBase));
    if (evento) { evento.resta -= dt; if (evento.resta <= 0) { resolver("expira"); } }
    else { s.eventoEn -= dt; if (s.eventoEn <= 0) { nuevoEvento(); pintarEvento(); } }
    sucio = true;
  }
  var anterior = Date.now(), previo = 1;
  function reloj() {
    var ahora = Date.now(), dt = Math.min(1, (ahora - anterior) / 1000); anterior = ahora;
    paso(dt); s.t = ahora; comprobarLogros(); pintar(); tendencia = precio() > previo + 0.005 ? 1 : precio() < previo - 0.005 ? -1 : 0; previo = precio();
  }

  // ---- Pintar ----
  function flotar(texto, x, y) {
    var e = document.createElement("span"); e.className = "hac-flota"; e.textContent = texto;
    var r = raiz.getBoundingClientRect(); e.style.left = (x - r.left) + "px"; e.style.top = (y - r.top) + "px"; raiz.appendChild(e);
    setTimeout(function () { if (e.parentNode) { e.parentNode.removeChild(e); } }, 900);
  }
  function pintar() {
    $("h-litros").textContent = fmt(s.litros); $("h-pesos").textContent = dinero(s.pesos);
    $("h-prod").textContent = fmt(produccion(), 1) + " L/s" + (buffs.lluvia > 0 ? " 🌧️" : "") + (buffs.enfermas > 0 ? " 🤒" : "");
    $("h-precio").textContent = "$" + precio().toFixed(2).replace(".", ",");
    $("h-tendencia").textContent = tendencia > 0 ? "▲ subiendo" : tendencia < 0 ? "▼ bajando" : "estable";
    $("h-clic").textContent = "+" + poderClic() + " L por toque";
    $("h-vender").disabled = s.litros < 1; $("h-vender").textContent = s.litros >= 1 ? "Vender la leche (" + dinero(Math.floor(s.litros * precio())) + ")" : "Vender la leche";
    var tarjetas = $("h-tienda").children;
    MEJORAS.forEach(function (m, i) {
      var b = tarjetas[i]; if (!b) { return; }
      var agotada = m.tope && s[m.id] >= m.tope;
      b.disabled = agotada || s.pesos < coste(m);
      b.querySelector(".hac-precio").textContent = agotada ? "Completo" : dinero(coste(m));
      b.querySelector(".hac-info").textContent = m.info(s[m.id]);
    });
    var potrero = $("h-potrero"), n = Math.min(s.vacas, 18);
    if (potrero.getAttribute("data-n") !== String(n)) {
      potrero.setAttribute("data-n", n); potrero.textContent = "";
      for (var i = 0; i < n; i++) { var c = document.createElement("span"); c.textContent = "🐄"; c.style.animationDelay = (i * 0.17) + "s"; potrero.appendChild(c); }
      if (!n) { var v = document.createElement("span"); v.className = "hac-vacio"; v.textContent = "Tu potrero está vacío. ¡Compra tu primera vaca!"; potrero.appendChild(v); }
    }
  }
  function pintarTienda() {
    var t = $("h-tienda"); if (t.children.length) { return; }
    MEJORAS.forEach(function (m) {
      var b = document.createElement("button"); b.type = "button"; b.className = "hac-mejora";
      b.innerHTML = '<span class="hac-mi"></span><span class="hac-mt"><b></b><small class="hac-info"></small></span><span class="hac-precio"></span>';
      b.querySelector(".hac-mi").textContent = m.icono; b.querySelector("b").textContent = m.nombre;
      b.addEventListener("click", function () { comprar(m.id); }); t.appendChild(b);
    });
  }
  function pintarLogros() {
    var c = $("h-logros"); c.textContent = "";
    LOGROS.forEach(function (l) {
      var e = document.createElement("span"), ok = s.logros.indexOf(l.id) >= 0; e.className = "hac-logro" + (ok ? " ok" : ""); e.textContent = (ok ? "🏅 " : "🔒 ") + l.t; c.appendChild(e);
    });
    $("h-logros-n").textContent = s.logros.length + "/" + LOGROS.length;
  }
  function pintarRegistro() {
    var u = $("h-registro"); u.textContent = "";
    mensajes.forEach(function (m) { var li = document.createElement("li"); li.textContent = m; u.appendChild(li); });
  }
  function pintarEvento() {
    var c = $("h-evento"); c.textContent = "";
    if (!evento) { return; }
    var caja = document.createElement("div"); caja.className = "hac-evento " + evento.tipo;
    var texto = document.createElement("p"), acciones = document.createElement("div"); acciones.className = "hac-evento-acciones";
    function boton(t, op, claro) { var b = document.createElement("button"); b.type = "button"; b.className = "boton boton-pequeno" + (claro ? " boton-claro" : ""); b.textContent = t; b.addEventListener("click", function () { resolver(op); }); acciones.appendChild(b); }
    if (evento.tipo === "sanidad") {
      texto.innerHTML = "<b>🚨 Alerta sanitaria</b><br>Una vaca tiene mastitis. Si no la tratas pronto, dará menos leche.";
      boton("Tratar (" + dinero(evento.costo) + ")", "tratar"); boton("Ignorar", "ignorar", true);
    } else {
      texto.innerHTML = "<b>🚚 Llegó un comprador</b><br>Paga 50% más por toda tu leche, pero solo por un momento.";
      boton("Vender todo ×1,5", "aceptar"); boton("No, gracias", "no", true);
    }
    var barra = document.createElement("div"); barra.className = "hac-barra"; var i = document.createElement("i"); i.id = "h-barra"; barra.appendChild(i);
    caja.appendChild(texto); caja.appendChild(acciones); caja.appendChild(barra); c.appendChild(caja);
  }
  setInterval(function () { var b = $("h-barra"); if (b && evento) { b.style.width = Math.max(0, evento.resta / evento.total * 100) + "%"; } var btn = document.querySelector(".hac-evento .boton:not(.boton-claro)"); if (btn && evento && evento.tipo === "sanidad") { btn.disabled = s.pesos < evento.costo; } }, 200);

  // ---- Guardado ----
  function guardar() {
    if (!sucio) { return; }
    sucio = false;
    var datos = new URLSearchParams(); datos.set("estado", JSON.stringify(s));
    fetch(raiz.getAttribute("data-url"), { method: "POST", headers: { "X-CSRFToken": raiz.getAttribute("data-csrf") }, body: datos, credentials: "same-origin", keepalive: true })
      .then(function (r) { return r.json(); }).then(function (r) { if (r.ranking) { pintarRanking(r.ranking, r.yo); } }).catch(function () { sucio = true; });
  }
  function pintarRanking(filas, yo) {
    var l = $("h-ranking"); l.textContent = "";
    filas.forEach(function (f) {
      var li = document.createElement("li"), n = document.createElement("span"), p = document.createElement("b");
      if (f.usuario_id === yo) { li.className = "yo"; } n.className = "nombre"; n.textContent = f.nombre; p.textContent = "$" + fmt(f.puntos); li.appendChild(n); li.appendChild(p); l.appendChild(li);
    });
  }

  // ---- Inicio ----
  var guardado = null;
  try { guardado = JSON.parse($("h-estado").textContent); } catch (e) { guardado = null; }
  var base = nuevo(); s = base;
  if (guardado && typeof guardado === "object") {
    Object.keys(base).forEach(function (k) { if (k !== "logros" && typeof guardado[k] === "number") { base[k] = guardado[k]; } });
    base.logros = Array.isArray(guardado.logros) ? guardado.logros : [];
    // Producción mientras no estabas: hasta 8 horas, a la mitad de la velocidad.
    var fuera = Math.min(8 * 3600, Math.max(0, (Date.now() - (guardado.t || Date.now())) / 1000));
    if (fuera > 60 && produccion() > 0) {
      var litros = produccion() * fuera * 0.5; s.litros += litros; s.totalLitros += litros;
      mensajes.push("Mientras no estabas, tu finca produjo " + fmt(litros) + " litros.");
      if (s.mayordomo) { vender(1, true); mensajes[0] = "Mientras no estabas, tu mayordomo vendió " + fmt(litros) + " litros."; }
    }
  } else { mensajes.push("¡Bienvenido! Toca a la vaca para ordeñar y vende la leche para comprar tu primera vaca."); }
  s.eventoEn = Math.max(20, s.eventoEn || 50); s.t = Date.now();
  pintarTienda(); pintarLogros(); pintarRegistro(); pintar();

  $("h-ordenar").addEventListener("click", function (e) { var r = e.currentTarget.getBoundingClientRect(); ordenar(e.clientX || r.left + r.width / 2, e.clientY || r.top); });
  $("h-vender").addEventListener("click", function () { vender(1); });
  setInterval(reloj, 250); setInterval(guardar, 15000);
  document.addEventListener("visibilitychange", function () { if (document.hidden) { guardar(); } else { anterior = Date.now(); } });
  window.addEventListener("pagehide", guardar);
})();
