/*
 * Tracklist de um lançamento: arrastar e soltar (SortableJS) e avisos de falha.
 *
 * O servidor devolve o painel inteiro, inclusive quando recusa a mudança: a tela volta
 * sozinha ao que está gravado, sem precisar desfazer o arraste aqui.
 */
(function () {
  "use strict";

  function setup() {
    var list = document.getElementById("tracklist");
    if (!list || !list.dataset.orderUrl || !window.Sortable || window.Sortable.get(list)) {
      return;
    }
    window.Sortable.create(list, {
      handle: ".cp-drag-handle",
      draggable: ".cp-track",
      animation: 150,
      onEnd: function (event) {
        if (event.oldIndex === event.newIndex) {
          return;
        }
        var order = Array.from(list.querySelectorAll(".cp-track")).map(function (track) {
          return track.dataset.track;
        });
        // `source` = a lista: herda o CSRF do <body>.
        window.htmx.ajax("POST", list.dataset.orderUrl, {
          source: list,
          target: "#tracklist-panel",
          swap: "outerHTML",
          values: { order: order },
        });
      },
    });
  }

  // Sessão expirada, acesso retirado ou rede fora: não chega um painel novo.
  function showFailure(event) {
    var panel = document.getElementById("tracklist-panel");
    if (event.detail.successful || !panel || !panel.contains(event.detail.elt)) {
      return;
    }
    var box = document.getElementById("track-error");
    box.textContent = panel.dataset.failed;
    box.hidden = false;
  }

  setup();
  document.addEventListener("htmx:afterSettle", setup);
  document.addEventListener("htmx:historyRestore", setup);
  document.addEventListener("htmx:afterRequest", showFailure);
})();
