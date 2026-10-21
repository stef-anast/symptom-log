(() => {
  const canvas = document.getElementById("severity-chart");
  const data = document.getElementById("severity-data");
  if (!canvas || !data || !window.Chart) return;

  const container = document.getElementById("trend-container");
  try {
    const observations = JSON.parse(data.textContent);
    const timezone = canvas.dataset.timezone;
    const dates = new Intl.DateTimeFormat(document.documentElement.lang, {
      timeZone: timezone,
      dateStyle: "short",
      timeStyle: "short",
    });
    const sameTime = observations[0].x === observations.at(-1).x;

    container.hidden = false;
    new Chart(canvas, {
      type: "scatter",
      data: {
        datasets: [{
          data: observations,
          backgroundColor: "#0d6efd",
          pointRadius: 4,
          showLine: false,
        }],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        scales: {
          x: {
            type: "linear",
            ...(sameTime
              ? { min: observations[0].x - 60000, max: observations[0].x + 60000 }
              : {}),
            title: { display: true, text: `Recorded time (${timezone})` },
            ticks: {
              maxTicksLimit: 4,
              maxRotation: 0,
              callback: (value) => dates.format(value),
            },
          },
          y: {
            min: 1,
            max: 10,
            ticks: { stepSize: 1 },
            title: { display: true, text: "Severity (1–10)" },
          },
        },
        plugins: {
          legend: { display: false },
          tooltip: {
            callbacks: {
              title: (items) => dates.format(items[0].parsed.x),
              label: ({ raw }) => `${raw.symptom}: ${raw.y}/10`,
            },
          },
        },
      },
    });
    document.getElementById("trend-fallback").hidden = true;
    document.getElementById("trend-table").open = false;
  } catch {
    container.hidden = true;
  }
})();
