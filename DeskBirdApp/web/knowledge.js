const knowledgeState = {
  notes: [],
  cards: [],
};

function createKnowledgeItem(title, meta) {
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

async function refreshKnowledge() {
  const data = await api("/api/knowledge/overview");
  knowledgeState.notes = data.notes || [];
  knowledgeState.cards = data.cards || [];
  renderNotes();
  renderReviewCards();
}

function renderNotes() {
  const list = $("#note-list");
  list.replaceChildren();
  if (!knowledgeState.notes.length) {
    list.innerHTML = '<div class="empty">粘贴课程笔记后会生成摘要和复习卡。</div>';
    return;
  }
  knowledgeState.notes.forEach((note) => {
    const item = createKnowledgeItem(note.title, note.course || "未分类");
    const summary = document.createElement("p");
    summary.textContent = note.summary;
    const keywords = document.createElement("p");
    keywords.textContent = `关键词：${note.keywords}`;
    item.append(summary, keywords);
    list.appendChild(item);
  });
}

async function answerReviewCard(cardId, correct) {
  await api(`/api/knowledge/cards/${cardId}/answer`, {
    method: "POST",
    body: JSON.stringify({correct}),
  });
  await refreshKnowledge();
  showToast(correct ? "下次复习已延后" : "这张卡明天再复习");
}

function renderReviewCards() {
  const list = $("#card-list");
  list.replaceChildren();
  if (!knowledgeState.cards.length) {
    list.innerHTML = '<div class="empty">今天没有到期复习卡。</div>';
    return;
  }
  knowledgeState.cards.forEach((card) => {
    const item = createKnowledgeItem(card.note_title, card.course || "复习");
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

function setupKnowledgeForms() {
  $("#note-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    try {
      await api("/api/knowledge/notes", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      await refreshKnowledge();
      showToast("摘要和复习卡已生成");
    } catch (error) {
      showToast(error.message);
    }
  };
  document.querySelector('[data-view="knowledge"]').addEventListener("click", () => {
    refreshKnowledge().catch((error) => showToast(error.message));
  });
}

setupKnowledgeForms();
