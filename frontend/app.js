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
    numbers.appendChild(el("span", "throughput", mbps(test.client_mbps)));
    numbers.appendChild(el("span", "muted", " client-side"));
    numbers.appendChild(document.createTextNode(" · "));
    numbers.appendChild(el("span", "throughput", mbps(test.server_mbps)));
    numbers.appendChild(el("span", "muted", " server-side"));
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

async function update() {
  try {
    const [testsResponse, agentsResponse, serversResponse] = await Promise.all([
      fetch("/api/tests"),
      fetch("/api/agents"),
      fetch("/api/servers"),
    ]);
    const { tests } = await testsResponse.json();
    const { agents } = await agentsResponse.json();
    const { servers } = await serversResponse.json();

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
  } catch (error) {
    console.error("update failed", error);
  }
}

document.getElementById("trigger-form").addEventListener("submit", triggerTest);
update();
setInterval(update, 2000);