// Chat client for Thai Visa Copilot. No framework: plain DOM APIs.
const messagesEl = document.getElementById("messages");
const form = document.getElementById("chat-form");
const input = document.getElementById("input");
const sendBtn = document.getElementById("send");
let sessionId = sessionStorage.getItem("visa-session") || null;

const TOOL_LABELS = {
  search_knowledge_base: "Searched knowledge base",
  check_eligibility: "Checked eligibility rules",
  get_document_checklist: "Built document checklist",
  estimate_costs: "Estimated costs",
  handoff_to_human: "Escalated to a human specialist",
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// Minimal, safe formatting: escape everything, then add bold, lists and links.
function renderMarkdown(text) {
  const escaped = text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
  return escaped
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(https?:\/\/[^\s)]+)/g, '<a href="$1" target="_blank" rel="noopener">$1</a>')
    .replace(/^[-*] (.*)$/gm, "• $1")
    .replace(/\n/g, "<br>");
}

function addMessage(role, text) {
  const node = el("div", `msg ${role}`);
  if (role === "bot") node.innerHTML = renderMarkdown(text);
  else node.textContent = text;
  messagesEl.appendChild(node);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return node;
}

function addDetails(container, data) {
  if (data.tool_calls.length) {
    const trace = el("details", "trace");
    trace.appendChild(el("summary", null, `Agent steps (${data.tool_calls.length})`));
    const list = el("ol");
    for (const call of data.tool_calls) {
      const label = TOOL_LABELS[call.name] || call.name;
      const item = el("li", call.is_error ? "error" : null, label);
      item.title = JSON.stringify(call.input);
      list.appendChild(item);
    }
    trace.appendChild(list);
    container.appendChild(trace);
  }
  if (data.sources.length) {
    const box = el("div", "sources");
    box.appendChild(el("strong", null, "Sources retrieved"));
    const list = el("ol");
    for (const s of data.sources) {
      const li = el("li");
      const a = el("a", null, s.title);
      a.href = s.url;
      a.target = "_blank";
      a.rel = "noopener";
      li.appendChild(a);
      list.appendChild(li);
    }
    box.appendChild(list);
    container.appendChild(box);
  }
  if (data.handoff) {
    container.appendChild(
      el("div", "handoff", `Specialist ticket ${data.handoff.ticket_id} created. A person will follow up.`)
    );
  }
}

async function send(text) {
  addMessage("user", text);
  const pending = addMessage("bot", "Thinking…");
  pending.classList.add("pending");
  sendBtn.disabled = true;
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, session_id: sessionId }),
    });
    const data = await res.json();
    if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
    sessionId = data.session_id;
    sessionStorage.setItem("visa-session", sessionId);
    pending.classList.remove("pending");
    pending.innerHTML = renderMarkdown(data.reply);
    addDetails(pending, data);
  } catch (err) {
    pending.classList.remove("pending");
    pending.classList.add("error");
    pending.textContent = err.message;
  } finally {
    sendBtn.disabled = false;
    input.focus();
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  send(text);
});

document.getElementById("suggestions").addEventListener("click", (e) => {
  if (e.target.tagName === "BUTTON") send(e.target.textContent);
});
