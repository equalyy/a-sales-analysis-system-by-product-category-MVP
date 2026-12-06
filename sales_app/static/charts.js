const data = JSON.parse(document.querySelector("#report-data")?.textContent || "null");
const style = getComputedStyle(document.documentElement);
const color = (token) => style.getPropertyValue(token).trim();
const compact = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const rubles = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });

function drawComparison(canvas, type) {
  const horizontal = type === "bar";
  const values = [data.revenue, data.profit];
  const colors = [color("--chart-ink"), color("--chart-blue")];
  const datasets = ["Выручка", "Валовая прибыль"].map((label, index) => ({
    label,
    data: values[index].map((cents) => cents / 100),
    backgroundColor: colors[index],
    borderColor: colors[index],
    borderRadius: 4,
    maxBarThickness: 24,
    pointRadius: data.labels.length > 36 ? 0 : 3,
    tension: 0.22,
  }));
  const labelAxis = {
    grid: { display: false },
    ticks: {
      maxRotation: 0,
      autoSkip: true,
      callback(index) {
        const label = this.getLabelForValue(index);
        return horizontal && label.length > 18 ? label.slice(0, 17) + "…" : label;
      },
      font: { size: horizontal ? 11 : 10 },
    },
    border: { display: false },
  };
  const moneyAxis = {
    beginAtZero: true,
    grid: { color: color("--hairline") },
    border: { display: false, dash: [3, 3] },
    ticks: { maxTicksLimit: 6, maxRotation: 0, callback: (value) => compact.format(value) },
    title: { display: horizontal, text: "₽" },
  };

  const chart = new Chart(canvas, {
    type,
    data: { labels: data.labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      locale: "ru-RU",
      indexAxis: horizontal ? "y" : "x",
      interaction: { intersect: false, mode: "index", axis: horizontal ? "y" : "x" },
      scales: { x: horizontal ? moneyAxis : labelAxis, y: horizontal ? labelAxis : moneyAxis },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (context) => context.dataset.label + " · " + rubles.format(context.raw) } },
      },
    },
  });
  if (horizontal) {
    chart.options.onHover = (event, _, current) => {
      const [hit] = current.getElementsAtEventForMode(event, "nearest", { intersect: true }, false);
      canvas.style.cursor = hit ? "pointer" : "";
    };
    chart.options.onClick = (event, _, current) => {
      const [hit] = current.getElementsAtEventForMode(event, "nearest", { intersect: true }, false);
      if (hit) window.location.assign(data.urls[hit.index]);
    };
    const controls = document.querySelectorAll("[data-series]");
    controls.forEach((button) => {
      button.addEventListener("click", () => {
        const series = button.dataset.series;
        datasets.forEach((_, index) => chart.setDatasetVisibility(index, series === "both" || series === String(index)));
        controls.forEach((control) => control.setAttribute("aria-pressed", String(control === button)));
        chart.update();
      });
    });
  }
}

function drawShare(canvas) {
  const rows = [...document.querySelectorAll("[data-share-row]")];
  const entries = rows.map((row) => ({
    row,
    label: row.querySelector(".share-name").textContent,
    revenue: Number(row.dataset.revenue),
    amount: row.querySelector(".share-amount").textContent,
    percent: row.querySelector(".share-percent").textContent,
    href: row.querySelector("a")?.href,
    color: getComputedStyle(row).getPropertyValue("--slice-color").trim(),
  }));
  const centerLabel = document.querySelector(".share-center span");
  const centerAmount = document.querySelector(".share-center strong");
  const defaultLabel = centerLabel.textContent;
  const defaultAmount = centerAmount.textContent;
  let highlighted;

  function showEntry(entry) {
    highlighted?.row.classList.remove("is-highlighted");
    highlighted = entry;
    entry?.row.classList.add("is-highlighted");
    centerLabel.textContent = entry?.label ?? defaultLabel;
    centerAmount.textContent = entry?.amount ?? defaultAmount;
  }

  const chart = new Chart(canvas, {
    type: "doughnut",
    data: {
      labels: entries.map((entry) => entry.label),
      datasets: [{
        data: entries.map((entry) => entry.revenue),
        backgroundColor: entries.map((entry) => entry.color),
        borderColor: color("--white"),
        borderWidth: 3,
        hoverOffset: 6,
      }],
    },
    options: {
      cutout: "76%",
      maintainAspectRatio: false,
      animation: false,
      layout: { padding: 7 },
      onHover(event, [active]) {
        const entry = entries[active?.index];
        showEntry(entry);
        canvas.style.cursor = entry?.href ? "pointer" : "";
      },
      onClick(event, [active]) {
        const href = entries[active?.index]?.href;
        if (href) window.location.assign(href);
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label(context) {
              const { amount, percent } = entries[context.dataIndex];
              return amount + " · " + percent;
            },
          },
        },
      },
    },
  });

  canvas.addEventListener("pointerleave", () => showEntry());
  entries.forEach((entry, index) => {
    const highlight = () => {
      chart.setActiveElements(entry.revenue > 0 ? [{ datasetIndex: 0, index }] : []);
      chart.render();
      showEntry(entry);
    };
    const reset = () => {
      chart.setActiveElements([]);
      chart.render();
      showEntry();
    };
    entry.row.addEventListener("pointerenter", highlight);
    entry.row.addEventListener("pointerleave", reset);
    entry.row.addEventListener("focusin", highlight);
    entry.row.addEventListener("focusout", reset);
  });
}

if (data) {
  Chart.defaults.font.family = "Inter, system-ui, sans-serif";
  Chart.defaults.color = color("--body");
  const categoryChart = document.querySelector("#category-chart");
  const trendChart = document.querySelector("#trend-chart");
  const shareChart = document.querySelector("#share-chart");
  if (categoryChart) drawComparison(categoryChart, "bar");
  if (trendChart) drawComparison(trendChart, "line");
  if (shareChart) drawShare(shareChart);
}
