/* ==========================================================================
   Analytics Dashboard Controller — Live Backend & Evaluation Data
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  const { escapeHtml } = window.DailyBrew;
  const refreshBtn = document.getElementById("refreshAnalyticsBtn");

  function formatMetric(val, suffix = "") {
    if (val === null || val === undefined || Number.isNaN(val)) return "—";
    return `${val}${suffix}`;
  }

  function renderBars(containerId, rows) {
    const el = document.getElementById(containerId);
    if (!el) return;
    if (!rows.length || rows.every((r) => !r.value)) {
      el.innerHTML = `<p style="color:var(--ink-muted); font-size:0.88rem; margin:0.5rem 0 0;">No measurements recorded yet.</p>`;
      return;
    }
    const maxVal = Math.max(...rows.map((r) => r.value || 0), 1);
    el.innerHTML = rows
      .map((r) => {
        const pct = Math.max(2, Math.round(((r.value || 0) / maxVal) * 100));
        return `
          <div>
            <div class="bar-row__head">
              <span>${escapeHtml(r.label)}</span>
              <strong style="font-family:var(--font-mono);">${escapeHtml(r.displayValue)}</strong>
            </div>
            <div class="bar-track">
              <div class="bar-fill ${r.accent ? "bar-fill--accent" : ""}" style="width:${pct}%"></div>
            </div>
          </div>`;
      })
      .join("");
  }

  async function loadAnalytics() {
    try {
      const resp = await fetch("/api/analytics");
      if (!resp.ok) throw new Error("Failed to load analytics");
      const payload = await resp.json();
      const a = payload.analytics || {};
      const ev = payload.evaluation || {};

      document.getElementById("activeModelTag").textContent =
        `${(a.active_provider || "gemini").toUpperCase()} · ${a.active_model || "unconfigured"}`;

      document.getElementById("analyticsEmptyState").hidden = Boolean(a.has_data);
      document.getElementById("kpiTotalQuestions").textContent = String(a.total_questions ?? 0);
      document.getElementById("kpiLlmCalls").textContent = String(a.total_llm_calls ?? 0);
      document.getElementById("kpiCacheHitsMisses").textContent = `${a.cache_hits ?? 0} / ${a.cache_misses ?? 0}`;
      document.getElementById("kpiCacheHitRate").textContent = `Hit rate: ${a.cache_hit_rate ?? 0}%`;
      document.getElementById("kpiOrderShortcuts").textContent = String(a.order_shortcuts ?? 0);

      document.getElementById("kpiAvgInputTokens").textContent = formatMetric(a.average_input_tokens);
      document.getElementById("kpiTotalInputTokens").textContent = `Total: ${a.total_input_tokens ?? 0}`;
      document.getElementById("kpiAvgOutputTokens").textContent = formatMetric(a.average_output_tokens);
      document.getElementById("kpiTotalOutputTokens").textContent = `Total: ${a.total_output_tokens ?? 0}`;
      document.getElementById("kpiAvgLatency").textContent = formatMetric(a.average_latency_s, "s");
      document.getElementById("kpiEstCost").textContent = `₹${Number(a.estimated_api_cost_inr || 0).toFixed(4)}`;

      if (a.pricing) {
        document.getElementById("kpiPricingNote").textContent =
          `$${a.pricing.input_per_m}/M in · $${a.pricing.output_per_m}/M out (₹${a.pricing.usd_to_inr}/USD)`;
      }

      renderBars("routingChart", [
        { label: "LLM API Calls", value: a.total_llm_calls || 0, displayValue: String(a.total_llm_calls || 0), accent: true },
        { label: "Cache Hits", value: a.cache_hits || 0, displayValue: String(a.cache_hits || 0), accent: false },
        { label: "Order & Safety Shortcuts", value: a.order_shortcuts || 0, displayValue: String(a.order_shortcuts || 0), accent: false },
      ]);

      // Evaluation comparison table
      const evalRows = Array.isArray(ev.comparison) ? ev.comparison : [];
      const evalBadge = document.getElementById("evalStatusBadge");
      const evalMsg = document.getElementById("evalStatusMessage");
      const evalBody = document.getElementById("evalComparisonBody");

      evalBadge.textContent = `STATUS: ${String(ev.status || "pending").toUpperCase()}`;
      evalMsg.textContent = ev.message || (ev.generated_at ? `Last evaluated: ${ev.generated_at} (${ev.provider} / ${ev.model})` : "");

      if (!evalRows.length) {
        evalBody.innerHTML = `
          <tr>
            <td>Baseline</td>
            <td>Pending</td>
            <td>Pending</td>
            <td>Pending</td>
            <td>Pending</td>
            <td>Pending (run python -m backend.evaluation)</td>
          </tr>
          <tr>
            <td>Improved</td>
            <td>Pending</td>
            <td>Pending</td>
            <td>Pending</td>
            <td>Pending</td>
            <td>Pending (run python -m backend.evaluation)</td>
          </tr>`;
        renderBars("evalChart", []);
      } else {
        evalBody.innerHTML = evalRows
          .map(
            (r) => `
            <tr>
              <td><strong>${escapeHtml(r.version)}</strong></td>
              <td>${formatMetric(r.average_input_tokens)}</td>
              <td>${formatMetric(r.average_output_tokens)}</td>
              <td>${r.estimated_cost_per_1000_inr !== null && r.estimated_cost_per_1000_inr !== undefined ? `₹${r.estimated_cost_per_1000_inr}` : "Pending"}</td>
              <td>${formatMetric(r.average_latency_s, "s")}</td>
              <td>${r.good_answers_out_of_15 !== null && r.good_answers_out_of_15 !== undefined ? `${r.good_answers_out_of_15} / 15` : "Manual review pending"}</td>
            </tr>`
          )
          .join("");

        renderBars(
          "evalChart",
          evalRows.map((r) => ({
            label: `${r.version} Avg Input Tokens`,
            value: r.average_input_tokens || 0,
            displayValue: formatMetric(r.average_input_tokens, " tok"),
            accent: r.version === "Baseline",
          }))
        );
      }

      // Recent queries table
      const recent = Array.isArray(a.recent_queries) ? a.recent_queries : [];
      const recentBody = document.getElementById("recentQueriesBody");
      if (!recent.length) {
        recentBody.innerHTML = `<tr><td colspan="6" style="color:var(--ink-muted); text-align:center;">No queries logged yet.</td></tr>`;
      } else {
        recentBody.innerHTML = recent
          .map((q) => {
            const route = q.shortcut_used
              ? "Shortcut"
              : q.cache_hit
              ? "Cache Hit"
              : q.llm_called
              ? `LLM (${(q.retrieved_ids || []).join(", ") || "full KB"})`
              : "Fallback";
            const tokens =
              q.input_tokens !== null && q.output_tokens !== null
                ? `${q.input_tokens} / ${q.output_tokens}`
                : "0 / 0";
            return `
              <tr>
                <td><span class="meta-tag">${escapeHtml(q.mode)}</span></td>
                <td>${escapeHtml(q.question_preview)}</td>
                <td>${escapeHtml(route)}${q.error_code ? ` (${escapeHtml(q.error_code)})` : ""}</td>
                <td style="font-family:var(--font-mono);">${escapeHtml(tokens)}</td>
                <td style="font-family:var(--font-mono);">${escapeHtml(q.latency_s)}s</td>
                <td style="font-family:var(--font-mono);">₹${Number(q.estimated_cost_inr || 0).toFixed(4)}</td>
              </tr>`;
          })
          .join("");
      }
    } catch {
      document.getElementById("activeModelTag").textContent = "Analytics unavailable";
    }
  }

  if (refreshBtn) {
    refreshBtn.addEventListener("click", loadAnalytics);
  }
  loadAnalytics();
});
