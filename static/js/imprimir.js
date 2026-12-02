// Botón "Imprimir" del certificado (archivo externo: la CSP no permite JS inline).
document.addEventListener("click", function (evento) {
  if (evento.target.closest("[data-imprimir]")) {
    window.print();
  }
});
