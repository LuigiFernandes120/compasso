/*
 * Cadastro rápido de participante (profiles/partials/participant_quick_modal.html).
 *
 * O servidor responde ao cadastro com o <option> novo e o evento HTMX
 * "participant-created" (cabeçalho HX-Trigger). Aqui só fechamos a modal e limpamos
 * o formulário; inserir a opção no <select> é feito pelo próprio HTMX (hx-swap).
 */
(function () {
  "use strict";
  document.body.addEventListener("participant-created", function () {
    var modalElement = document.getElementById("participant-quick-modal");
    if (!modalElement) {
      return;
    }
    modalElement.querySelector("form").reset();
    var modal = window.bootstrap && window.bootstrap.Modal.getInstance(modalElement);
    if (modal) {
      modal.hide();
    }
  });
})();
