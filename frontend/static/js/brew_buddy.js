/* ==========================================================================
   Brew Buddy Interactive Support Console
   ========================================================================== */

document.addEventListener("DOMContentLoaded", () => {
  const messagesEl = document.getElementById("chatMessages");
  const formEl = document.getElementById("chatForm");
  const inputEl = document.getElementById("chatInput");
  const sendBtn = document.getElementById("sendBtn");
  const typingEl = document.getElementById("chatTyping");
  const modeSelect = document.getElementById("chatModeSelect");
  const clearBtn = document.getElementById("clearChatBtn");
  const charCountEl = document.getElementById("charCount");
  const hintEl = document.getElementById("chatFormHint");

  const { escapeHtml } = window.DailyBrew;
  let isSending = false;

  function renderWelcomeMessage() {
    messagesEl.innerHTML = "";
    appendMessage({
      role: "assistant",
      text: "Hello! I'm Brew Buddy, your Daily Brew coffee assistant. Ask me about cold brew preparation, refrigeration, caffeine levels, active offers, shipping, or refunds.",
      metaTags: ["Ready"],
    });
  }

  function appendMessage({ role, text, metaTags = [], isError = false }) {
    const wrapper = document.createElement("div");
    wrapper.className = `chat-msg ${
      role === "user" ? "chat-msg--user" : isError ? "chat-msg--error" : "chat-msg--assistant"
    }`;

    const speaker = role === "user" ? "You" : isError ? "Brew Buddy · Notice" : "Brew Buddy";
    const metaHtml =
      metaTags.length > 0
        ? `<div class="chat-msg__meta">${metaTags.map((t) => `<span class="meta-tag">${escapeHtml(t)}</span>`).join("")}</div>`
        : "";

    wrapper.innerHTML = `
      <span class="chat-msg__speaker">${escapeHtml(speaker)}</span>
      <p class="chat-msg__body">${escapeHtml(text)}</p>
      ${metaHtml}
    `;
    messagesEl.appendChild(wrapper);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function buildMetaTags(payload) {
    const tags = [];
    if (payload.mode) tags.push(`mode: ${payload.mode}`);
    if (payload.shortcut_used) tags.push("order shortcut");
    else if (payload.cache_hit) tags.push("cache hit");
    else if (payload.llm_called) tags.push("live llm");
    else tags.push("kb fallback");

    if (Array.isArray(payload.retrieved_ids) && payload.retrieved_ids.length) {
      tags.push(`kb: ${payload.retrieved_ids.join(", ")}`);
    }
    if (typeof payload.input_tokens === "number" && typeof payload.output_tokens === "number") {
      tags.push(`tokens: ${payload.input_tokens}/${payload.output_tokens}`);
    }
    if (typeof payload.latency_s === "number") {
      tags.push(`${payload.latency_s}s`);
    }
    return tags;
  }

  async function sendQuestion(rawText) {
    const question = rawText.trim();
    if (!question) {
      hintEl.textContent = "Please type a question first.";
      return;
    }
    if (question.length > 500) {
      hintEl.textContent = "Question exceeds 500 characters.";
      return;
    }
    if (isSending) return;

    isSending = true;
    sendBtn.disabled = true;
    typingEl.hidden = false;
    hintEl.textContent = "Sending request...";

    appendMessage({ role: "user", text: question });
    inputEl.value = "";
    charCountEl.textContent = "0 / 500";

    try {
      const resp = await fetch("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question,
          mode: modeSelect ? modeSelect.value : "improved",
        }),
      });

      const data = await resp.json().catch(() => ({}));
      if (!resp.ok || data.error) {
        const msg = data.answer || data.detail || "Unable to reach Brew Buddy right now.";
        appendMessage({
          role: "assistant",
          text: msg,
          metaTags: buildMetaTags(data),
          isError: true,
        });
      } else {
        appendMessage({
          role: "assistant",
          text: data.answer || "No response received.",
          metaTags: buildMetaTags(data),
        });
      }
    } catch {
      appendMessage({
        role: "assistant",
        text: "Network error while contacting Brew Buddy. Please verify the server is running.",
        isError: true,
      });
    } finally {
      isSending = false;
      sendBtn.disabled = false;
      typingEl.hidden = true;
      hintEl.textContent = "Ready · Improved mode uses retrieval, SQLite cache & order shortcuts";
      inputEl.focus();
    }
  }

  formEl.addEventListener("submit", (e) => {
    e.preventDefault();
    sendQuestion(inputEl.value);
  });

  inputEl.addEventListener("input", () => {
    charCountEl.textContent = `${inputEl.value.length} / 500`;
  });

  clearBtn.addEventListener("click", () => {
    renderWelcomeMessage();
    inputEl.focus();
  });

  document.querySelectorAll("[data-prompt]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const prompt = btn.getAttribute("data-prompt") || "";
      inputEl.value = prompt;
      charCountEl.textContent = `${prompt.length} / 500`;
      sendQuestion(prompt);
    });
  });

  renderWelcomeMessage();

  const urlQuery = new URLSearchParams(window.location.search).get("q");
  if (urlQuery && urlQuery.trim()) {
    inputEl.value = urlQuery.trim().slice(0, 500);
    charCountEl.textContent = `${inputEl.value.length} / 500`;
  }
});
