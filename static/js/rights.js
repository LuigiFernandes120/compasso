/*
 * Formulário da divisão de direitos: soma em tempo real, remover linha e dizer ao cadastro
 * rápido em que linha pôr o participante novo. O servidor confere a soma de novo.
 */
(function () {
  "use strict";

  var rows = document.querySelector("[data-share-rows]");
  var total = document.querySelector("[data-share-total]");
  if (!rows || !total) {
    return;
  }

  function format(cents) {
    return (cents / 100).toLocaleString("pt-BR", { minimumFractionDigits: 2 }) + "%";
  }

  function update() {
    // Em centésimos inteiros: somar 33,33 + 33,33 + 33,34 com frações daria 99,99999….
    var cents = 0;
    rows.querySelectorAll("[data-share-percentage]").forEach(function (input) {
      cents += Math.round((parseFloat(input.value) || 0) * 100);
    });
    var difference = 10000 - cents;
    var text = total.dataset.label + ": " + format(cents);
    if (difference) {
      var word = difference > 0 ? total.dataset.missing : total.dataset.over;
      text += " (" + word + " " + format(Math.abs(difference)) + ")";
    }
    total.textContent = text;
    total.classList.toggle("text-success-emphasis", difference === 0);
    total.classList.toggle("text-danger-emphasis", difference !== 0);
  }

  rows.addEventListener("input", update);
  rows.addEventListener("click", function (event) {
    var remove = event.target.closest("[data-share-remove]");
    if (remove) {
      remove.closest("[data-share-row]").remove();
      update();
      return;
    }
    var create = event.target.closest("[data-new-participant-button]");
    if (create) {
      document.querySelectorAll("[data-new-participant]").forEach(function (select) {
        select.removeAttribute("data-new-participant");
      });
      create
        .closest("[data-share-row]")
        .querySelector("[data-share-participant]")
        .setAttribute("data-new-participant", "");
    }
  });
  document.addEventListener("htmx:afterSettle", update);
  update();
})();
