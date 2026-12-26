/*
 * Gráficos do painel (Chart.js).
 *
 * Cada [data-chart] traz a URL dos seus dados. Quando um filtro muda, o HTMX troca o
 * bloco inteiro; aqui os gráficos antigos são destruídos e os novos, carregados. As cores
 * vêm das variáveis CSS, então o tema claro e o escuro usam tons próprios.
 */
(function () {
  "use strict";

  var number = new Intl.NumberFormat("pt-BR");
  var compact = new Intl.NumberFormat("pt-BR", { notation: "compact", maximumFractionDigits: 1 });
  // Valores em dinheiro chegam com `currency` e como texto ("850.00").
  var money = {};
  function formatter(currency) {
    if (!currency) {
      return number;
    }
    money[currency] =
      money[currency] ||
      new Intl.NumberFormat("pt-BR", { style: "currency", currency: currency });
    return money[currency];
  }
  var SERIES = 5;
  // Além da cor, cada série tem um marcador próprio.
  var POINTS = ["circle", "rect", "triangle", "rectRot", "star"];
  var charts = new Map(); // cartão → Chart

  function css(name) {
    return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  }

  // Recebe um gráfico pronto ou a configuração de um novo: os dois têm `data` e `options`.
  function paint(chart) {
    var text = css("--bs-secondary-color");
    var grid = css("--bs-border-color");
    var surface = css("--cp-surface");
    chart.data.datasets.forEach(function (dataset, index) {
      if (dataset.colors) {
        // Um tom por fatia; a borda da cor do cartão separa as vizinhas.
        dataset.backgroundColor = dataset.colors.map(function (name) {
          return css("--cp-chart-" + name);
        });
        dataset.borderColor = surface;
        return;
      }
      var color = css("--cp-chart-" + ((index % SERIES) + 1));
      dataset.borderColor = color;
      dataset.backgroundColor = color;
      dataset.pointBackgroundColor = color;
      dataset.pointBorderColor = POINTS[index % SERIES] === "star" ? color : surface;
    });
    // A rosca não tem eixos.
    ["x", "y"].forEach(function (axis) {
      var scale = chart.options.scales && chart.options.scales[axis];
      if (!scale) {
        return;
      }
      scale.ticks.color = text;
      scale.grid.color = grid;
      scale.border.color = grid;
    });
    var plugins = chart.options.plugins;
    plugins.legend.labels.color = css("--bs-body-color");
    // Dica com as cores invertidas do tema: destaca-se nos dois.
    plugins.tooltip.backgroundColor = css("--bs-body-color");
    plugins.tooltip.titleColor = plugins.tooltip.bodyColor = css("--bs-body-bg");
  }

  function doughnut(data) {
    return {
      type: "doughnut",
      data: {
        labels: data.labels,
        datasets: data.datasets.map(function (dataset) {
          return {
            label: dataset.label,
            data: dataset.data.map(Number), // a rosca soma os valores, que chegam como texto
            colors: dataset.colors,
            borderWidth: 2,
          };
        }),
      },
      options: {
        maintainAspectRatio: false,
        cutout: "62%",
        animation: animation(),
        plugins: {
          legend: { display: true, position: "right", labels: { usePointStyle: true } },
          tooltip: {
            callbacks: {
              label: function (item) {
                return item.label + ": " + formatter(data.currency).format(item.raw);
              },
            },
          },
        },
      },
    };
  }

  function animation() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches
      ? false
      : { duration: 300 };
  }

  function config(data) {
    if (data.type === "doughnut") {
      return doughnut(data);
    }
    // "bar" é deitada (nomes longos); "column", em pé (meses).
    var lying = data.type === "bar";
    var bar = lying || data.type === "column";
    var value = lying ? "x" : "y";
    var category = lying ? "y" : "x";
    var scales = {};
    scales[value] = {
      beginAtZero: true,
      grid: {},
      border: { display: false },
      ticks: {
        maxTicksLimit: 6,
        precision: 0,
        callback: function (tick) {
          return compact.format(tick);
        },
      },
    };
    scales[category] = { grid: { display: false }, border: {}, ticks: { maxRotation: 0 } };
    if (!lying) {
      scales[category].ticks.autoSkipPadding = 16;
    }
    return {
      type: bar ? "bar" : "line",
      data: {
        labels: data.labels,
        datasets: data.datasets.map(function (dataset, index) {
          return bar
            ? { label: dataset.label, data: dataset.data, borderRadius: 4, maxBarThickness: 24 }
            : {
                label: dataset.label,
                data: dataset.data,
                borderWidth: 2,
                pointRadius: data.labels.length > 60 ? 2 : 4,
                pointHoverRadius: 6,
                pointStyle: POINTS[index % SERIES],
                // Período sem registro interrompe a linha (D-043).
                spanGaps: false,
              };
        }),
      },
      options: {
        indexAxis: lying ? "y" : "x",
        maintainAspectRatio: false,
        animation: animation(),
        interaction: { mode: "index", axis: category, intersect: false },
        scales: scales,
        plugins: {
          legend: {
            display: data.datasets.length > 1,
            position: "bottom",
            labels: { usePointStyle: true },
          },
          tooltip: {
            usePointStyle: true,
            callbacks: {
              label: function (item) {
                return item.dataset.label + ": " + formatter(data.currency).format(item.raw);
              },
            },
          },
        },
      },
    };
  }

  // textContent, e nunca innerHTML: títulos de músicas são texto das pessoas.
  function cell(row, tag, text, end) {
    var element = document.createElement(tag);
    element.textContent = text;
    if (end) {
      element.className = "text-end";
    }
    row.appendChild(element);
    return element;
  }

  function fillTable(table, data) {
    var head = table.createTHead().insertRow();
    cell(head, "th", table.dataset.heading).scope = "col";
    data.datasets.forEach(function (dataset) {
      cell(head, "th", dataset.label, true).scope = "col";
    });
    var body = table.createTBody();
    data.labels.forEach(function (label, index) {
      var row = body.insertRow();
      cell(row, "th", label).scope = "row";
      data.datasets.forEach(function (dataset) {
        var value = dataset.data[index];
        cell(row, "td", value === null ? "—" : formatter(data.currency).format(value), true);
      });
    });
  }

  function show(card, data) {
    var area = card.querySelector("[data-chart-area]");
    card.querySelector("[data-chart-title]").textContent = data.title;
    if (data.empty) {
      area.hidden = true;
      card.querySelector("[data-chart-empty]").hidden = false;
      return;
    }
    var canvas = area.querySelector("canvas");
    canvas.setAttribute("aria-label", data.title);
    // As cores entram antes de criar: mudá-las com a animação inicial em curso deixaria
    // barras e marcadores nas cores padrão do Chart.js.
    var settings = config(data);
    paint(settings);
    charts.set(card, new window.Chart(canvas, settings));
    var details = card.querySelector("[data-chart-details]");
    fillTable(details.querySelector("table"), data);
    details.hidden = false;
  }

  function load(card) {
    card.dataset.loaded = "1";
    fetch(card.dataset.chart, { headers: { Accept: "application/json" } })
      .then(function (response) {
        // Sessão expirada redireciona para o login, que não é JSON: cai no catch.
        if (!response.ok) {
          throw new Error(response.status);
        }
        return response.json();
      })
      .then(function (data) {
        // Outro filtro pode ter trocado o cartão enquanto os dados vinham.
        if (card.isConnected) {
          show(card, data);
        }
      })
      .catch(function () {
        card.querySelector("[data-chart-area]").hidden = true;
        card.querySelector("[data-chart-error]").hidden = false;
      });
  }

  function refresh() {
    charts.forEach(function (chart, card) {
      if (!card.isConnected) {
        chart.destroy();
        charts.delete(card);
      }
    });
    document.querySelectorAll("[data-chart]:not([data-loaded])").forEach(load);
  }

  document.addEventListener("themechange", function () {
    charts.forEach(function (chart) {
      paint(chart);
      // Não use update("none"): barras e pontos já animados ficariam nas cores antigas.
      chart.update();
    });
  });
  document.addEventListener("htmx:afterSettle", refresh);

  // Busca de músicas: filtra a lista na própria página, sem acentos nem caixa.
  function fold(text) {
    return text
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  }

  var search = document.querySelector("[data-track-search]");
  if (search) {
    search.addEventListener("input", function () {
      var term = fold(search.value.trim());
      document.querySelectorAll("[data-track-option]").forEach(function (option) {
        option.hidden = fold(option.textContent).indexOf(term) < 0;
      });
    });
    // O campo não é um filtro: sem isto, sair dele recarregaria os gráficos.
    search.addEventListener("change", function (event) {
      event.stopPropagation();
    });
    search.addEventListener("keydown", function (event) {
      if (event.key === "Enter") {
        event.preventDefault();
      }
    });
  }

  refresh();
})();
