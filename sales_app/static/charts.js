const data = JSON.parse(document.querySelector("#report-data")?.textContent || "null");
const style = getComputedStyle(document.documentElement);
const color = (token) => style.getPropertyValue(token).trim();
const palette = ["--chart-ink", "--chart-blue", "--chart-slate", "--chart-pale"].map(color);
const compact = new Intl.NumberFormat("ru-RU", { notation: "compact", maximumFractionDigits: 1 });
const rubles = new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" });

function drawComparison(canvas, type) {
  const line = type === "line";
  const values = [data.revenue, data.profit];
  const datasets = ["Выручка", "Валовая прибыль"].map((label, index) => ({
    label,
    data: values[index].map((cents) => cents / 100),
    backgroundColor: palette[index],
    borderColor: palette[index],
    borderRadius: 4,
    maxBarThickness: 26,
    pointRadius: data.labels.length > 36 ? 0 : 3,
    tension: 0.22,
  }));

  new Chart(canvas, {
    type,
    data: { labels: data.labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      locale: "ru-RU",
      interaction: { intersect: false, mode: "index" },
      scales: {
        x: {
          grid: { display: false },
          ticks: { maxRotation: 0, autoSkip: true, font: { size: 10 } },
          border: { display: false },
        },
        y: {
          beginAtZero: true,
          grid: { color: color("--hairline") },
          border: { display: false, dash: [3, 3] },
          ticks: { maxTicksLimit: line ? 6 : 5, callback: (value) => compact.format(value) },
        },
      },
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (context) => context.dataset.label + " · " + rubles.format(context.parsed.y) } },
      },
    },
  });
}

function drawShare(canvas) {
  const labels = [...data.labels];
  const values = [...data.revenue];
  const colors = labels.map((_, index) => palette[index % palette.length]);
  if (data.remainder > 0) {
    labels.push("Скрытые категории");
    values.push(data.remainder);
    colors.push(color("--hairline-strong"));
  }
  new Chart(canvas, {
    type: "doughnut",
    data: { labels, datasets: [{ data: values, backgroundColor: colors, borderWidth: 3, borderRadius: 4 }] },
    options: {
      cutout: "74%",
      maintainAspectRatio: false,
      animation: false,
      plugins: {
        legend: { display: false },
        tooltip: { callbacks: { label: (context) => context.label + " · " + rubles.format(context.parsed / 100) } },
      },
    },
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
