const state = {
  lastEventId: 0,
  allReminders: [],
  reminderFilter: "pending",
  importItems: [],
  popupReminderId: null,
  recognition: null,
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: {"Content-Type": "application/json"},
    ...options,
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "请求失败");
  }
  return data;
}

function showToast(message) {
  const toast = $("#toast");
  toast.textContent = message;
  toast.classList.remove("hidden");
  clearTimeout(showToast.timer);
  showToast.timer = setTimeout(() => toast.classList.add("hidden"), 2200);
}

function fileToBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(",", 2)[1] || "");
    reader.onerror = () => reject(new Error("读取文件失败"));
    reader.readAsDataURL(file);
  });
}

async function runBusy(button, label, task) {
  const original = button.textContent;
  button.disabled = true;
  button.textContent = label;
  try {
    return await task();
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

function addMessage(role, text, actions = []) {
  const log = $("#chat-log");
  const article = document.createElement("article");
  article.className = `message ${role}`;
  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "user" ? "我" : "鸟";
  const bubble = document.createElement("div");
  bubble.className = "bubble";
  const paragraph = document.createElement("p");
  paragraph.textContent = text;
  bubble.appendChild(paragraph);
  const actionText = actions.map((item) => `${item.tool} ${item.ok ? "✓" : "✗"}`).join(" · ");
  if (actionText) {
    const line = document.createElement("div");
    line.className = "action-line";
    line.textContent = `工具: ${actionText}`;
    bubble.appendChild(line);
  }
  article.append(avatar, bubble);
  log.appendChild(article);
  log.scrollTop = log.scrollHeight;
}

async function sendMessage(text) {
  const message = (text || "").trim();
  if (!message) return;
  addMessage("user", message);
  try {
    const data = await api("/api/chat", {
      method: "POST",
      body: JSON.stringify({message}),
    });
    addMessage("bot", data.reply, data.actions);
    await refreshReminders();
  } catch (error) {
    addMessage("bot", `出错了：${error.message}`);
  }
}

function typeLabel(type) {
  return {once: "一次性", daily: "每天", interval: "间隔"}[type] || type;
}

function reminderIsOverdue(reminder) {
  if (reminder.status !== "pending") return false;
  const when = new Date(reminder.remind_at.replace(" ", "T"));
  return when.getTime() < Date.now();
}

function reminderCard(reminder, showActions = true) {
  const card = document.createElement("article");
  card.className = `reminder ${reminder.status === "done" ? "done" : ""} ${
    reminderIsOverdue(reminder) ? "overdue" : ""
  }`;
  const head = document.createElement("header");
  const time = document.createElement("time");
  time.textContent = reminder.remind_at;
  const tag = document.createElement("span");
  tag.className = "type-tag";
  tag.textContent = typeLabel(reminder.repeat_type);
  head.append(time, tag);
  const content = document.createElement("p");
  content.textContent = reminder.content;
  card.append(head, content);
  const status = document.createElement("span");
  status.className = "reminder-status";
  status.textContent =
    reminder.status === "done"
      ? "已完成"
      : reminderIsOverdue(reminder)
        ? "已过期，等待处理"
        : "待处理";
  card.appendChild(status);
  if (showActions && reminder.status === "pending") {
    const actions = document.createElement("div");
    actions.className = "reminder-actions";
    const done = document.createElement("button");
    done.textContent = "完成";
    done.onclick = () => updateReminder(reminder.reminder_id, "done");
    const snooze = document.createElement("button");
    snooze.textContent = "推迟 10 分钟";
    snooze.onclick = () => updateReminder(reminder.reminder_id, "snooze");
    actions.append(done, snooze);
    card.appendChild(actions);
  }
  return card;
}

function renderHomeReminders() {
  const list = $("#reminder-list");
  list.replaceChildren();
  const pending = state.allReminders.filter((reminder) => reminder.status === "pending");
  if (!pending.length) {
    list.innerHTML = '<div class="empty">还没有提醒。试试对它说“提醒我明天 22:00 交作业”。</div>';
    $("#next-reminder").textContent = "还没有提醒";
    return;
  }
  pending.slice(0, 5).forEach((reminder) => {
    list.appendChild(reminderCard(reminder, false));
  });
  $("#next-reminder").textContent = pending[0].remind_at;
}

function renderSchedule() {
  const grid = $("#schedule-grid");
  grid.replaceChildren();
  const pending = state.allReminders.filter((reminder) => reminder.status === "pending");
  const done = state.allReminders.filter((reminder) => reminder.status === "done");
  $("#stat-pending").textContent = pending.length;
  $("#stat-overdue").textContent = pending.filter(reminderIsOverdue).length;
  $("#stat-done").textContent = done.length;

  let visible = state.allReminders;
  if (state.reminderFilter === "pending") {
    visible = pending;
  } else if (state.reminderFilter === "done") {
    visible = done;
  }
  if (!visible.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent =
      state.reminderFilter === "done" ? "还没有已完成的提醒。" : "当前没有提醒。";
    grid.appendChild(empty);
    return;
  }
  visible.forEach((reminder) => grid.appendChild(reminderCard(reminder)));
}

async function refreshReminders() {
  const data = await api("/api/reminders?status=all");
  state.allReminders = data.reminders || [];
  renderHomeReminders();
  renderSchedule();
}

async function updateReminder(id, action) {
  await api(`/api/reminders/${id}`, {
    method: "PATCH",
    body: JSON.stringify({action, minutes: 10}),
  });
  $("#reminder-popup").classList.add("hidden");
  await refreshReminders();
  showToast(action === "done" ? "已标记完成" : "已推迟 10 分钟");
}

async function loadStatus() {
  const data = await api("/api/status");
  $("#mode").textContent =
    data.mode === "offline" ? "离线模式" : `大模型 · ${data.model || "已连接"}`;
  $("#agent-status").textContent = "核心服务在线";
  state.lastEventId = data.latest_event_id || 0;
}

async function loadConversation() {
  const data = await api("/api/conversation");
  const messages = data.messages || [];
  if (!messages.length) return;
  const log = $("#chat-log");
  log.replaceChildren();
  messages.forEach((message) => {
    addMessage(message.role === "assistant" ? "bot" : "user", message.content);
  });
}

function speak(text) {
  if (!("speechSynthesis" in window)) return;
  const utterance = new SpeechSynthesisUtterance(`报时鸟提醒你，${text}`);
  utterance.lang = "zh-CN";
  utterance.rate = 0.95;
  speechSynthesis.speak(utterance);
}

function showPopup(event) {
  state.popupReminderId = event.reminder_id;
  $("#popup-content").textContent = event.content;
  $("#reminder-popup").classList.remove("hidden");
  speak(event.content);
}

async function pollEvents() {
  try {
    const data = await api(`/api/events?after=${state.lastEventId}`);
    for (const event of data.events) {
      state.lastEventId = Math.max(state.lastEventId, event.id);
      showPopup(event);
      await refreshReminders();
    }
  } catch (error) {
    $("#agent-status").textContent = "服务连接中断";
  }
}

function updateClock() {
  const now = new Date();
  $("#live-date").textContent = now.toLocaleDateString("zh-CN", {
    month: "long", day: "numeric", weekday: "long",
  });
  $("#live-time").textContent = now.toLocaleTimeString("zh-CN", {
    hour: "2-digit", minute: "2-digit",
  });
}

function setupVoice() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    $("#voice-state").textContent = "当前浏览器不支持语音识别，请使用文字输入。";
    return;
  }
  state.recognition = new SpeechRecognition();
  state.recognition.lang = "zh-CN";
  state.recognition.interimResults = false;
  state.recognition.maxAlternatives = 1;
  state.recognition.onstart = () => {
    $("#mic").classList.add("listening");
    $("#voice-state").textContent = "正在听，请说一句话…";
  };
  state.recognition.onend = () => {
    $("#mic").classList.remove("listening");
  };
  state.recognition.onerror = () => {
    $("#voice-state").textContent = "语音识别失败，已保留文字输入。";
    $("#chat-input").focus();
  };
  state.recognition.onresult = (event) => {
    const transcript = event.results[0][0].transcript;
    $("#voice-state").textContent = `识别到：${transcript}`;
    sendMessage(transcript);
  };
}

