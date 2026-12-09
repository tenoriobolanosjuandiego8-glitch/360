// Dibuja con Chart.js los <canvas data-grafica="id"> del panel. Los datos vienen en un <script type="application/json">.
// Si Chart.js no cargó (sin conexión o CDN bloqueado) el panel sigue siendo legible: se ocultan los lienzos.
(function () {
  "use strict";
  var lienzos = document.querySelectorAll("canvas[data-grafica]");
  if (!lienzos.length) { return; }
  if (typeof window.Chart === "undefined") {
    lienzos.forEach(function (c) { c.parentNode.style.display = "none"; });
    return;
  }
  var colores = ["#2d6a3e", "#f2c318", "#8a6a3b", "#5b8f6a", "#b5483a", "#14301f"];
  lienzos.forEach(function (lienzo) {
    var origen = document.getElementById(lienzo.getAttribute("data-grafica"));
    if (!origen) { return; }
    var datos = JSON.parse(origen.textContent);
    var circular = datos.tipo === "doughnut";
    new Chart(lienzo, {
      type: datos.tipo,
      data: {
        labels: datos.etiquetas,
        datasets: datos.series.map(function (s, i) {
          return {
            label: s.nombre, data: s.valores,
            backgroundColor: circular ? colores : colores[i % colores.length],
            borderColor: circular ? "#ffffff" : colores[i % colores.length],
            tension: 0.25, borderWidth: circular ? 2 : (datos.tipo === "line" ? 2 : 0), pointRadius: 2
          };
        })
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        plugins: { legend: { display: circular || datos.series.length > 1, position: "bottom" } },
        scales: circular ? {} : { y: { beginAtZero: true, ticks: { precision: 0 } } }
      }
    });
  });
})();
