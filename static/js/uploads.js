/*
 * Envio de arquivos (aba Arquivos): confere o tamanho antes de enviar, mostra o progresso
 * e avisa quando o envio falha.
 *
 * O servidor também recusa arquivos grandes; conferir aqui evita esperar um envio de
 * minutos para só então receber a recusa. Os eventos são ouvidos no <body> porque a aba
 * inteira é trocada pelo HTMX a cada envio.
 */
(function () {
  "use strict";

  function uploadForm(event) {
    var element = event.detail.elt;
    return element && element.matches && element.matches("[data-upload-form]") ? element : null;
  }

  function showError(form, message) {
    var box = form.querySelector("[data-upload-error]");
    box.textContent = message;
    box.hidden = !message;
    form.querySelector("[data-upload-progress]").hidden = true;
  }

  document.body.addEventListener("htmx:beforeRequest", function (event) {
    var form = uploadForm(event);
    if (!form) {
      return;
    }
    var panel = form.closest("#files-panel");
    var file = form.querySelector("input[type=file]").files[0];
    if (file && file.size > Number(panel.dataset.maxBytes)) {
      event.preventDefault();
      showError(form, panel.dataset.tooLarge);
      return;
    }
    showError(form, "");
    if (file) {
      var bar = form.querySelector("[data-upload-progress]");
      bar.value = 0;
      bar.hidden = false;
    }
  });

  document.body.addEventListener("htmx:xhr:progress", function (event) {
    var form = uploadForm(event) || (event.target.closest && event.target.closest("[data-upload-form]"));
    if (form && event.detail.lengthComputable) {
      form.querySelector("[data-upload-progress]").value =
        (event.detail.loaded / event.detail.total) * 100;
    }
  });

  ["htmx:responseError", "htmx:sendError"].forEach(function (name) {
    document.body.addEventListener(name, function (event) {
      var form = uploadForm(event);
      if (!form) {
        return;
      }
      var panel = form.closest("#files-panel");
      var tooLarge = event.detail.xhr && event.detail.xhr.status === 413;
      showError(form, tooLarge ? panel.dataset.tooLarge : panel.dataset.failed);
    });
  });
})();
