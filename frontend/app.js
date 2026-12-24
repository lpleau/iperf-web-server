if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js");
}

function mbps(value) {
  if (value === null || value === undefined) return "-";
  return `${value} Mbps`;
}

function testCard(test) {
  const card = document.createElement("div");
  card.className = "test-card";
  card.innerHTML = `
    <div class="test-head">
      <strong>${test.agent || "(server-side only)"}</strong>
      <span class="status">${test.status}</span>
    </div>
    <div class="muted">${test.server} · ${test.protocol} · ${test.duration_seconds ?? "-"}s · ${test.timestamp}</div>
    <div>
      <span class="throughput">${mbps(test.client_mbps)}</span>
      <span class="muted">client</span>
      &nbsp;·&nbsp;
      <span class="throughput">${mbps(test.server_mbps)}</span>
      <span class="muted">server</span>
    </div>
  `;
  return card;
}

async function update() {
  try {
    const [testsResponse, agentsResponse] = await Promise.all([
      fetch("/api/tests"),
      fetch("/api/agents"),
    ]);
    const { tests } = await testsResponse.json();
    const { agents } = await agentsResponse.json();

    const history = document.getElementById("history");
    const agentsEl = document.getElementById("agents");
    history.innerHTML = "";
    agentsEl.innerHTML = "";

    if (tests.length === 0) {
      history.innerHTML = '<div class="empty">No Tests recorded yet</div>';
    } else {
      for (const test of tests) history.appendChild(testCard(test));
    }

    if (agents.length === 0) {
      agentsEl.innerHTML = '<div class="empty">No client agents registered yet</div>';
    } else {
      for (const agent of agents) {
        const el = document.createElement("div");
        el.className = "test-card";
        el.textContent = agent.name;
        agentsEl.appendChild(el);
      }
    }
  } catch (error) {
    console.error("update failed", error);
  }
}

update();
setInterval(update, 2000);