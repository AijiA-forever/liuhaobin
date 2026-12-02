const timeState = {
  tasks: [],
  exams: [],
  schedule: [],
  scheduleDirty: false,
  focus: {
    active: null,
    sessions: [],
    today: {},
    recommended_minutes: 25,
  },
  focusFetchedAt: Date.now(),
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
  timeState.focus = data.focus || timeState.focus;
  timeState.focusFetchedAt = Date.now();
  timeState.schedule = data.schedule || [];
  if (!timeState.scheduleDirty) {
    $("#schedule-text").value = scheduleText(timeState.schedule);
  }
  renderFocusTaskOptions();
  renderTimeTasks();
  renderSchedulePreview();
  renderFocus();
  renderExams();
  await refreshReminders();
}

function scheduleText(courses) {
  const weekdayOrder = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
  return [...courses]
    .sort((left, right) =>
      weekdayOrder.indexOf(left.day) - weekdayOrder.indexOf(right.day) ||
      left.start.localeCompare(right.start)
    )
    .map((course) => {
      const location = course.location ? ` @${course.location}` : "";
      return `${course.day} ${course.start}-${course.end} ${course.name}${location}`;
    })
    .join("\n");
}

function renderSchedulePreview() {
  const list = $("#schedule-preview");
  list.replaceChildren();
  if (!timeState.schedule.length) {
    list.innerHTML = '<div class="empty">还没有课程。粘贴课表后保存。</div>';
    return;
  }
  timeState.schedule.forEach((course) => {
    const item = createTimeItem(
      course.name,
      `${course.day} ${course.start}–${course.end}`,
    );
    const detail = document.createElement("p");
    detail.textContent = course.location || "未填写地点";
    item.appendChild(detail);
    list.appendChild(item);
  });
}

function renderFocusTaskOptions() {
  const select = $("#focus-task");
  const selected = select.value;
  select.replaceChildren(new Option("不关联任务", ""));
  timeState.tasks.forEach((task) => {
    select.appendChild(new Option(`${task.title} · ${task.course || "未分类"}`, task.task_id));
  });
  if (Array.from(select.options).some((option) => option.value === selected)) {
    select.value = selected;
  }
}

function focusSeconds(focus) {
  if (!focus) return 0;
  if (focus.status !== "running") return Number(focus.actual_seconds || 0);
  return Number(focus.actual_seconds || 0) +
    Math.floor((Date.now() - timeState.focusFetchedAt) / 1000);
}

