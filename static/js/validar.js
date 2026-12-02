(function () {
  "use strict";
  var barra = document.querySelector("[data-barra-validar]");
  if (!barra) return;
  var form = barra.closest("form");
  var boton = barra.querySelector("[data-validar-boton]");
  var cantidad = barra.querySelector("[data-validar-cantidad]");
  var confirmo = barra.querySelector("[data-validar-confirmo]");

  function marcados() {
    return form.querySelectorAll('input[name="ids"]:checked').length;
  }
  function actualizar() {
    var n = marcados();
    cantidad.textContent = n;
    boton.disabled = n === 0;
    boton.textContent = "";
    var icono = document.createElement("i");
    icono.className = "bi bi-patch-check-fill";
    icono.setAttribute("aria-hidden", "true");
    boton.appendChild(icono);
    boton.appendChild(document.createTextNode(
      n > 1 ? " Validar los " + n + " seleccionados" : n === 1 ? " Validar el seleccionado" : " Validar seleccionados"));
    barra.classList.toggle("activa", n > 0);
  }
  document.addEventListener("change", function (e) {
    if (e.target.matches('input[name="ids"], [data-seleccionar-todos]')) setTimeout(actualizar, 0);
  });
  form.addEventListener("submit", function (e) {
    var n = marcados();
    if (n === 0 || !window.confirm("¿Confirma que revisó " + n + " registro(s) y que los sacramentos se realizaron?")) {
      e.preventDefault();
      return;
    }
    confirmo.value = "1";
  });
  actualizar();
})();
