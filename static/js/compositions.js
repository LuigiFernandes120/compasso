/*
 * Telas de composição:
 * - arrastar e soltar as seções da letra (SortableJS) e enviar a nova ordem;
 * - sugestões de tags do formulário (um clique acrescenta a tag ao campo).
 */
(function () {
  "use strict";

  function setupSorting() {
    var list = document.getElementById("lyric-sections");
    if (!list || !window.Sortable || window.Sortable.get(list)) {
      return;
    }
    // Se o servidor recusar a ordem (a letra mudou em outra aba), a tela já não mostra a
    // verdade: recarregar é mais seguro do que tentar desfazer o arraste.
    list.addEventListener("htmx:afterRequest", function (event) {
      if (event.detail.pathInfo.requestPath === list.dataset.orderUrl && !event.detail.successful) {
        window.alert(list.dataset.orderError);
        window.location.reload();
      }
    });
    window.Sortable.create(list, {
      handle: ".cp-drag-handle",
      draggable: ".cp-lyric-card",
      animation: 150,
      onEnd: function (event) {
        if (event.oldIndex === event.newIndex) {
          return;
        }
        var ids = Array.from(list.querySelectorAll(".cp-lyric-card")).map(function (card) {
          return card.dataset.sectionId;
        });
        // `source` = a lista: herda o CSRF do <body> e recebe o evento de erro acima.
        window.htmx.ajax("POST", list.dataset.orderUrl, {
          source: list,
          swap: "none",
          values: { order: ids },
        });
      },
    });
  }

  function setupTagSuggestions() {
    document.querySelectorAll("[data-tag-suggestions]").forEach(function (box) {
      var input = document.querySelector(box.dataset.tagSuggestions);
      box.addEventListener("click", function (event) {
        var button = event.target.closest("[data-tag]");
        if (!button || !input) {
          return;
        }
        var tags = input.value
          .split(",")
          .map(function (tag) {
            return tag.trim();
          })
          .filter(Boolean);
        if (tags.indexOf(button.dataset.tag) === -1) {
          tags.push(button.dataset.tag);
        }
        input.value = tags.join(", ");
      });
    });
  }

  // Com as abas rolando na horizontal, a ativa pode estar fora da vista (a última, por
  // exemplo): a lista rola até ela, sem mexer na rolagem da página.
  function showActiveTab() {
    var active = document.querySelector("#composition-tabs > .nav-tabs .nav-link.active");
    if (!active) {
      return;
    }
    var list = active.closest(".nav-tabs");
    var item = active.parentElement;
    if (item.offsetLeft + item.offsetWidth > list.scrollLeft + list.clientWidth) {
      list.scrollLeft = item.offsetLeft + item.offsetWidth - list.clientWidth;
    } else if (item.offsetLeft < list.scrollLeft) {
      list.scrollLeft = item.offsetLeft;
    }
  }

  // Formulário que cria itens em sequência (seções da letra): fica pronto para o próximo.
  document.body.addEventListener("htmx:afterRequest", function (event) {
    if (event.detail.successful && event.detail.elt.hasAttribute("data-reset-after-send")) {
      event.detail.elt.reset();
    }
  });

  setupTagSuggestions();
  setupSorting();
  showActiveTab();
  document.body.addEventListener("htmx:afterSettle", showActiveTab);
  // A aba da letra pode chegar depois, por HTMX, ou voltar pelo histórico do navegador.
  document.body.addEventListener("htmx:afterSettle", setupSorting);
  document.body.addEventListener("htmx:historyRestore", setupSorting);
})();
