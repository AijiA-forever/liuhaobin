const knowledgeState = {
  notes: [],
  cards: [],
  mistakes: [],
  weakPoints: [],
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
  knowledgeState.mistakes = data.mistakes || [];
  knowledgeState.weakPoints = data.weak_points || [];
  renderNotes();
  renderReviewCards();
  renderWeakPoints();
  renderMistakes();
}

function renderWeakPoints() {
  const list = $("#weak-list");
  list.replaceChildren();
  if (!knowledgeState.weakPoints.length) {
    list.innerHTML = '<div class="empty">暂无薄弱点。答错复习卡或录入错题后会形成排名。</div>';
    return;
  }
  knowledgeState.weakPoints.forEach((point, index) => {
    const item = createKnowledgeItem(
      point.topic,
      `${point.course} · 薄弱分 ${point.score}`,
    );
    item.classList.add("weak-item");
    const rank = document.createElement("div");
    rank.className = "weak-rank";
    rank.textContent = String(index + 1).padStart(2, "0");
    const detail = document.createElement("p");
    detail.textContent =
      `错题 ${point.mistake_count} 条 · 复习卡答错 ${point.wrong_card_count} 次`;
    item.prepend(rank);
    item.appendChild(detail);
    list.appendChild(item);
  });
}

function renderMistakes() {
  const list = $("#mistake-list");
  list.replaceChildren();
  if (!knowledgeState.mistakes.length) {
    list.innerHTML = '<div class="empty">还没有错题。记录后会持续参与薄弱点排名。</div>';
    return;
  }
  knowledgeState.mistakes.forEach((mistake) => {
    const item = createKnowledgeItem(
      mistake.topic,
      `${mistake.course || "未分类"} · ${mistake.status === "mastered" ? "已掌握" : "待复习"}`,
    );
    const question = document.createElement("p");
    question.textContent = `题目：${mistake.question}`;
    const answers = document.createElement("p");
    answers.textContent =
      `我的答案：${mistake.my_answer || "未填写"} · 正确答案：${mistake.correct_answer}`;
    item.append(question, answers);
    if (mistake.explanation) {
      const explanation = document.createElement("p");
      explanation.textContent = `解析：${mistake.explanation}`;
      item.appendChild(explanation);
    }
    const actions = document.createElement("div");
    actions.className = "study-actions";
    const review = document.createElement("button");
    review.textContent = mistake.status === "mastered" ? "重新打开" : "标记已掌握";
    review.onclick = async () => {
      await api(`/api/knowledge/mistakes/${mistake.mistake_id}/review`, {
        method: "POST",
        body: JSON.stringify({mastered: mistake.status !== "mastered"}),
      });
      await refreshKnowledge();
      showToast(mistake.status === "mastered" ? "已重新加入错题本" : "已标记掌握");
    };
    actions.appendChild(review);
    item.appendChild(actions);
    list.appendChild(item);
  });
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
  $("#mistake-form").onsubmit = async (event) => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(event.target).entries());
    try {
      await api("/api/knowledge/mistakes", {
        method: "POST",
        body: JSON.stringify(data),
      });
      event.target.reset();
      await refreshKnowledge();
      showToast("错题已加入，薄弱点排名已更新");
    } catch (error) {
      showToast(error.message);
    }
  };
  document.querySelector('[data-view="knowledge"]').addEventListener("click", () => {
    refreshKnowledge().catch((error) => showToast(error.message));
  });
}

setupKnowledgeForms();
