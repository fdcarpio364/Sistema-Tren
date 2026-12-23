// Lee el código QR con la cámara. El navegador solo la permite en localhost o con HTTPS.
const caja = document.querySelector(".camara");
const form = document.querySelector("#form-codigo");

if (caja && form) {
  const video = caja.querySelector("video");
  const aviso = document.querySelector("#aviso-camara");
  const lienzo = document.createElement("canvas");
  const ctx = lienzo.getContext("2d", { willReadFrequently: true });

  caja.querySelector("button").addEventListener("click", async () => {
    aviso.hidden = true;
    if (!navigator.mediaDevices) {
      mostrar("La cámara requiere HTTPS o localhost. Escribe el código manual.");
      return;
    }
    try {
      video.srcObject = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment" },
      });
      await video.play();
      caja.dataset.activa = "1";
      requestAnimationFrame(leer);
    } catch {
      mostrar("No se pudo abrir la cámara. Revisa el permiso o escribe el código manual.");
    }
  });

  function mostrar(texto) {
    aviso.textContent = texto;
    aviso.hidden = false;
  }

  function leer() {
    if (video.readyState === video.HAVE_ENOUGH_DATA) {
      lienzo.width = video.videoWidth;
      lienzo.height = video.videoHeight;
      ctx.drawImage(video, 0, 0);
      const imagen = ctx.getImageData(0, 0, lienzo.width, lienzo.height);
      const lectura = jsQR(imagen.data, imagen.width, imagen.height);
      if (lectura && lectura.data) {
        video.srcObject.getTracks().forEach((t) => t.stop());
        form.elements.codigo.value = lectura.data;
        form.requestSubmit();
        return;
      }
    }
    requestAnimationFrame(leer);
  }
}