function openModal() {
  const now = new Date(Date.now() + 60 * 60 * 1000);
  const local = new Date(now.getTime() - now.getTimezoneOffset() * 60000)
    .toISOString().slice(0, 16);
  $("#reminder-form").elements.remind_at.value = local;
  $("#conflict-hint").classList.add("hidden");
  $("#reminder-modal").classList.remove("hidden");
}

function conflictText(result) {
  return result.conflicts
    .map((item) => `${item.time} 与“${item.title}”冲突`)
    .join("；");
}

async function checkTimeConflict() {
  const value = $("#reminder-form").elements.remind_at.value.replace("T", " ");
  if (!value) return null;
  try {
    const result = await api("/api/conflicts", {
      method: "POST",
      body: JSON.stringify({remind_at: value}),
    });
    const hint = $("#conflict-hint");
    const suggestion = $("#apply-suggestion");
    if (!result.conflicts.length) {
      hint.classList.add("hidden");
      suggestion.classList.add("hidden");
    } else {
      hint.classList.remove("hidden");
      $("#conflict-text").textContent = conflictText(result);
      if (result.suggested_time) {
        suggestion.dataset.time = result.suggested_time;
        suggestion.textContent = `采用建议 ${result.suggested_time}`;
        suggestion.classList.remove("hidden");
      } else {
        suggestion.classList.add("hidden");
      }
    }
    return result;
  } catch (error) {
    return null;
  }
}

function openImportModal() {
  $("#import-modal").classList.remove("hidden");
  $("#import-text").focus();
}

function closeImportModal() {
  $("#import-modal").classList.add("hidden");
}

