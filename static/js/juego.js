// Lluvia de leche: juego de canvas sin librerías. Termina enviando el puntaje al servidor (ranking de la empresa).
(function () {
  "use strict";
  var caja = document.getElementById("juego");
  if (!caja) { return; }
  var lienzo = document.getElementById("j-lienzo"), ctx = lienzo.getContext("2d");
  var cartel = document.getElementById("j-cartel"), titulo = document.getElementById("j-titulo"), texto = document.getElementById("j-texto");
  var botonEmpezar = document.getElementById("j-empezar");
  var elPuntos = document.getElementById("j-puntos"), elVidas = document.getElementById("j-vidas"), elNivel = document.getElementById("j-nivel"), elCombo = document.getElementById("j-combo");
  var W = 520, H = 640;
  var TIPOS = [
    { e: "🥛", p: 1, peso: 50, malo: false }, { e: "🌾", p: 2, peso: 22, malo: false }, { e: "⭐", p: 5, peso: 8, malo: false },
    { e: "🐛", p: 0, peso: 12, malo: true }, { e: "🔔", p: 0, peso: 8, malo: true }
  ];
  var estado, mejorLocal = Number(caja.getAttribute("data-mejor")) || 0, teclas = {}, ultimo = 0, bucle = 0;

  function ajustar() {
    var tope = Math.max(360, window.innerHeight - 230);  // que el juego entero quepa en la pantalla
    var alto = Math.min(Math.round(Math.min(caja.parentNode.clientWidth, 520) * 1.25), tope), ancho = Math.round(alto / 1.25), r = window.devicePixelRatio || 1;
    caja.style.maxWidth = ancho + "px"; caja.style.margin = "0 auto";
    lienzo.style.height = alto + "px"; lienzo.width = Math.round(ancho * r); lienzo.height = Math.round(alto * r);
    ctx.setTransform(lienzo.width / W, 0, 0, lienzo.height / H, 0, 0);
  }
  function nuevo() {
    return { corriendo: false, puntos: 0, vidas: 3, nivel: 1, tiempo: 0, aciertos: 0, siguiente: 0.6, objetos: [], balde: W / 2, meta: W / 2, vaca: W / 2, vacaMeta: W / 2, sacudida: 0, flotantes: [] };
  }
  function elegir() {
    var total = TIPOS.reduce(function (a, t) { return a + t.peso; }, 0), x = Math.random() * total;
    for (var i = 0; i < TIPOS.length; i++) { x -= TIPOS[i].peso; if (x <= 0) { return TIPOS[i]; } }
    return TIPOS[0];
  }
  function marcador() {
    elPuntos.textContent = estado.puntos; elNivel.textContent = estado.nivel;
    elVidas.textContent = estado.vidas > 0 ? new Array(estado.vidas + 1).join("❤") : "💔";
    elCombo.hidden = estado.aciertos < 10;
  }
  function flotar(x, y, t, color) { estado.flotantes.push({ x: x, y: y, t: t, color: color, v: 0 }); }

  function actualizar(dt) {
    var s = estado;
    s.tiempo += dt; s.nivel = 1 + Math.floor(s.tiempo / 15);
    var izq = teclas.ArrowLeft || teclas.a, der = teclas.ArrowRight || teclas.d;
    if (izq) { s.meta -= 520 * dt; } if (der) { s.meta += 520 * dt; }
    s.meta = Math.max(40, Math.min(W - 40, s.meta));
    s.balde += (s.meta - s.balde) * Math.min(1, dt * 18);
    s.vaca += (s.vacaMeta - s.vaca) * Math.min(1, dt * 3);
    s.siguiente -= dt;
    if (s.siguiente <= 0) {
      var t = elegir(); s.vacaMeta = 40 + Math.random() * (W - 80);
      s.objetos.push({ t: t, x: s.vaca + (Math.random() - 0.5) * 30, y: 70, v: 150 + s.nivel * 28 + Math.random() * 60, giro: Math.random() * 6 });
      s.siguiente = Math.max(0.32, 0.95 - s.nivel * 0.08);
    }
    for (var i = s.objetos.length - 1; i >= 0; i--) {
      var o = s.objetos[i]; o.y += o.v * dt; o.giro += dt * 3;
      var enBalde = o.y > H - 100 && o.y < H - 50 && Math.abs(o.x - s.balde) < 52;
      if (enBalde) {
        s.objetos.splice(i, 1);
        if (o.t.malo) { s.vidas--; s.aciertos = 0; s.sacudida = 0.35; flotar(o.x, o.y, "¡Ay!", "#b5483a"); }
        else { s.aciertos++; var g = o.t.p * (s.aciertos >= 10 ? 2 : 1); s.puntos += g; flotar(o.x, o.y, "+" + g, "#14301f"); }
        marcador();
      } else if (o.y > H + 30) {
        s.objetos.splice(i, 1);
        if (!o.t.malo) { s.aciertos = 0; marcador(); }
      }
    }
    s.sacudida = Math.max(0, s.sacudida - dt);
    for (var j = s.flotantes.length - 1; j >= 0; j--) { var f = s.flotantes[j]; f.v += dt; f.y -= 60 * dt; if (f.v > 0.8) { s.flotantes.splice(j, 1); } }
    if (s.vidas <= 0) { terminar(); }
  }

  function dibujar() {
    var s = estado, dx = s.sacudida ? (Math.random() - 0.5) * 10 : 0;
    ctx.save(); ctx.translate(dx, 0);
    var cielo = ctx.createLinearGradient(0, 0, 0, H); cielo.addColorStop(0, "#bfe3f5"); cielo.addColorStop(0.7, "#e8f4e0"); cielo.addColorStop(1, "#9fd18b");
    ctx.fillStyle = cielo; ctx.fillRect(-10, 0, W + 20, H);
    ctx.fillStyle = "#7fbf6a"; ctx.beginPath(); ctx.ellipse(120, H - 40, 220, 70, 0, 0, 7); ctx.ellipse(430, H - 30, 250, 80, 0, 0, 7); ctx.fill();
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    ctx.font = "56px serif"; ctx.fillText("🐄", s.vaca, 40);
    ctx.font = "34px serif";
    s.objetos.forEach(function (o) { ctx.fillText(o.t.e, o.x, o.y); });
    ctx.font = "64px serif"; ctx.fillText("🪣", s.balde, H - 70);
    ctx.font = "bold 24px sans-serif";
    s.flotantes.forEach(function (f) { ctx.globalAlpha = Math.max(0, 1 - f.v / 0.8); ctx.fillStyle = f.color; ctx.fillText(f.t, f.x, f.y); });
    ctx.globalAlpha = 1; ctx.restore();
  }

  function paso(ahora) {
    if (!estado.corriendo) { return; }
    var dt = Math.min(0.05, (ahora - ultimo) / 1000); ultimo = ahora;
    actualizar(dt); dibujar();
    if (estado.corriendo) { bucle = requestAnimationFrame(paso); }
  }

  function empezar() {
    estado = nuevo(); estado.corriendo = true; marcador(); cartel.hidden = true; ultimo = performance.now();
    cancelAnimationFrame(bucle); bucle = requestAnimationFrame(paso);
  }
  function pausar() { if (estado && estado.corriendo) { estado.corriendo = false; titulo.textContent = "En pausa"; texto.textContent = "Toca para seguir jugando."; botonEmpezar.textContent = "Seguir"; botonEmpezar.setAttribute("data-seguir", "1"); cartel.hidden = false; } }
  function seguir() { estado.corriendo = true; cartel.hidden = true; ultimo = performance.now(); bucle = requestAnimationFrame(paso); }

  function terminar() {
    estado.corriendo = false; dibujar();
    var puntos = estado.puntos, nivel = estado.nivel;
    titulo.textContent = "¡Se acabó el ordeño!"; texto.textContent = "Hiciste " + puntos + " puntos. Guardando tu marcador…";
    botonEmpezar.textContent = "Jugar otra vez"; botonEmpezar.removeAttribute("data-seguir"); cartel.hidden = false;
    var datos = new URLSearchParams(); datos.set("puntos", puntos); datos.set("nivel", nivel);
    fetch(caja.getAttribute("data-url"), { method: "POST", headers: { "X-CSRFToken": caja.getAttribute("data-csrf") }, body: datos, credentials: "same-origin" })
      .then(function (r) { return r.json(); })
      .then(function (r) {
        texto.textContent = (r.record ? "🏆 ¡Nuevo récord personal! " : "") + "Hiciste " + puntos + " puntos. Tu mejor marca: " + r.mejor + ".";
        document.getElementById("j-mejor").textContent = r.mejor; pintarRanking(r.ranking, r.yo);
      })
      .catch(function () { texto.textContent = "Hiciste " + puntos + " puntos. No se pudo guardar el marcador."; });
  }
  function pintarRanking(filas, yo) {
    var lista = document.getElementById("j-ranking"); lista.innerHTML = "";
    filas.forEach(function (f) {
      var li = document.createElement("li"), n = document.createElement("span"), p = document.createElement("b");
      if (f.usuario_id === yo) { li.className = "yo"; }
      n.className = "nombre"; n.textContent = f.nombre; p.textContent = f.puntos; li.appendChild(n); li.appendChild(p); lista.appendChild(li);
    });
  }

  function moverA(clientX) { var r = lienzo.getBoundingClientRect(); if (estado) { estado.meta = ((clientX - r.left) / r.width) * W; } }
  lienzo.addEventListener("pointermove", function (e) { moverA(e.clientX); });
  lienzo.addEventListener("pointerdown", function (e) { moverA(e.clientX); });
  document.addEventListener("keydown", function (e) { teclas[e.key] = true; if (e.key === "ArrowLeft" || e.key === "ArrowRight") { e.preventDefault(); } });
  document.addEventListener("keyup", function (e) { teclas[e.key] = false; });
  document.addEventListener("visibilitychange", function () { if (document.hidden) { pausar(); } });
  botonEmpezar.addEventListener("click", function () { if (botonEmpezar.getAttribute("data-seguir")) { seguir(); } else { empezar(); } });
  window.addEventListener("resize", function () { ajustar(); if (estado) { dibujar(); } });

  estado = nuevo(); ajustar(); dibujar();
})();
