// Protege lo que la persona está escribiendo frente al vencimiento de la sesión (15 min de inactividad).
// - Mientras hay actividad (teclas, clics, desplazamiento) renueva la sesión cada pocos minutos.
// - Si no hay actividad, avisa 2 minutos antes de que venza. Una pantalla abandonada sigue venciendo.
// - Si ya venció, lo dice con claridad en vez de perder los cambios sin aviso.
// Archivo externo: la CSP no permite JS en línea.
(function () {
  "use strict";

  var cuerpo = document.body;
  var total = parseInt(cuerpo.dataset.sesionSegundos, 10);
  var aviso = document.getElementById("aviso-sesion");
  var meta = document.querySelector('meta[name="csrf-token"]');
  if (!total || !aviso || !meta) return;

  var AVISAR_ANTES = 120; // segundos antes del vencimiento
  var RENOVAR_CADA = 300; // con actividad, se renueva a lo más cada 5 minutos
  var texto = aviso.querySelector(".aviso-sesion-texto");
  var botonSeguir = aviso.querySelector("[data-sesion-seguir]");
  var enlaceIngresar = aviso.querySelector("[data-sesion-ingresar]");

  var ultimoContacto = Date.now(); // última petición al servidor (cada una renueva la sesión)
  var actividadPendiente = false; // hubo actividad desde el último contacto
  var vencida = false;

  function segundosDesdeContacto() {
    return (Date.now() - ultimoContacto) / 1000;
  }

  function mostrar(mensaje, conBoton) {
    texto.textContent = mensaje;
    botonSeguir.hidden = !conBoton;
    aviso.hidden = false;
  }

  function ocultar() {
    aviso.hidden = true;
  }

  function expirada() {
    vencida = true;
    mostrar(
      "Su sesión venció por inactividad. Lo que no alcanzó a guardar no se guardó: ingrese de nuevo.",
      false
    );
    enlaceIngresar.href = cuerpo.dataset.loginUrl + "?next=" + encodeURIComponent(location.pathname + location.search);
    enlaceIngresar.hidden = false;
  }

  function renovar() {
    if (vencida) return;
    fetch(cuerpo.dataset.sesionUrl, {
      method: "POST",
      credentials: "same-origin",
      headers: { "X-CSRFToken": meta.content, "X-Requested-With": "fetch" },
    })
      .then(function (r) {
        if (r.redirected || !r.ok) {
          expirada();
          return;
        }
        ultimoContacto = Date.now();
        actividadPendiente = false;
        ocultar();
      })
      .catch(function () {
        /* sin conexión: se reintenta en el siguiente ciclo */
      });
  }

  var ultimoRegistro = 0;
  function actividad() {
    var ahora = Date.now();
    if (ahora - ultimoRegistro < 1000) return; // evita trabajo en cada evento
    ultimoRegistro = ahora;
    actividadPendiente = true;
    if (!aviso.hidden && !vencida) renovar(); // reaccionó al aviso: sigue conectado
  }

  ["keydown", "input", "pointerdown", "touchstart", "scroll"].forEach(function (tipo) {
    document.addEventListener(tipo, actividad, { passive: true, capture: true });
  });
  // Cualquier petición de HTMX también renueva la sesión en el servidor.
  document.addEventListener("htmx:afterRequest", function (e) {
    if (e.detail && e.detail.successful) {
      ultimoContacto = Date.now();
      actividadPendiente = false;
    }
  });
  botonSeguir.addEventListener("click", renovar);

  setInterval(function () {
    if (vencida) return;
    var desde = segundosDesdeContacto();
    if (desde >= total) {
      expirada();
    } else if (actividadPendiente && desde >= RENOVAR_CADA) {
      renovar();
    } else if (!actividadPendiente && total - desde <= AVISAR_ANTES) {
      var faltan = Math.max(0, Math.round(total - desde));
      mostrar(
        "Su sesión vencerá en " + Math.floor(faltan / 60) + ":" + ("0" + (faltan % 60)).slice(-2) +
          " por inactividad. Si está escribiendo, siga conectado.",
        true
      );
    }
  }, 15000);
})();
