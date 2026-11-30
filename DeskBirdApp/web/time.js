const timeState = {
  tasks: [],
  exams: [],
};

function todayString() {
  const now = new Date();
  const offset = now.getTimezoneOffset() * 60000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}

function localDateTime(hoursAhead = 24) {
  const date = new Date(Date.now() + hoursAhead * 60 * 60 * 1000);
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

function createTimeItem(title, meta) {
  const item = document.createElement("article");
  item.className = "study-item";
  const header = document.createElement("header");
  const heading = document.createElement("h4");
  heading.textContent = title;
  const metaNode = document.createElement("span");
  metaNode.className = "meta";
  metaNode.textContent = meta || "";
  header.append(heading, metaNode);
  item.appendChild(header);
  return item;
}

async function refreshTime() {
  const data = await api("/api/time/overview");
  timeState.tasks = data.tasks || [];
  timeState.exams = data.exams || [];
  renderTimeTasks();
  renderExams();
  await refreshReminders();
}

function renderTimeTasks() {
  const list = $("#task-list");
  list.replaceChildren();
  if (!timeState.tasks.length) {
    list.innerHTML = '<div class="empty">还没有学习任务。</div>';
    return;
  }
  timeState.tasks.forEach((task) => {
    const item = createTimeItem(
      task.title,
      `${task.due_at} · ${task.estimated_minutes} 分钟`,
    );
    const detail = document.createElement("p");
    detail.textContent = `${task.course || "未分类"} · 优先级 ${task.priority}`;
    const actions = document.createElement("div");
    actions.className = "study-actions";
    const done = document.createElement("button");
    done.textContent = "完成";
    done.onclick = async () => {
      await api(`/api/time/tasks/${task.task_id}/done`, {
        method: "POST",
        body: "{}",
      });
      await refreshTime();
      showToast("学习任务已完成");
    };
    actions.appendChild(done);
    item.append(detail, actions);
    list.appendChild(item);
  });
}

function renderPlan(blocks) {
  const list = $("#plan-list");
  list.replaceChildren();
  if (!blocks.length) {
    list.innerHTML = '<div class="empty">当前时间窗口内没有可安排任务。</div>';
    return;
  }
  blocks.forEach((block) => {
    const item = createTimeItem(
      block.title,
      `${block.start}–${block.end} · ${block.minutes} 分钟`,
    );
    const detail = document.createElement("p");
    detail.textContent = block.course || "未分类学习任务";
    item.appendChild(detail);
    list.appendChild(item);
  });
}

function renderExams() {
  const list = $("#exam-list");
  list.replaceChildren();
  if (!timeState.exams.length) {
    list.innerHTML = '<div class="empty">添加考试后可以生成逐日冲刺计划。</div>';
    return;
  }
  timeState.exams.forEach((exam) => {
    const item = createTimeItem(exam.name, exam.exam_at);
    item.classList.add("exam-item");
    const countdown = document.createElement("div");
    countdown.className = "countdown";
    countdown.textContent = `${exam.days_left} 天`;
    const detail = document.createElement("p");
    detail.textContent = `范围：${exam.scope} · 每日 ${exam.daily_minutes} 分钟`;
    const actions = document.createElement("div");
    actions.className = "study-actions";
    const generate = document.createElement("button");
    generate.textContent = "生成冲刺任务";
    generate.onclick = async () => {
      await api(`/api/time/exams/${exam.exam_id}/generate`, {
        method: "POST",
        body: "{}",
      });
      await refreshTime();
      showToast("冲刺任务已生成");
    };
    actions.appendChild(generate);
    item.append(countdown, detail, actions);
    list.appendChild(item);
  });
}

function setupTimeForms() {
  $("#task-form").elements.due_at.value = localDateTime(24);
  $("#plan-day").value = todayString();
  $("#task-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    data.due_at = data.due_at.replace("T", " ");
    data.estimated_minutes = Number(data.estimated_minutes);
    try {
      await api("/api/time/tasks", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      event.target.elements.due_at.value = localDateTime(24);
      await refreshTime();
      showToast("学习任务已加入");
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#generate-plan").onclick = async () => {
    try {
      const data = await api("/api/time/plan", {
        method: "POST",
        body: JSON.stringify({
          day: $("#plan-day").value,
          start_time: $("#plan-start").value,
          end_time: $("#plan-end").value,
        }),
      });
      renderPlan(data.blocks);
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#exam-form").elements.exam_at.value = localDateTime(24 * 7);
  $("#exam-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    data.exam_at = data.exam_at.replace("T", " ");
    data.daily_minutes = Number(data.daily_minutes);
    try {
      await api("/api/time/exams", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      event.target.elements.exam_at.value = localDateTime(24 * 7);
      await refreshTime();
      showToast("考试已添加");
    } catch (error) {
      showToast(error.message);
    }
  };
  document.querySelector('[data-view="time"]').addEventListener("click", () => {
    refreshTime().catch((error) => showToast(error.message));
  });
}

setupTimeForms();
