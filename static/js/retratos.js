// Rotación de las dos miniaturas del inicio: se ven dos de siete y cambian al azar cada pocos minutos.
// El afiche principal es fijo (no lleva la clase "retrato").
// Archivo externo (la CSP no permite JS en línea). Sin JavaScript se ven los dos del servidor.
(function () {
  "use strict";

  var contenedor = document.querySelector(".retratos[data-rotar]");
  var datos = document.getElementById("retratos-datos");
  if (!contenedor || !datos) return;

  var todos = JSON.parse(datos.textContent);
  // Mínimo de 30 s: un valor mal escrito nunca debe provocar cambios a toda velocidad.
  var intervalo = Math.max(parseInt(contenedor.dataset.rotar, 10) || 180000, 30000);
  var imagenes = Array.prototype.slice.call(contenedor.querySelectorAll("img.retrato"));
  var sinMovimiento =
    window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function barajar(lista) {
    for (var i = lista.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var tmp = lista[i];
      lista[i] = lista[j];
      lista[j] = tmp;
    }
    return lista;
  }

  function precargar(url) {
    return new Promise(function (listo) {
      var prueba = new Image();
      prueba.onload = listo;
      prueba.onerror = listo;
      prueba.src = url;
    });
  }

  function cambiar() {
    if (document.hidden) return; // pestaña en segundo plano: no se gasta
    var actuales = imagenes.map(function (img) {
      return img.getAttribute("src");
    });
    // Las dos nuevas son distintas entre sí y de las que se están viendo.
    var nuevas = barajar(
      todos.filter(function (url) {
        return actuales.indexOf(url) === -1;
      })
    ).slice(0, imagenes.length);
    if (nuevas.length < imagenes.length) return;

    Promise.all(nuevas.map(precargar)).then(function () {
      imagenes.forEach(function (img, i) {
        if (sinMovimiento) {
          img.src = nuevas[i];
          return;
        }
        img.classList.add("desvaneciendo");
        setTimeout(function () {
          img.src = nuevas[i];
          img.classList.remove("desvaneciendo");
        }, 600 + i * 250);
      });
    });
  }

  setInterval(cambiar, intervalo);
})();
