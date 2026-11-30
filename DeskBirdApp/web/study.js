const studyState = {
  overview: {
    tasks: [],
    notes: [],
    cards: [],
    exams: [],
    papers: [],
  },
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

function createStudyItem(title, meta) {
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

async function refreshStudy() {
  const data = await api("/api/study/overview");
  studyState.overview = data;
  renderStudyTasks();
  renderStudyNotes();
  renderReviewCards();
  renderExams();
  renderPapers();
}

function renderStudyTasks() {
  const list = $("#task-list");
  list.replaceChildren();
  if (!studyState.overview.tasks.length) {
    list.innerHTML = '<div class="empty">还没有学习任务。</div>';
    return;
  }
  studyState.overview.tasks.forEach((task) => {
    const item = createStudyItem(task.title, `${task.due_at} · ${task.estimated_minutes} 分钟`);
    const detail = document.createElement("p");
    detail.textContent = `${task.course || "未分类"} · 优先级 ${task.priority}`;
    item.appendChild(detail);
    const actions = document.createElement("div");
    actions.className = "study-actions";
    const done = document.createElement("button");
    done.textContent = "完成";
    done.onclick = async () => {
      await api(`/api/study/tasks/${task.task_id}/done`, {
        method: "POST",
        body: "{}",
      });
      await refreshStudy();
    };
    actions.appendChild(done);
    item.appendChild(actions);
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
    const item = createStudyItem(
      block.title,
      `${block.start}–${block.end} · ${block.minutes} 分钟`,
    );
    const detail = document.createElement("p");
    detail.textContent = block.course || "未分类学习任务";
    item.appendChild(detail);
    list.appendChild(item);
  });
}

function renderStudyNotes() {
  const list = $("#note-list");
  list.replaceChildren();
  if (!studyState.overview.notes.length) {
    list.innerHTML = '<div class="empty">粘贴课程笔记后会生成摘要和复习卡。</div>';
    return;
  }
  studyState.overview.notes.forEach((note) => {
    const item = createStudyItem(note.title, note.course || "未分类");
    const summary = document.createElement("p");
    summary.textContent = note.summary;
    const keywords = document.createElement("p");
    keywords.textContent = `关键词：${note.keywords}`;
    item.append(summary, keywords);
    list.appendChild(item);
  });
}

function renderReviewCards() {
  const list = $("#card-list");
  list.replaceChildren();
  if (!studyState.overview.cards.length) {
    list.innerHTML = '<div class="empty">今天没有到期复习卡。</div>';
    return;
  }
  studyState.overview.cards.forEach((card) => {
    const item = createStudyItem(card.note_title, card.course || "复习");
    const question = document.createElement("p");
    question.textContent = card.question;
    const answer = document.createElement("p");
    answer.className = "review-answer hidden";
    answer.textContent = `答案：${card.answer}`;
    const actions = document.createElement("div");
    actions.className = "study-actions";
    const reveal = document.createElement("button");
    reveal.textContent = "显示答案";
    const remembered = document.createElement("button");
    remembered.textContent = "记住了";
    remembered.className = "hidden";
    remembered.onclick = () => answerReviewCard(card.card_id, true);
    const forgotten = document.createElement("button");
    forgotten.textContent = "没记住";
    forgotten.className = "hidden";
    forgotten.onclick = () => answerReviewCard(card.card_id, false);
    reveal.onclick = () => {
      answer.classList.remove("hidden");
      reveal.classList.add("hidden");
      remembered.classList.remove("hidden");
      forgotten.classList.remove("hidden");
    };
    actions.append(reveal, remembered, forgotten);
    item.append(question, answer, actions);
    list.appendChild(item);
  });
}

async function answerReviewCard(cardId, correct) {
  await api(`/api/study/cards/${cardId}/answer`, {
    method: "POST",
    body: JSON.stringify({correct}),
  });
  await refreshStudy();
  showToast(correct ? "下次复习已延后" : "这张卡明天再复习");
}

function renderExams() {
  const list = $("#exam-list");
  list.replaceChildren();
  if (!studyState.overview.exams.length) {
    list.innerHTML = '<div class="empty">添加考试后可以生成逐日冲刺计划。</div>';
    return;
  }
  studyState.overview.exams.forEach((exam) => {
    const item = createStudyItem(exam.name, exam.exam_at);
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
      await api(`/api/study/exams/${exam.exam_id}/generate`, {
        method: "POST",
        body: "{}",
      });
      await refreshStudy();
      showToast("冲刺任务已生成");
    };
    actions.appendChild(generate);
    item.append(countdown, detail, actions);
    list.appendChild(item);
  });
}

function renderPapers() {
  const list = $("#paper-list");
  list.replaceChildren();
  if (!studyState.overview.papers.length) {
    list.innerHTML = '<div class="empty">添加论文后会生成问题、方法、结果和结论提纲。</div>';
    return;
  }
  studyState.overview.papers.forEach((paper) => {
    const item = createStudyItem(
      paper.title,
      `${paper.authors || "未知作者"} · ${paper.year || "年份未知"}`,
    );
    const venue = document.createElement("p");
    venue.textContent = paper.venue || "未填写会议或期刊";
    const outline = document.createElement("pre");
    outline.textContent = paper.outline;
    const actions = document.createElement("div");
    actions.className = "study-actions";
    [
      ["queued", "待读"],
      ["reading", "在读"],
      ["done", "已读"],
    ].forEach(([status, label]) => {
      const button = document.createElement("button");
      button.textContent = label;
      if (paper.status === status) button.style.background = "#dcefe7";
      button.onclick = async () => {
        await api(`/api/study/papers/${paper.paper_id}/status`, {
          method: "POST",
          body: JSON.stringify({status}),
        });
        await refreshStudy();
      };
      actions.appendChild(button);
    });
    item.append(venue, outline, actions);
    list.appendChild(item);
  });
}

function setupStudyForms() {
  $("#task-form").elements.due_at.value = localDateTime(24);
  $("#plan-day").value = todayString();
  $("#task-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    data.due_at = data.due_at.replace("T", " ");
    data.estimated_minutes = Number(data.estimated_minutes);
    try {
      await api("/api/study/tasks", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      event.target.elements.due_at.value = localDateTime(24);
      await refreshStudy();
      showToast("学习任务已加入");
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#generate-plan").onclick = async () => {
    try {
      const data = await api("/api/study/plan", {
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
  $("#note-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    try {
      await api("/api/study/notes", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      await refreshStudy();
      showToast("摘要和复习卡已生成");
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
      await api("/api/study/exams", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      event.target.elements.exam_at.value = localDateTime(24 * 7);
      await refreshStudy();
      showToast("考试已添加");
    } catch (error) {
      showToast(error.message);
    }
  };
  $("#paper-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    try {
      await api("/api/study/papers", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      await refreshStudy();
      showToast("论文阅读卡已生成");
    } catch (error) {
      showToast(error.message);
    }
  };
  $$("#study-tabs button").forEach((button) => {
    button.onclick = () => {
      $$("#study-tabs button").forEach((item) =>
        item.classList.toggle("active", item === button)
      );
      $$(".study-pane").forEach((pane) =>
        pane.classList.toggle(
          "active",
          pane.id === `study-pane-${button.dataset.studyTab}`,
        )
      );
    };
  });
  const studyNav = document.querySelector('[data-view="study"]');
  studyNav.addEventListener("click", () => {
    refreshStudy().catch((error) => showToast(error.message));
  });
}

setupStudyForms();
