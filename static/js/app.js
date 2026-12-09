(function () {
  "use strict";

  // Menú lateral en pantallas pequeñas: botones (arriba y abajo), fondo oscuro, Escape y cierre al elegir.
  var botones = document.querySelectorAll("[data-menu-boton]");
  var lateral = document.querySelector("[data-menu]");
  var fondo = document.querySelector("[data-menu-fondo]");
  function ponerMenu(abierto) {
    if (!lateral) { return; }
    lateral.classList.toggle("abierto", abierto);
    document.body.classList.toggle("menu-abierto", abierto);
    if (fondo) { fondo.hidden = !abierto; }
    botones.forEach(function (b) { b.setAttribute("aria-expanded", abierto ? "true" : "false"); });
  }
  botones.forEach(function (b) {
    b.addEventListener("click", function () { ponerMenu(!lateral.classList.contains("abierto")); });
  });
  if (fondo) { fondo.addEventListener("click", function () { ponerMenu(false); }); }
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") { ponerMenu(false); } });
  if (lateral) {
    lateral.querySelectorAll("nav a").forEach(function (a) { a.addEventListener("click", function () { ponerMenu(false); }); });
  }

  // Tablas legibles en el celular: cada celda recibe el nombre de su columna (data-label).
  document.querySelectorAll("table").forEach(function (tabla) {
    var titulos = Array.prototype.map.call(tabla.querySelectorAll("thead th"), function (th) { return th.textContent.trim(); });
    tabla.querySelectorAll("tbody tr").forEach(function (fila) {
      Array.prototype.forEach.call(fila.children, function (celda, i) {
        if (titulos[i] && !celda.hasAttribute("data-label")) { celda.setAttribute("data-label", titulos[i]); }
      });
    });
  });

  // Copiar al portapapeles (código y enlace de invitación).
  document.querySelectorAll("[data-copiar]").forEach(function (b) {
    b.addEventListener("click", function () {
      var origen = document.querySelector(b.getAttribute("data-copiar"));
      if (!origen || !navigator.clipboard) { return; }
      navigator.clipboard.writeText(origen.textContent.trim()).then(function () {
        var texto = b.textContent;
        b.textContent = "Copiado";
        setTimeout(function () { b.textContent = texto; }, 1800);
      });
    });
  });

  // Las fincas solo se eligen para los roles que no ven todas.
  document.querySelectorAll("[data-selector-rol]").forEach(function (formulario) {
    var bloque = formulario.querySelector("[data-bloque-fincas]");
    if (!bloque) { return; }
    function actualizar() {
      var elegido = formulario.querySelector("input[name=rol]:checked");
      var todas = elegido && elegido.getAttribute("data-todas-las-fincas") === "1";
      bloque.hidden = !!todas;
    }
    formulario.querySelectorAll("input[name=rol]").forEach(function (r) {
      r.addEventListener("change", actualizar);
    });
    actualizar();
  });
})();
