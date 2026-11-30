const readingState = {
  papers: [],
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
    list.innerHTML = '<div class="empty">添加论文后会生成问题、方法、结果和结论提纲。</div>';
    return;
  }
  readingState.papers.forEach((paper) => {
    const item = createReadingItem(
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

function setupReadingForms() {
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
  document.querySelector('[data-view="reading"]').addEventListener("click", () => {
    refreshReading().catch((error) => showToast(error.message));
  });
}

setupReadingForms();
