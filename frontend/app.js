if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js");
}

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
  head.appendChild(el("span", "status", test.status));
  card.appendChild(head);

  card.appendChild(
    el(
      "div",
      "muted",
      `${test.server} · ${test.protocol} · ${test.duration_seconds ?? "-"}s · ${test.timestamp}`
    )
  );

  const numbers = el("div");
  numbers.appendChild(el("span", "throughput", mbps(test.client_mbps)));
  numbers.appendChild(el("span", "muted", " client-side"));
  numbers.appendChild(document.createTextNode(" · "));
  numbers.appendChild(el("span", "throughput", mbps(test.server_mbps)));
  numbers.appendChild(el("span", "muted", " server-side"));
  card.appendChild(numbers);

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
        const card = el("div", "test-card");
        card.appendChild(el("strong", null, agent.name));
        agentsEl.appendChild(card);
      }
    }
  } catch (error) {
    console.error("update failed", error);
  }
}

update();
setInterval(update, 2000);