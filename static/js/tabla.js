// Selección de filas en la tabla de resultados (archivo externo: la CSP no permite JS en línea).
// Al elegir una fila se muestra su resumen en grande, para enseñárselo a quien consulta.
(function () {
  "use strict";

  function limpiar() {
    document.querySelectorAll("tr.fila-resultado.seleccionada").forEach(function (f) {
      f.classList.remove("seleccionada");
      f.setAttribute("aria-selected", "false");
    });
    var panel = document.getElementById("seleccion");
    if (panel) panel.hidden = true;
  }

  function seleccionar(fila) {
    var panel = document.getElementById("seleccion");
    if (!panel) return;
    limpiar();
    fila.classList.add("seleccionada");
    fila.setAttribute("aria-selected", "true");

    var datos = panel.querySelector("[data-sel-datos]");
    datos.replaceChildren();
    var titulo = "";
    fila.querySelectorAll("td[data-etiqueta]").forEach(function (celda) {
      var texto = celda.textContent.trim();
      if (!texto || texto === "—") return;
      if (celda.hasAttribute("data-principal")) {
        titulo = texto;
        return;
      }
      var dt = document.createElement("dt");
      dt.textContent = celda.dataset.etiqueta;
      var dd = document.createElement("dd");
      dd.textContent = texto; // textContent: nunca se interpreta como HTML
      datos.append(dt, dd);
    });
    panel.querySelector("[data-sel-titulo]").textContent = titulo;
    panel.querySelector("[data-sel-ficha]").href = fila.dataset.ficha;
    panel.hidden = false;
    panel.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  document.addEventListener("click", function (e) {
    if (e.target.closest("[data-sel-limpiar]")) {
      limpiar();
      return;
    }
    var fila = e.target.closest("tr.fila-resultado");
    if (fila && !e.target.closest("a, button")) seleccionar(fila);
  });

  // Casilla "seleccionar todos" de la lista por validar.
  document.addEventListener("change", function (e) {
    if (!e.target.matches("[data-seleccionar-todos]")) return;
    var tabla = e.target.closest("table");
    tabla.querySelectorAll('input[name="ids"]').forEach(function (c) {
      c.checked = e.target.checked;
    });
  });

  document.addEventListener("keydown", function (e) {
    if ((e.key === "Enter" || e.key === " ") && e.target.matches("tr.fila-resultado")) {
      e.preventDefault();
      seleccionar(e.target);
    }
  });
})();