function clockText(seconds) {
  const value = Math.max(0, Number(seconds || 0));
  const minutes = Math.floor(value / 60);
  const rest = value % 60;
  return `${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
}

async function changeFocus(focusId, action, body = {}) {
  try {
    await api(`/api/time/focus/${focusId}/${action}`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    await refreshTime();
    showToast(
      {pause: "打断已记录", resume: "专注已继续", finish: "专注记录已保存"}[action],
    );
  } catch (error) {
    showToast(error.message);
  }
}

function renderFocus() {
  const activeNode = $("#focus-active");
  const active = timeState.focus.active;
  activeNode.replaceChildren();
  if (!active) {
    activeNode.innerHTML = '<div class="empty">还没有进行中的专注。选一个任务或填写主题后开始。</div>';
  } else {
    const seconds = focusSeconds(active);
    const percent = Math.min(
      100,
      Math.round(seconds / Math.max(1, active.planned_minutes * 60) * 100),
    );
    const header = document.createElement("div");
    header.className = "focus-header";
    const title = document.createElement("div");
    const label = document.createElement("span");
    label.textContent = active.status === "running" ? "正在专注" : "已暂停";
    const heading = document.createElement("h3");
    heading.textContent = active.title;
    title.append(label, heading);
    const clock = document.createElement("strong");
    clock.id = "focus-clock";
    clock.textContent = clockText(seconds);
    header.append(title, clock);
    const track = document.createElement("div");
    track.className = "focus-track";
    const fill = document.createElement("i");
    fill.style.width = `${percent}%`;
    track.appendChild(fill);
    const detail = document.createElement("p");
    detail.textContent =
      `计划 ${active.planned_minutes} 分钟 · 完成 ${percent}% · ` +
      `已记录 ${active.interruption_count} 次打断`;
    if (active.last_interruption_reason) {
      detail.textContent += ` · 最近：${active.last_interruption_reason}`;
    }
    const actions = document.createElement("div");
    actions.className = "focus-actions";
    if (active.status === "running") {
      const reason = document.createElement("select");
      reason.id = "focus-pause-reason";
      ["回复消息", "走神", "环境干扰", "其他"].forEach((item) => {
        reason.appendChild(new Option(item, item));
      });
      const pause = document.createElement("button");
      pause.textContent = "记录打断并暂停";
      pause.onclick = () => changeFocus(
        active.focus_id,
        "pause",
        {reason: reason.value},
      );
      actions.append(reason, pause);
    } else {
      const resume = document.createElement("button");
      resume.textContent = "继续专注";
      resume.className = "primary";
      resume.onclick = () => changeFocus(active.focus_id, "resume");
      actions.appendChild(resume);
    }
    const finish = document.createElement("button");
    finish.textContent = "结束这一轮";
    finish.onclick = () => changeFocus(active.focus_id, "finish");
    actions.appendChild(finish);
    activeNode.append(header, track, detail, actions);
  }
  const stats = timeState.focus.today || {};
  $("#focus-today-minutes").textContent = stats.minutes || 0;
  $("#focus-today-sessions").textContent = stats.sessions || 0;
  $("#focus-interruptions").textContent = stats.interruptions || 0;
  $("#focus-recommendation").textContent =
    timeState.focus.recommended_minutes || 25;

  const list = $("#focus-list");
  list.replaceChildren();
  const recent = (timeState.focus.sessions || []).filter(
    (session) => session.status !== "running" && session.status !== "paused",
  );
  if (!recent.length) {
    list.innerHTML = '<div class="empty">完成一轮专注后，这里会留下可复盘记录。</div>';
    return;
  }
  recent.forEach((session) => {
    const item = createTimeItem(
      session.title,
      `${session.completed_at || session.started_at} · ${session.actual_minutes} 分钟`,
    );
    const detail = document.createElement("p");
    detail.textContent =
      `完成 ${session.completion_percent}% · ${session.interruption_count} 次打断`;
    item.appendChild(detail);
    list.appendChild(item);
  });
}

function tickFocusClock() {
  const clock = $("#focus-clock");
  if (!clock || !timeState.focus.active || timeState.focus.active.status !== "running") {
    return;
  }
  clock.textContent = clockText(focusSeconds(timeState.focus.active));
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
  $("#schedule-text").addEventListener("input", () => {
    timeState.scheduleDirty = true;
  });
  $("#schedule-file").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    $("#schedule-text").value = await file.text();
    timeState.scheduleDirty = true;
  });
  $("#schedule-form").onsubmit = async (event) => {
    event.preventDefault();
    try {
      await api("/api/schedule/import", {
        method: "POST",
        body: JSON.stringify({text: $("#schedule-text").value}),
      });
      timeState.scheduleDirty = false;
      await refreshTime();
      showToast("课表已保存，课表查询和冲突检测会使用新数据");
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#reset-schedule").onclick = async () => {
    try {
      await api("/api/schedule/reset", {method: "POST", body: "{}"});
      timeState.scheduleDirty = false;
      await refreshTime();
      showToast("已恢复示例课表");
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#focus-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    data.planned_minutes = Number(data.planned_minutes);
    if (data.task_id) data.task_id = Number(data.task_id);
    try {
      await api("/api/time/focus/start", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      event.target.elements.planned_minutes.value =
        timeState.focus.recommended_minutes || 25;
      await refreshTime();
      showToast("专注计时已开始");
    } catch (error) {
      showToast(error.message);
    }
  };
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
  setInterval(tickFocusClock, 1000);
}

setupTimeForms();
