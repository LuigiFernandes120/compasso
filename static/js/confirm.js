/*
 * Confirmação de ações destrutivas, com uma aparência só.
 *
 * - `data-confirm="Pergunta?"` num <form>: o envio espera a resposta.
 * - `hx-confirm="Pergunta?"`: o HTMX usaria o window.confirm do navegador; aqui ele usa o
 *   mesmo diálogo.
 *
 * É um <dialog> nativo: abre por cima até dos modais do Bootstrap, prende o foco e fecha com
 * Esc. Sem JavaScript, o formulário é enviado sem perguntar, e o servidor confere tudo.
 */
(function () {
  "use strict";

  function ask(question, onYes) {
    var dialog = document.getElementById("cp-confirm");
    document.getElementById("cp-confirm-text").textContent = question;
    // Esc fecha sem mexer no valor: sem isto, valeria a resposta da vez anterior.
    dialog.returnValue = "";
    dialog.addEventListener("close", function () {
      if (dialog.returnValue === "yes") { onYes(); }
    }, { once: true });
    dialog.showModal();
  }

  document.addEventListener("submit", function (event) {
    var form = event.target;
    var question = form.getAttribute("data-confirm");
    if (!question || form.dataset.confirmed) { return; }
    event.preventDefault();
    var button = event.submitter;
    ask(question, function () {
      form.dataset.confirmed = "yes";
      form.requestSubmit(button);
      delete form.dataset.confirmed;
    });
  });

  document.addEventListener("htmx:confirm", function (event) {
    if (!event.detail.question) { return; }
    event.preventDefault();
    ask(event.detail.question, function () { event.detail.issueRequest(true); });
  });
})();
