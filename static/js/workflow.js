/*
 * Etapas e tarefas:
 * - modal de mudança de etapa, preenchido pelo passo clicado;
 * - alternância Lista | Kanban, lembrada em localStorage;
 * - modal de tarefa, com conteúdo vindo por HTMX;
 * - arrastar e soltar do Kanban (SortableJS).
 */
(function () {
  "use strict";

  var VIEW_KEY = "compasso-task-view";

  // --- Etapa -------------------------------------------------------------------------
  document.addEventListener("show.bs.modal", function (event) {
    if (event.target.id !== "stage-modal" || !event.relatedTarget) {
      return;
    }
    var step = event.relatedTarget;
    event.target.querySelector("[name=stage]").value = step.dataset.stage;
    event.target.querySelector("[data-stage-target]").textContent = step.dataset.stageLabel;
  });

  // --- Lista | Kanban ----------------------------------------------------------------
  function currentView() {
    return localStorage.getItem(VIEW_KEY) === "kanban" ? "kanban" : "list";
  }

  // O atributo fica no <html>: sobrevive às trocas do painel, e o CSS esconde a outra visão.
  function applyView() {
    var view = currentView();
    document.documentElement.dataset.tasks = view;
    document.querySelectorAll("button[data-task-view]").forEach(function (button) {
      var active = button.dataset.taskView === view;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", active);
    });
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-task-view]");
    if (button) {
      localStorage.setItem(VIEW_KEY, button.dataset.taskView);
      applyView();
    }
  });

  // --- Modal de tarefa ---------------------------------------------------------------
  function taskModal() {
    var element = document.getElementById("task-modal");
    return element && window.bootstrap.Modal.getOrCreateInstance(element);
  }

  // O Bootstrap ignora `hide()` enquanto o modal ainda está abrindo. Se a resposta chegar
  // antes, o pedido fica anotado e é cumprido quando a abertura termina.
  var closeWhenShown = false;

  document.addEventListener("htmx:afterSwap", function (event) {
    if (event.detail.target.id === "task-modal-content") {
      closeWhenShown = false;
      taskModal().show();
    }
  });

  document.addEventListener("shown.bs.modal", function (event) {
    if (event.target.id === "task-modal" && closeWhenShown) {
      closeWhenShown = false;
      taskModal().hide();
    }
  });

  document.addEventListener("tasksChanged", function () {
    var modal = taskModal();
    if (modal) {
      closeWhenShown = true;
      modal.hide();
    }
  });

  // --- Erros -------------------------------------------------------------------------
  function showError(xhr) {
    var panel = document.getElementById("tasks-panel");
    var box = document.getElementById("task-error");
    if (!panel || !box) {
      return;
    }
    // Só o 400 traz uma mensagem pronta; os demais devolvem uma página de erro inteira.
    var text = panel.dataset.failed;
    if (xhr.status === 400) {
      text = xhr.responseText;
    } else if (xhr.status === 403 || xhr.status === 404) {
      text = panel.dataset.forbidden;
    }
    box.textContent = text;
    box.hidden = false;
  }

  document.addEventListener("htmx:afterRequest", function (event) {
    var element = event.detail.elt;
    if (event.detail.successful || !element.closest("#tasks-panel")) {
      return;
    }
    showError(event.detail.xhr);
    if (element.matches("select[name=status]")) {
      // Volta ao valor que veio do servidor.
      element.value = element.querySelector("option[selected]").value;
    }
    if (element.undoMove) {
      element.undoMove();
    }
  });

  // --- Kanban ------------------------------------------------------------------------
  function sendMove(event) {
    var card = event.item;
    var column = event.to;
    if (event.from === column && event.oldIndex === event.newIndex) {
      return;
    }
    card.undoMove = function () {
      delete card.undoMove;
      card.remove();
      event.from.insertBefore(card, event.from.children[event.oldIndex] || null);
    };
    var order = Array.from(column.querySelectorAll(".cp-task-card")).map(function (item) {
      return item.dataset.task;
    });
    // `source` = o cartão: herda o CSRF do <body> e recebe os eventos de erro acima.
    window.htmx.ajax("POST", card.dataset.moveUrl, {
      source: card,
      swap: "none",
      values: { status: column.dataset.status, order: order },
    });
  }

  function setupKanban() {
    document.querySelectorAll(".cp-kanban-cards").forEach(function (column) {
      if (!window.Sortable || window.Sortable.get(column)) {
        return;
      }
      window.Sortable.create(column, {
        group: "board-" + column.dataset.board,
        draggable: ".cp-task-card",
        // Cartões que a pessoa não pode mover ficam parados, mas servem de referência.
        filter: "[data-locked]",
        preventOnFilter: false,
        animation: 150,
        onEnd: sendMove,
      });
    });
  }

  function setup() {
    applyView();
    setupKanban();
  }

  setup();
  // O painel é trocado a cada mudança, e a aba pode chegar depois ou voltar pelo histórico.
  document.addEventListener("htmx:afterSettle", setup);
  document.addEventListener("htmx:historyRestore", setup);
})();
