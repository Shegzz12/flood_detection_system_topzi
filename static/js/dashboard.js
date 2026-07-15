(() => {
  const POLL_MS = 5000;
  // Flood level scale, taken from how the ESP8266 firmware itself classifies
  // the model's output (see the display logic in the .ino): 0-1 = No
  // tendency, 2 = Medium tendency, 3 = High tendency, 4-5 = Flood alert.
  // Update these two constants together if the model's classes ever change.
  const MAX_LEVEL = 5;
  const LEVEL_LABELS = {
    0: "No tendency",
    1: "No tendency",
    2: "Medium tendency",
    3: "High tendency",
    4: "Flood alert",
    5: "Flood alert",
  };

  const el = (id) => document.getElementById(id);
  const connDot = el("conn-dot");
  const connText = el("conn-text");

  let historyChart = null;

  function setConnection(ok) {
    connDot.classList.remove("live", "down");
    connDot.classList.add(ok ? "live" : "down");
    connText.textContent = ok ? "Live" : "Connection lost";
  }

  function setGauge(level) {
    const gaugeCard = document.querySelector(".gauge-card");
    const waterRect = el("water-rect");
    const wave = el("water-wave");
    const label = el("gauge-level-label");
    const numEl = el("flood-level-num");

    gaugeCard.classList.remove("level-alert", "level-severe");

    if (level === null || level === undefined || level === -1) {
      numEl.textContent = "–";
      label.textContent = "No model";
      waterRect.setAttribute("y", "280");
      waterRect.setAttribute("height", "0");
      wave.setAttribute("d", "M30,280 Q60,275 90,280 T150,280");
      return;
    }

    const clamped = Math.max(0, Math.min(level, MAX_LEVEL));
    const tankTop = 20, tankBottom = 280, tankHeight = tankBottom - tankTop;
    const fillHeight = (clamped / MAX_LEVEL) * tankHeight;
    const y = tankBottom - fillHeight;

    waterRect.setAttribute("y", y.toFixed(1));
    waterRect.setAttribute("height", fillHeight.toFixed(1));
    wave.setAttribute("d", `M30,${y.toFixed(1)} Q60,${(y - 4).toFixed(1)} 90,${y.toFixed(1)} T150,${y.toFixed(1)}`);

    numEl.textContent = level;
    label.textContent = LEVEL_LABELS[clamped] ?? `Level ${level}`;

    if (clamped === 2 || clamped === 3) gaugeCard.classList.add("level-alert");
    if (clamped >= 4) gaugeCard.classList.add("level-severe");
  }

  function sparkline(containerId, values) {
    const container = el(containerId);
    if (!container || values.length < 2) return;
    const w = 100, h = 34;
    const min = Math.min(...values), max = Math.max(...values);
    const range = max - min || 1;
    const step = w / (values.length - 1);
    const points = values.map((v, i) => {
      const x = i * step;
      const y = h - ((v - min) / range) * h;
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    });
    container.innerHTML = `<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="none"><path d="M${points.join(" L")}" /></svg>`;
  }

  function renderLatest(data) {
    if (!data || data.timestamp === null || data.timestamp === undefined) return;

    el("stat-temp").textContent = Number(data.temperature).toFixed(1);
    el("stat-humidity").textContent = Number(data.humidity).toFixed(1);
    el("stat-soil").textContent = Number(data.soil_moisture).toFixed(1);
    el("stat-rain").textContent = Number(data.rain) > 0 ? "Yes" : "No";
    el("last-updated").textContent = `Last packet · ${data.timestamp}`;

    setGauge(Number(data.flood_level));
  }

  function renderLog(rows) {
    const body = el("log-body");
    if (!rows.length) {
      body.innerHTML = `<tr><td colspan="6" class="log-empty">No readings logged yet.</td></tr>`;
      return;
    }
    const recent = rows.slice().reverse().slice(0, 12);
    body.innerHTML = recent
      .map(
        (r) => `<tr>
          <td>${r.timestamp}</td>
          <td>${Number(r.temperature).toFixed(1)}</td>
          <td>${Number(r.humidity).toFixed(1)}</td>
          <td>${Number(r.soil_moisture).toFixed(1)}</td>
          <td>${Number(r.rain) > 0 ? "Yes" : "No"}</td>
          <td>${r.flood_level}</td>
        </tr>`
      )
      .join("");
  }

  function renderHistoryChart(rows) {
    const labels = rows.map((r) => r.timestamp);
    const datasets = [
      { key: "temperature", label: "Temperature (°C)", color: "#E8A33D" },
      { key: "humidity", label: "Humidity (%)", color: "#3FA9A0" },
      { key: "soil_moisture", label: "Soil moisture (%)", color: "#7FD8CE" },
      { key: "flood_level", label: "Flood level", color: "#E8604C" },
    ];

    const ctx = el("historyChart").getContext("2d");

    if (historyChart) {
      historyChart.data.labels = labels;
      historyChart.data.datasets.forEach((ds, i) => {
        ds.data = rows.map((r) => r[datasets[i].key]);
      });
      historyChart.update("none");
      return;
    }

    historyChart = new Chart(ctx, {
      type: "line",
      data: {
        labels,
        datasets: datasets.map((d) => ({
          label: d.label,
          data: rows.map((r) => r[d.key]),
          borderColor: d.color,
          backgroundColor: d.color,
          tension: 0.35,
          pointRadius: 0,
          borderWidth: 2,
        })),
      },
      options: {
        responsive: true,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: {
            labels: { color: "#EAF2F0", font: { family: "IBM Plex Mono", size: 11 }, boxWidth: 12 },
          },
        },
        scales: {
          x: { ticks: { color: "#4C6567", maxTicksLimit: 8, font: { size: 10 } }, grid: { color: "#223A41" } },
          y: { ticks: { color: "#4C6567", font: { size: 10 } }, grid: { color: "#223A41" } },
        },
      },
    });
  }

  async function poll() {
    try {
      const [latestRes, historyRes] = await Promise.all([
        fetch("/api/latest_data"),
        fetch("/api/history?limit=200"),
      ]);
      if (!latestRes.ok || !historyRes.ok) throw new Error("bad response");

      const latest = await latestRes.json();
      const history = await historyRes.json();

      setConnection(true);
      renderLatest(latest);
      renderLog(history);
      renderHistoryChart(history);
      el("history-count").textContent = history.length;

      if (history.length > 1) {
        sparkline("spark-temp", history.map((r) => Number(r.temperature)));
        sparkline("spark-humidity", history.map((r) => Number(r.humidity)));
        sparkline("spark-soil", history.map((r) => Number(r.soil_moisture)));
        sparkline("spark-rain", history.map((r) => Number(r.rain)));
      }
    } catch (e) {
      setConnection(false);
    }
  }

  el("refresh-btn").addEventListener("click", poll);
  poll();
  setInterval(poll, POLL_MS);
})();