function renderImportPreview(data) {
  state.importItems = data.items || [];
  const preview = $("#import-preview");
  preview.replaceChildren();
  state.importItems.forEach((item, index) => {
    const row = document.createElement("label");
    row.className = "import-item";
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = true;
    checkbox.dataset.index = String(index);
    const body = document.createElement("div");
    const title = document.createElement("strong");
    title.textContent = item.content;
    const detail = document.createElement("p");
    detail.textContent = `${item.remind_at} · ${typeLabel(item.repeat_type)}`;
    body.append(title, detail);
    if (item.conflict && item.conflict.conflicts.length) {
      const note = document.createElement("div");
      note.className = "conflict-note";
      note.textContent = conflictText(item.conflict);
      if (item.conflict.suggested_time) {
        note.textContent += `；建议 ${item.conflict.suggested_time}`;
      }
      body.appendChild(note);
    }
    row.append(checkbox, body);
    preview.appendChild(row);
  });
  if (!state.importItems.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = "没有识别到包含明确时间的通知。";
    preview.appendChild(empty);
  }
  $("#commit-notice").disabled = state.importItems.length === 0;
}

function setupEvents() {
  $$(".nav").forEach((button) => {
    button.onclick = () => {
      $$(".nav").forEach((item) => item.classList.remove("active"));
      $$(".view").forEach((item) => item.classList.remove("active"));
      button.classList.add("active");
      $(`#view-${button.dataset.view}`).classList.add("active");
    };
  });
  $$("[data-prompt]").forEach((button) => {
    button.onclick = () => sendMessage(button.dataset.prompt);
  });
  $("#chat-form").onsubmit = (event) => {
    event.preventDefault();
    const input = $("#chat-input");
    sendMessage(input.value);
    input.value = "";
  };
  $("#mic").onclick = () => {
    if (!state.recognition) {
      $("#voice-state").textContent = "当前浏览器不支持语音识别，请使用文字输入。";
      return;
    }
    state.recognition.start();
  };
  $("#demo-reminder").onclick = async () => {
    try {
      await api("/api/demo", {method: "POST", body: "{}"});
      showToast("主动提醒将在几秒内弹出");
      await refreshReminders();
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#open-modal").onclick = openModal;
  $("#open-import").onclick = openImportModal;
  $("#close-import").onclick = closeImportModal;
  $("#close-modal").onclick = () => $("#reminder-modal").classList.add("hidden");
  $("#repeat-type").onchange = (event) => {
    $("#interval-field").classList.toggle("hidden", event.target.value !== "interval");
  };
  $("#reminder-form").elements.remind_at.addEventListener(
    "change",
    checkTimeConflict,
  );
  $("#apply-suggestion").onclick = () => {
    const time = $("#apply-suggestion").dataset.time;
    if (time) {
      $("#reminder-form").elements.remind_at.value = time.replace(" ", "T");
      checkTimeConflict();
    }
  };
  $("#reminder-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.target;
    const data = Object.fromEntries(new FormData(form).entries());
    data.remind_at = data.remind_at.replace("T", " ");
    data.repeat_interval = Number(data.repeat_interval || 0);
    try {
      const conflict = await checkTimeConflict();
      if (
        conflict &&
        conflict.conflicts.length &&
        !window.confirm(`${conflictText(conflict)}。仍然保存吗？`)
      ) {
        return;
      }
      const result = await api("/api/reminders", {
        method: "POST",
        body: JSON.stringify(data),
      });
      $("#reminder-modal").classList.add("hidden");
      form.reset();
      await refreshReminders();
      showToast(
        result.conflict && result.conflict.conflicts.length
          ? "提醒已保存，但存在时间冲突"
          : "提醒已保存",
      );
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#popup-done").onclick = () => updateReminder(state.popupReminderId, "done");
  $("#popup-snooze").onclick = () => updateReminder(state.popupReminderId, "snooze");
  $("#parse-notice").onclick = async () => {
    const text = $("#import-text").value.trim();
    if (!text) {
      showToast("先粘贴一段通知");
      return;
    }
    try {
      const result = await api("/api/import/parse", {
        method: "POST",
        body: JSON.stringify({text}),
      });
      renderImportPreview(result);
      showToast(`识别到 ${result.items.length} 条提醒`);
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#commit-notice").onclick = async () => {
    const selected = Array.from(
      $$("#import-preview input[type=checkbox]:checked"),
    ).map((item) => state.importItems[Number(item.dataset.index)]);
    if (!selected.length) {
      showToast("至少选择一条提醒");
      return;
    }
    try {
      const result = await api("/api/import/commit", {
        method: "POST",
        body: JSON.stringify({items: selected}),
      });
      closeImportModal();
      await refreshReminders();
      showToast(`已加入 ${result.created.length} 条提醒`);
    } catch (error) {
      showToast(error.message);
    }
  };
  $$("#reminder-filter button").forEach((button) => {
    button.onclick = () => {
      state.reminderFilter = button.dataset.status;
      $$("#reminder-filter button").forEach((item) =>
        item.classList.toggle("active", item === button)
      );
      renderSchedule();
    };
  });
}

async function init() {
  setupEvents();
  setupVoice();
  updateClock();
  setInterval(updateClock, 30000);
  await loadStatus();
  await loadConversation();
  await refreshReminders();
  setInterval(pollEvents, 1000);
}

init().catch((error) => showToast(`启动失败：${error.message}`));
