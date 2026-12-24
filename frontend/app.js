if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js");
}

const STATUS_LABELS = {
  pending: "queued",
  in_progress: "running",
  completed: "completed",
  failed: "failed",
};

// One definition of "still running", shared by every status-dependent branch.
const LIVE_STATUSES = new Set(["pending", "in_progress"]);

// Comparison view state: which pane is shown, and which device/server the
// timeline is filtered by. Kept at module level so the 2s poll re-renders
// without resetting what the user is looking at.
let activeView = "server-client";
let timelineMode = "agent";
let timelineValue = "";

const compareData = {
  serverClient: [],
  agents: [],
  timeline: [],
  agentNames: [],
  servers: [],
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function mbps(value) {
  if (value === null || value === undefined) return "-";
  return `${value} Mbps`;
}

// One throughput number plus its muted label: the shared shape of every
// comparison card's number line.
function numSpan(value, label) {
  const frag = document.createDocumentFragment();
  frag.appendChild(el("span", "throughput", mbps(value)));
  frag.appendChild(el("span", "muted", label));
  return frag;
}

function testCard(test) {
  // Built with textContent, never innerHTML: agent names and server labels
  // come from the network and must not be interpreted as markup.
  const card = el("div", "test-card");

  const head = el("div", "test-head");
  head.appendChild(el("strong", null, test.agent || "(server-side only)"));
  head.appendChild(
    el(
      "span",
      `status status-${test.status}`,
      STATUS_LABELS[test.status] ?? test.status
    )
  );
  card.appendChild(head);

  // Pending/in-progress rows have no timestamp yet; the status badge carries
  // the live state instead.
  const meta = `${test.server} · ${test.protocol} · ${test.duration_seconds ?? "-"}s`;
  card.appendChild(
    el("div", "muted", test.timestamp ? `${meta} · ${test.timestamp}` : meta)
  );

  const hasResult =
    (test.client_mbps !== null && test.client_mbps !== undefined) ||
    (test.server_mbps !== null && test.server_mbps !== undefined);
  if (hasResult) {
    const numbers = el("div");
    numbers.appendChild(numSpan(test.client_mbps, " client-side"));
    numbers.appendChild(document.createTextNode(" · "));
    numbers.appendChild(numSpan(test.server_mbps, " server-side"));
    card.appendChild(numbers);
  } else if (LIVE_STATUSES.has(test.status)) {
    card.appendChild(el("div", "muted", "waiting for result"));
  }

  return card;
}

function fillSelect(select, values, emptyLabel) {
  // Rebuild the options but keep the user's choice across polls when it is
  // still valid, so the picker does not jump under them every couple seconds.
  const previous = select.value;
  select.replaceChildren();
  if (values.length === 0) {
    const option = el("option", null, emptyLabel);
    option.value = "";
    select.appendChild(option);
    return;
  }
  for (const value of values) {
    const option = el("option", null, value);
    option.value = value;
    select.appendChild(option);
  }
  select.value = values.includes(previous) ? previous : values[0];
}

async function triggerTest(event) {
  event.preventDefault();
  const payload = {
    agent: document.getElementById("trigger-agent").value,
    server: document.getElementById("trigger-server").value,
    protocol: document.getElementById("trigger-protocol").value,
    duration_seconds: Number(document.getElementById("trigger-duration").value),
  };
  const message = document.getElementById("trigger-message");
  try {
    const response = await fetch("/api/tests/trigger", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    // A non-JSON error body (proxy, gateway) must not masquerade as
    // "collector unreachable": parse defensively and fall back to the status.
    const body = await response.json().catch(() => null);
    // Error text comes from the network: set via textContent, never markup.
    if (response.ok) {
      message.textContent = `Test queued: ${payload.agent} → ${payload.server}`;
      message.className = "trigger-ok";
      update();
    } else {
      message.textContent =
        (body && body.error) || `trigger failed (${response.status})`;
      message.className = "trigger-error";
    }
  } catch (error) {
    message.textContent = "collector unreachable";
    message.className = "trigger-error";
    console.error("trigger failed", error);
  }
}

// --- Comparison views -----------------------------------------------------
// The three settled comparisons of the platform spec, rendered from the
// collector's comparison reads. All DOM is built with textContent.

function deltaText(client, server) {
  if (client === null || client === undefined) return null;
  if (server === null || server === undefined) return "server-side pending";
  const delta = Math.round((client - server) * 10) / 10;
  return `Δ ${delta >= 0 ? "+" : ""}${delta} Mbps`;
}

function comparisonRow(entry) {
  const card = el("div", "test-card");
  const head = el("div", "test-head");
  head.appendChild(el("strong", null, entry.agent));
  head.appendChild(el("span", "muted", `${entry.server} · ${entry.protocol}`));
  card.appendChild(head);
  card.appendChild(
    el("div", "muted", `${entry.duration_seconds ?? "-"}s · ${entry.timestamp ?? "-"}`)
  );

  const numbers = el("div", "compare-numbers");
  numbers.appendChild(numSpan(entry.client_mbps, " client"));
  numbers.appendChild(document.createTextNode(" vs "));
  numbers.appendChild(numSpan(entry.server_mbps, " server"));
  const delta = deltaText(entry.client_mbps, entry.server_mbps);
  if (delta) numbers.appendChild(el("span", "muted", ` · ${delta}`));
  card.appendChild(numbers);
  return card;
}

function agentCompareCard(entry) {
  const card = el("div", "test-card");
  const head = el("div", "test-head");
  head.appendChild(el("strong", null, entry.agent));
  head.appendChild(el("span", "muted", `${entry.completed_tests} completed`));
  card.appendChild(head);

  const numbers = el("div", "compare-numbers");
  numbers.appendChild(numSpan(entry.latest_client_mbps, " latest"));
  numbers.appendChild(document.createTextNode(" · "));
  numbers.appendChild(numSpan(entry.best_client_mbps, " best"));
  numbers.appendChild(document.createTextNode(" · "));
  numbers.appendChild(numSpan(entry.average_client_mbps, " avg"));
  card.appendChild(numbers);
  return card;
}

function timelineEntry(entry, scale) {
  const card = el("div", "test-card");
  const head = el("div", "test-head");
  const label = entry.timestamp
    ? `${entry.timestamp} · ${entry.protocol} · ${entry.duration_seconds ?? "-"}s`
    : `${STATUS_LABELS[entry.status] ?? entry.status} · ${entry.protocol}`;
  head.appendChild(el("span", "muted", label));
  head.appendChild(
    el("span", `status status-${entry.status}`, STATUS_LABELS[entry.status] ?? entry.status)
  );
  card.appendChild(head);

  // Bar over whichever end of the measurement exists; client-side first.
  const value = entry.client_mbps ?? entry.server_mbps;
  const isClient = entry.client_mbps !== null && entry.client_mbps !== undefined;
  if (value !== null && value !== undefined) {
    const bar = el("div", "bar");
    const fill = el("div", "bar-fill");
    fill.style.width = `${Math.max(2, Math.round((value / scale) * 100))}%`;
    bar.appendChild(fill);
    card.appendChild(bar);
    const numbers = el("div", "compare-numbers");
    numbers.appendChild(numSpan(value, isClient ? " client" : " server"));
    card.appendChild(numbers);
  } else {
    // Failed Tests will never produce a result; queued/running ones may
    // still be waiting for one.
    card.appendChild(
      el(
        "div",
        "muted",
        LIVE_STATUSES.has(entry.status) ? "waiting for result" : "no result recorded"
      )
    );
  }
  return card;
}

// Fetch the timeline for the current filter. The picker handlers and the
// poll both route through here, so a new selection shows its own Tests
// right away instead of the previous device's for up to one poll cycle.
async function fetchTimeline() {
  if (!timelineValue) {
    compareData.timeline = [];
    return;
  }
  const response = await fetch(
    `/api/comparisons/timeline?${timelineMode}=${encodeURIComponent(timelineValue)}`
  );
  compareData.timeline = (await response.json()).comparisons;
}

// Fetch + re-render, used by the picker handlers so the pane updates the
// moment the user switches device or server.
async function applyTimelineFilter() {
  try {
    await fetchTimeline();
  } catch (error) {
    console.error("timeline fetch failed", error);
  }
  renderComparison();
}

function renderTimelinePane(container) {
  // Controls: which dimension to filter by, and which device/server.
  const controls = el("div", "timeline-controls");
  const toggle = el("div", "segmented");
  for (const mode of ["agent", "server"]) {
    const button = el("button", "segment", mode === timelineMode ? "segment active" : "segment");
    button.type = "button";
    button.textContent = mode === "agent" ? "Device" : "Server";
    button.addEventListener("click", () => {
      if (timelineMode === mode) return;
      timelineMode = mode;
      // Seed the new mode's first value now; the fetch goes out immediately
      // instead of waiting for the next poll.
      const values =
        timelineMode === "agent" ? compareData.agentNames : compareData.servers;
      timelineValue = values[0] ?? "";
      applyTimelineFilter();
    });
    toggle.appendChild(button);
  }
  controls.appendChild(toggle);

  const select = el("select", "timeline-select");
  const values =
    timelineMode === "agent"
      ? compareData.agentNames
      : compareData.servers;
  fillSelect(select, values, timelineMode === "agent" ? "No agents registered" : "No servers configured");
  select.addEventListener("change", () => {
    timelineValue = select.value;
    applyTimelineFilter();
  });
  controls.appendChild(select);
  container.appendChild(controls);

  const list = compareData.timeline;
  if (!timelineValue) {
    container.appendChild(el("div", "empty", "Nothing to plot yet"));
    return;
  }
  if (list.length === 0) {
    container.appendChild(el("div", "empty", "No Tests recorded for this yet"));
    return;
  }
  const scale = Math.max(
    1,
    ...list.map((entry) => entry.client_mbps ?? entry.server_mbps ?? 0)
  );
  const timeline = el("div", "timeline");
  for (const entry of list) timeline.appendChild(timelineEntry(entry, scale));
  container.appendChild(timeline);
}

function renderComparison() {
  const pane = document.getElementById("compare-pane");
  pane.replaceChildren();

  for (const button of document.querySelectorAll(".tab")) {
    const selected = button.dataset.view === activeView;
    button.classList.toggle("active", selected);
    button.setAttribute("aria-selected", String(selected));
  }

  if (activeView === "server-client") {
    if (compareData.serverClient.length === 0) {
      pane.appendChild(el("div", "empty", "No completed Tests with results yet"));
      return;
    }
    for (const entry of compareData.serverClient) pane.appendChild(comparisonRow(entry));
  } else if (activeView === "agents") {
    if (compareData.agents.length === 0) {
      pane.appendChild(el("div", "empty", "No client agents registered yet"));
      return;
    }
    for (const entry of compareData.agents) pane.appendChild(agentCompareCard(entry));
  } else {
    renderTimelinePane(pane);
  }
}

async function update() {
  try {
    const requests = [
      fetch("/api/tests"),
      fetch("/api/agents"),
      fetch("/api/servers"),
      fetch("/api/comparisons/server-client"),
      fetch("/api/comparisons/agents"),
    ];
    const [
      testsResponse,
      agentsResponse,
      serversResponse,
      serverClientResponse,
      agentCompareResponse,
    ] = await Promise.all(requests);

    const { tests } = await testsResponse.json();
    const { agents } = await agentsResponse.json();
    const { servers } = await serversResponse.json();
    compareData.serverClient = (await serverClientResponse.json()).comparisons;
    compareData.agents = (await agentCompareResponse.json()).comparisons;
    compareData.agentNames = agents.map((agent) => agent.name);
    compareData.servers = servers;

    // The timeline filter must stay valid against the loaded lists: seed
    // or repair it here, then fetch now rather than waiting for a poll.
    const values =
      timelineMode === "agent" ? compareData.agentNames : compareData.servers;
    if (!timelineValue || !values.includes(timelineValue)) {
      timelineValue = values[0] ?? "";
    }
    await fetchTimeline();

    const history = document.getElementById("history");
    const agentsEl = document.getElementById("agents");
    history.replaceChildren();
    agentsEl.replaceChildren();

    if (tests.length === 0) {
      history.appendChild(el("div", "empty", "No Tests recorded yet"));
    } else {
      for (const test of tests) history.appendChild(testCard(test));
    }

    if (agents.length === 0) {
      agentsEl.appendChild(el("div", "empty", "No client agents registered yet"));
    } else {
      for (const agent of agents) {
        const card = el("div", "test-card");
        card.appendChild(el("strong", null, agent.name));
        agentsEl.appendChild(card);
      }
    }

    const agentSelect = document.getElementById("trigger-agent");
    const serverSelect = document.getElementById("trigger-server");
    fillSelect(agentSelect, agents.map((agent) => agent.name), "No agents registered");
    fillSelect(serverSelect, servers, "No servers configured");
    document.getElementById("trigger-button").disabled =
      !agentSelect.value || !serverSelect.value;

    renderComparison();
  } catch (error) {
    console.error("update failed", error);
  }
}

for (const button of document.querySelectorAll(".tab")) {
  button.addEventListener("click", () => {
    activeView = button.dataset.view;
    renderComparison();
  });
}

document.getElementById("trigger-form").addEventListener("submit", triggerTest);
update();
setInterval(update, 2000);