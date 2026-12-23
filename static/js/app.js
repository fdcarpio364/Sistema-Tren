// Mejoras de uso. Todo funciona también si JavaScript está desactivado.

// Cuenta regresiva del plazo de pago.
const cuenta = document.querySelector("[data-segundos]");
if (cuenta) {
  const fin = Date.now() + Number(cuenta.dataset.segundos) * 1000;
  const reloj = setInterval(pintar, 1000);
  function pintar() {
    const s = Math.max(0, Math.round((fin - Date.now()) / 1000));
    cuenta.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    if (s === 0) {
      clearInterval(reloj);
      setTimeout(() => location.reload(), 1500);
    }
  }
  pintar();
}

// La fecha de nacimiento solo se pide para tarifas especiales.
document.querySelectorAll("[data-pasajero]").forEach((bloque) => {
  const tipo = bloque.querySelector("select[name$='-tipo']");
  const campo = bloque.querySelector("[data-campo='fecha_nacimiento']");
  if (!tipo || !campo) return;
  const ajustar = () => {
    const especial = ["nino", "adulto_mayor"].includes(tipo.value);
    campo.hidden = !especial;
    campo.querySelector("input").required = especial;
  };
  tipo.addEventListener("change", ajustar);
  ajustar();
});

// Confirmación antes de acciones que no se deshacen y bloqueo del doble envío.
document.querySelectorAll("form").forEach((form) => {
  form.addEventListener("submit", (evento) => {
    if (form.dataset.confirmar && !confirm(form.dataset.confirmar)) {
      evento.preventDefault();
      return;
    }
    if (form.hasAttribute("data-descarga")) return; // La página no cambia al descargar.
    if (form.dataset.enviado) evento.preventDefault();
    form.dataset.enviado = "1";
  });
});
window.addEventListener("pageshow", () => {
  document.querySelectorAll("form[data-enviado]").forEach((f) => delete f.dataset.enviado);
});

document.querySelectorAll("[data-imprimir]").forEach((b) => b.addEventListener("click", () => print()));
