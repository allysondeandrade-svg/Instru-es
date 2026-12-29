async function fetchJSON(url, options = {}) {
  const resp = await fetch(url, options);
  const data = await resp.json();
  if (!resp.ok) {
    throw new Error(data.detail || "Erro na requisição");
  }
  return data;
}

function showFeedback(message, isError = false) {
  const el = document.getElementById("run-feedback");
  el.textContent = message;
  el.className = isError ? "feedback error" : "feedback";
}

async function loadStatus() {
  const data = await fetchJSON("/api/status");
  const badge = document.getElementById("mode-badge");
  if (data.dry_run) {
    badge.textContent = "MODO SIMULAÇÃO (DRY_RUN)";
    badge.className = "badge";
  } else {
    badge.textContent = "MODO PRODUÇÃO (ENVIO REAL)";
    badge.className = "badge live";
  }

  const s = data.shopee;
  document.getElementById("shopee-status").innerHTML = `
    <div class="status-item"><span>Ambiente</span><strong>${s.env}</strong></div>
    <div class="status-item"><span>Chaves no .env</span><strong>${s.credentials_configured ? "Configuradas" : "Pendentes"}</strong></div>
    <div class="status-item"><span>Loja Conectada</span><strong>${s.connected ? "Sim (Shop ID: " + s.shop_id + ")" : "Não conectada"}</strong></div>
    <div class="status-item"><span>Verificação Automática</span><strong>${data.poll_interval_seconds > 0 ? "A cada " + data.poll_interval_seconds + "s" : "Manual"}</strong></div>
  `;
}

async function loadRules() {
  const { rules } = await fetchJSON("/api/rules?platform=shopee");
  const container = document.getElementById("rules-list");
  if (!rules.length) {
    container.innerHTML = "<p>Nenhuma regra cadastrada ainda.</p>";
    return;
  }

  const rows = rules.map((r) => `
    <tr>
      <td><strong>${r.name}</strong></td>
      <td><code>${r.match_sku}</code></td>
      <td>${r.trigger_status}</td>
      <td>${r.message_template.replace(/\n/g, "<br>")}</td>
      <td>${r.attachment_path ? "Sim" : "Não"}</td>
      <td>
        <button class="btn small secondary" onclick="toggleRule(${r.id}, ${!r.enabled})">
          ${r.enabled ? "Ativa" : "Pausada"}
        </button>
        <button class="btn danger" onclick="removeRule(${r.id})">Excluir</button>
      </td>
    </tr>
  `).join("");

  container.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Nome</th><th>SKU</th><th>Gatilho</th><th>Mensagem</th><th>Anexo</th><th>Ações</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

async function loadLogs() {
  const { logs } = await fetchJSON("/api/logs?limit=50");
  const container = document.getElementById("logs-list");
  if (!logs.length) {
    container.innerHTML = "<p>Nenhum envio registrado ainda.</p>";
    return;
  }

  const rows = logs.map((l) => {
    const cls = l.status === "sent" ? "ok" : l.status === "simulated" ? "sim" : "err";
    return `
      <tr>
        <td><code>${l.order_sn}</code></td>
        <td>${l.buyer_name || "-"}</td>
        <td><code>${l.sku || "-"}</code></td>
        <td>${l.trigger_status}</td>
        <td><span class="pill ${cls}">${l.status}</span></td>
        <td>${l.detail || ""}</td>
      </tr>
    `;
  }).join("");

  container.innerHTML = `
    <table>
      <thead>
        <tr>
          <th>Pedido</th><th>Comprador</th><th>SKU</th><th>Status</th><th>Resultado</th><th>Detalhe</th>
        </tr>
      </thead>
      <tbody>${rows}</tbody>
    </table>
  `;
}

async function toggleRule(id, enabled) {
  await fetchJSON(`/api/rules/${id}?enabled=${enabled}`, { method: "PATCH" });
  await loadRules();
}

async function removeRule(id) {
  await fetchJSON(`/api/rules/${id}`, { method: "DELETE" });
  await loadRules();
}

document.getElementById("btn-connect").addEventListener("click", async () => {
  try {
    const { url } = await fetchJSON("/api/shopee/auth-url");
    window.open(url, "_blank");
  } catch (err) {
    showFeedback(err.message, true);
  }
});

document.getElementById("btn-run").addEventListener("click", async () => {
  try {
    showFeedback("Verificando pedidos na Shopee...");
    const res = await fetchJSON("/api/shopee/run", { method: "POST" });
    showFeedback(
      `Verificação concluída: ${res.checked_orders} pedidos checados, ${res.processed} processados, ${res.errors || 0} erros.`
    );
    await loadLogs();
  } catch (err) {
    showFeedback(err.message, true);
  }
});

document.getElementById("rule-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const formData = new FormData(e.target);
  try {
    await fetchJSON("/api/rules", { method: "POST", body: formData });
    e.target.reset();
    await loadRules();
  } catch (err) {
    showFeedback(err.message, true);
  }
});

(async () => {
  await loadStatus();
  await loadRules();
  await loadLogs();
})();
