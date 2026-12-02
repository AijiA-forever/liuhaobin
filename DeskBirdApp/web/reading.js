const readingState = {
  papers: [],
  activePaperId: null,
  activePaper: null,
  turns: [],
};

function createReadingItem(title, meta) {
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

async function refreshReading() {
  const data = await api("/api/reading/overview");
  readingState.papers = data.papers || [];
  renderPapers();
}

function renderPapers() {
  const list = $("#paper-list");
  list.replaceChildren();
  if (!readingState.papers.length) {
    list.innerHTML = '<div class="empty">导入 PDF 后会生成阅读卡，并进入论文队列。</div>';
    return;
  }
  readingState.papers.forEach((paper) => {
    const meta = [
      paper.authors || "未知作者",
      paper.year || "年份未知",
      paper.page_count ? `${paper.page_count} 页` : "",
      paper.turn_count ? `${paper.turn_count} 条阅读记录` : "",
    ].filter(Boolean).join(" · ");
    const item = createReadingItem(paper.title, meta);
    item.style.borderColor =
      paper.paper_id === readingState.activePaperId ? "var(--orange)" : "";
    const venue = document.createElement("p");
    venue.textContent = paper.venue || "未填写会议或期刊";
    const outline = document.createElement("pre");
    outline.textContent = paper.outline;
    const actions = document.createElement("div");
    actions.className = "study-actions";
    if (paper.file_name) {
      const open = document.createElement("button");
      open.textContent = "打开原文与辅助工具";
      open.onclick = () =>
        openPaper(paper.paper_id).catch((error) => showToast(error.message));
      actions.appendChild(open);
    }
    [
      ["queued", "待读"],
      ["reading", "在读"],
      ["done", "已读"],
    ].forEach(([status, label]) => {
      const button = document.createElement("button");
      button.textContent = label;
      if (paper.status === status) button.style.background = "#dcefe7";
      button.onclick = async () => {
        await api(`/api/reading/papers/${paper.paper_id}/status`, {
          method: "POST",
          body: JSON.stringify({status}),
        });
        await refreshReading();
      };
      actions.appendChild(button);
    });
    item.append(venue, outline, actions);
    list.appendChild(item);
  });
}

async function openPaper(paperId) {
  const data = await api(`/api/reading/papers/${paperId}`);
  readingState.activePaperId = paperId;
  readingState.activePaper = data.paper;
  readingState.turns = data.turns || [];
  const paper = data.paper;
  $("#paper-preview-title").textContent = paper.title;
  $("#paper-active-outline").textContent = paper.outline || "尚未生成阅读卡。";
  $("#paper-active-notes").textContent = paper.notes || "";
  const preview = $("#paper-preview");
  const empty = $("#paper-preview-empty");
  const open = $("#open-pdf");
  if (paper.file_name) {
    const url = `/api/reading/papers/${paper.paper_id}/file`;
    preview.src = url;
    preview.classList.remove("hidden");
    empty.classList.add("hidden");
    open.href = url;
    open.classList.remove("hidden");
  } else {
    preview.src = "about:blank";
    preview.classList.add("hidden");
    empty.classList.remove("hidden");
    empty.textContent = "这篇论文只有摘要，没有可预览的原始文件。";
    open.classList.add("hidden");
  }
  renderPaperTurns();
  renderPapers();
  selectReadingTool("ask");
  $("#paper-workspace").scrollIntoView({behavior: "smooth", block: "start"});
}

function renderPaperTurns() {
  const log = $("#paper-chat-log");
  log.replaceChildren();
  const turns = readingState.turns.filter((turn) => turn.mode === "ask");
  if (!turns.length) {
    log.innerHTML = '<div class="empty">还没有提问。可以从核心创新、方法、实验结果或局限开始。</div>';
    return;
  }
  turns.forEach((turn) => {
    const question = document.createElement("article");
    question.className = "paper-turn user";
    question.innerHTML = "<strong>我的问题</strong>";
    const questionText = document.createElement("p");
    questionText.textContent = turn.question;
    question.appendChild(questionText);
    const answer = document.createElement("article");
    answer.className = "paper-turn";
    answer.innerHTML = "<strong>论文助手</strong>";
    const answerText = document.createElement("p");
    answerText.textContent = turn.answer;
    answer.appendChild(answerText);
    log.append(question, answer);
  });
  log.scrollTop = log.scrollHeight;
}

function selectReadingTool(name) {
  $$("#reading-tool-tabs button").forEach((button) => {
    button.classList.toggle("active", button.dataset.readingTool === name);
  });
  $$("[data-reading-pane]").forEach((pane) => {
    pane.classList.toggle("active", pane.dataset.readingPane === name);
  });
}

function setupReadingForms() {
  $("#paper-import-form").onsubmit = async (event) => {
    event.preventDefault();
    const form = event.target;
    const file = form.elements.file.files[0];
    if (!file) return;
    const button = form.querySelector('button[type="submit"]');
    try {
      const result = await runBusy(button, "正在解析 PDF 并生成阅读卡…", async () =>
        api("/api/reading/import-pdf", {
          method: "POST",
          body: JSON.stringify({
            filename: file.name,
            title: form.elements.title.value,
            authors: form.elements.authors.value,
            year: form.elements.year.value,
            data_base64: await fileToBase64(file),
          }),
        }),
      );
      form.reset();
      await refreshReading();
      await openPaper(result.paper.paper_id);
      showToast(result.warning || "PDF 与结构化阅读卡已生成");
    } catch (error) {
      showToast(error.message);
    }
  };

  $("#paper-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    try {
      await api("/api/reading/papers", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      await refreshReading();
      showToast("论文阅读卡已生成");
    } catch (error) {
      showToast(error.message);
    }
  };

  $("#paper-ask-form").onsubmit = async (event) => {
    event.preventDefault();
    if (!readingState.activePaperId) {
      showToast("请先选择一篇 PDF");
      return;
    }
    const form = event.target;
    const button = form.querySelector('button[type="submit"]');
    const question = form.elements.question.value.trim();
    if (!question) return;
    try {
      const result = await runBusy(button, "正在阅读论文并回答…", () =>
        api(`/api/reading/papers/${readingState.activePaperId}/ask`, {
          method: "POST",
          body: JSON.stringify({question}),
        }),
      );
      readingState.turns.push(result.turn);
      readingState.activePaper = result.paper;
      $("#paper-active-outline").textContent = result.paper.outline;
      form.reset();
      renderPaperTurns();
      await refreshReading();
      showToast("回答已生成，阅读卡已根据问答更新");
    } catch (error) {
      showToast(error.message);
    }
  };

  $("#paper-translate-form").onsubmit = async (event) => {
    event.preventDefault();
    if (!readingState.activePaperId) {
      showToast("请先选择一篇 PDF");
      return;
    }
    const form = event.target;
    const button = form.querySelector('button[type="submit"]');
    const text = form.elements.text.value.trim();
    if (!text) return;
    try {
      const result = await runBusy(button, "正在结合上下文翻译…", () =>
        api(`/api/reading/papers/${readingState.activePaperId}/translate`, {
          method: "POST",
          body: JSON.stringify({text}),
        }),
      );
      const output = $("#paper-translation");
      output.textContent = result.translation;
      output.classList.remove("hidden");
      showToast("原文已翻译");
    } catch (error) {
      showToast(error.message);
    }
  };

  $$("#reading-tool-tabs button").forEach((button) => {
    button.onclick = () => selectReadingTool(button.dataset.readingTool);
  });
  document.querySelector('[data-view="reading"]').addEventListener("click", () => {
    refreshReading().catch((error) => showToast(error.message));
  });
}

setupReadingForms();
