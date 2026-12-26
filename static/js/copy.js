/*
 * Botão "Copiar": <button data-copy="#campo" data-copied="Copiado">.
 *
 * A área de transferência só existe em HTTPS ou localhost, e a pessoa pode negá-la. Nesses
 * casos o texto fica selecionado, pronto para Ctrl+C.
 */
(function () {
  "use strict";

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-copy]");
    if (!button) {
      return;
    }
    var field = document.querySelector(button.getAttribute("data-copy"));
    field.select();
    if (!navigator.clipboard) {
      return;
    }
    navigator.clipboard.writeText(field.value).then(
      function () {
        var label = button.textContent;
        button.textContent = button.getAttribute("data-copied");
        button.disabled = true;
        setTimeout(function () {
          button.textContent = label;
          button.disabled = false;
        }, 2000);
      },
      function () {}
    );
  });
})();
