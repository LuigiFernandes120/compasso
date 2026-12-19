/*
 * Alternância de tema claro/escuro/automático (D-060).
 *
 * Divisão de trabalho:
 * - templates/partials/theme_init.html (script inline no <head>) aplica o tema salvo
 *   ANTES da primeira pintura, para não haver "flash" do tema errado. Ele precisa ser
 *   inline: um arquivo externo só rodaria depois que o navegador o baixasse.
 * - Este arquivo (carregado com defer) cuida do seletor no topo, acompanha a mudança
 *   de preferência do sistema e avisa o resto da página com o evento "themechange".
 *
 * Preferência guardada em localStorage["compasso-theme"]: "light" | "dark" | "auto".
 * "auto" (padrão) segue prefers-color-scheme do sistema operacional.
 */
(function () {
  "use strict";

  var STORAGE_KEY = "compasso-theme";
  var VALID = ["light", "dark", "auto"];
  var ICONS = { light: "bi-sun-fill", dark: "bi-moon-stars-fill", auto: "bi-circle-half" };
  var media = window.matchMedia("(prefers-color-scheme: dark)");

  function getPreference() {
    try {
      var stored = localStorage.getItem(STORAGE_KEY);
      return VALID.indexOf(stored) >= 0 ? stored : "auto";
    } catch (e) {
      // localStorage pode estar bloqueado (modo privado restrito): segue o sistema.
      return "auto";
    }
  }

  function resolve(preference) {
    if (preference === "auto") {
      return media.matches ? "dark" : "light";
    }
    return preference;
  }

  function apply(preference) {
    var theme = resolve(preference);
    var root = document.documentElement;
    var changed = root.getAttribute("data-bs-theme") !== theme;
    root.setAttribute("data-bs-theme", theme);
    updateControls(preference);
    if (changed) {
      // Os gráficos (Chart.js, fase 13) escutam este evento para trocar as cores.
      document.dispatchEvent(
        new CustomEvent("themechange", { detail: { theme: theme, preference: preference } })
      );
    }
  }

  function updateControls(preference) {
    var icon = document.querySelector("[data-theme-icon]");
    if (icon) {
      icon.className = "bi " + ICONS[preference];
    }
    document.querySelectorAll("[data-theme-value]").forEach(function (button) {
      var active = button.getAttribute("data-theme-value") === preference;
      button.classList.toggle("active", active);
      button.setAttribute("aria-pressed", active ? "true" : "false");
    });
  }

  function setPreference(preference) {
    try {
      localStorage.setItem(STORAGE_KEY, preference);
    } catch (e) {
      /* sem persistência possível; o tema vale só nesta página */
    }
    apply(preference);
  }

  document.addEventListener("click", function (event) {
    var button = event.target.closest("[data-theme-value]");
    if (button) {
      setPreference(button.getAttribute("data-theme-value"));
    }
  });

  // Mudou o tema do sistema: só importa para quem está em "auto".
  media.addEventListener("change", function () {
    if (getPreference() === "auto") {
      apply("auto");
    }
  });

  // Outra aba trocou o tema: acompanha.
  window.addEventListener("storage", function (event) {
    if (event.key === STORAGE_KEY) {
      apply(getPreference());
    }
  });

  apply(getPreference());
})();
