"""模型增强能力。所有输出都要经过本地校验，失败时由调用方回退到规则算法。"""

import datetime
import json
import re

import llm


def _json_object(text):
    value = (text or "").strip()
    match = re.search(r"\{.*\}", value, re.S)
    if not match:
        raise llm.LLMError("模型没有返回 JSON 对象")
    try:
        result = json.loads(match.group(0))
    except ValueError:
        raise llm.LLMError("模型返回的 JSON 格式不正确")
    if not isinstance(result, dict):
        raise llm.LLMError("模型返回内容不是对象")
    return result


def _text(messages, timeout=45):
    response = llm.chat(messages, timeout=timeout)
    content = response.get("content")
    if not isinstance(content, str) or not content.strip():
        raise llm.LLMError("模型没有返回内容")
    return content.strip()


def analyze_note(title, content):
    prompt = (
        "请把下面的课程笔记或课件整理成 JSON，不要输出 Markdown。"
        '格式：{"summary":"不超过120字的中文摘要",'
        '"keywords":["2到6个关键词"],'
        '"focus_points":["必须掌握的重点"],'
        '"optional_points":["了解即可或非重点"],'
        '"cards":[{"question":"问题","answer":"答案",'
        '"importance":"high|medium|low","reason":"为什么属于该层级"}]}。'
        "复习卡最多生成 10 张，问题和答案必须来自材料事实。"
        "重要度只能使用 high、medium、low：定义、核心概念、考试高频、"
        "方法步骤和易混点用 high；例子、背景和补充说明可标为 low。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": "标题：{}\n课程材料：\n{}".format(
                    title, _clip_text(content, 30000)
                ),
            },
        ],
        timeout=75,
    )
    data = _json_object(raw)
    summary = str(data.get("summary") or "").strip()
    keywords = [
        str(item).strip()
        for item in data.get("keywords", [])
        if str(item).strip()
    ][:8]
    focus_points = _string_list(data.get("focus_points"))[:8]
    optional_points = _string_list(data.get("optional_points"))[:8]
    cards = []
    for item in data.get("cards", []):
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        answer = str(item.get("answer") or "").strip()
        importance = str(item.get("importance") or "medium").strip().lower()
        if importance not in ("high", "medium", "low"):
            importance = "medium"
        reason = str(item.get("reason") or "").strip()
        if question and answer:
            cards.append(
                {
                    "question": question,
                    "answer": answer,
                    "importance": importance,
                    "reason": reason,
                }
            )
        if len(cards) >= 10:
            break
    if not summary or not keywords or not cards:
        raise llm.LLMError("模型返回的笔记分析不完整")
    return {
        "summary": summary,
        "keywords": keywords,
        "focus_points": focus_points,
        "optional_points": optional_points,
        "cards": cards,
    }


def analyze_paper(title, abstract, notes=""):
    prompt = (
        "请阅读论文摘要和用户笔记，整理为 JSON，不要输出 Markdown。"
        '格式：{"outline":["研究问题：...","方法：...","结果：...","结论与局限：..."]}。'
        "只根据提供内容总结，不能编造数据。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": "标题：{}\n摘要：{}\n笔记：{}".format(
                    title,
                    abstract,
                    notes,
                ),
            },
        ]
    )
    data = _json_object(raw)
    outline = [
        str(item).strip()
        for item in data.get("outline", [])
        if str(item).strip()
    ][:8]
    if not outline:
        raise llm.LLMError("模型返回的论文提纲为空")
    return outline


def analyze_pdf_paper(title, text):
    prompt = (
        "请阅读论文正文，生成可用于精读的结构化阅读卡。只输出 JSON，"
        "不要输出 Markdown。格式："
        '{"outline":["研究问题：...","核心方法：...","实验设计：...",'
        '"主要结果：...","贡献：...","局限与可追问点：..."],'
        '"key_terms":["术语"],'
        '"reading_questions":["阅读时应该验证的问题"]}。'
        "必须区分论文实际陈述与你的概括，不能编造实验、数据或结论。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": "标题：{}\n论文正文：\n{}".format(
                    title, _clip_text(text, 28000)
                ),
            },
        ],
        timeout=90,
    )
    data = _json_object(raw)
    outline = _string_list(data.get("outline"))[:10]
    if not outline:
        raise llm.LLMError("模型返回的论文阅读卡为空")
    return {
        "outline": outline,
        "key_terms": _string_list(data.get("key_terms"))[:10],
        "reading_questions": _string_list(data.get("reading_questions"))[:10],
    }


def extract_mistakes(text, course="", source_title=""):
    prompt = (
        "从课程材料中提取确实是“题目、学生错误、正确答案、解析”的错题记录。"
        "如果材料是普通课件，只提取其中明确存在题目与答案的练习。"
        "只输出 JSON，不要输出 Markdown。格式："
        '{"mistakes":[{"topic":"知识点","question":"题目",'
        '"my_answer":"材料中明确给出的错误答案，没有则空字符串",'
        '"correct_answer":"正确答案","explanation":"解析或纠错要点"}]}。'
        "最多 20 条，不能把普通正文虚构为错题；没有可用错题时返回空数组。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": "课程：{}\n来源：{}\n材料：\n{}".format(
                    course or "未分类",
                    source_title or "上传文档",
                    _clip_text(text, 30000),
                ),
            },
        ],
        timeout=75,
    )
    data = _json_object(raw)
    items = []
    for item in data.get("mistakes", []):
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        answer = str(item.get("correct_answer") or "").strip()
        if not question or not answer:
            continue
        items.append(
            {
                "topic": str(item.get("topic") or course or "综合练习").strip(),
                "question": question,
                "my_answer": str(item.get("my_answer") or "").strip(),
                "correct_answer": answer,
                "explanation": str(item.get("explanation") or "").strip(),
            }
        )
        if len(items) >= 20:
            break
    if not items:
        raise llm.LLMError("材料中没有找到可提取的题目与答案")
    return items


def answer_paper_question(title, text, outline, history, question):
    history_text = "\n".join(
        "{}\n助手：{}".format(
            "问：{}".format(item.get("question", "")),
            item.get("answer", ""),
        )
        for item in history[-6:]
        if item.get("mode") == "ask"
    )
    prompt = (
        "你正在陪学生精读论文。只能依据提供的论文正文和已有对话回答，"
        "不确定时明确说明。先回答问题，再根据新信息优化结构化阅读卡。"
        "只输出 JSON，不要输出 Markdown。格式："
        '{"answer":"回答","outline":["研究问题：...","核心方法：...",'
        '"实验设计：...","主要结果：...","贡献：...","局限与可追问点：..."]}。'
        "outline 是新版完整阅读卡，不得删除仍然成立的原有要点。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": (
                    "标题：{}\n已有阅读卡：\n{}\n最近对话：\n{}\n"
                    "与本次问题最相关的正文：\n{}\n学生问题：{}"
                ).format(
                    title,
                    outline or "尚未生成",
                    history_text or "无",
                    _paper_context(text, question, 26000),
                    question,
                ),
            },
        ],
        timeout=90,
    )
    data = _json_object(raw)
    answer = str(data.get("answer") or "").strip()
    updated_outline = _string_list(data.get("outline"))[:12]
    if not answer:
        raise llm.LLMError("模型没有返回问答内容")
    return {"answer": answer, "outline": updated_outline}


def translate_paper_text(text, selected_text, target_language="中文"):
    prompt = (
        "把下面选中的论文原文准确翻译为{}。保留术语、公式编号和引用标记，"
        "不要补充原文没有的结论。只输出译文。".format(target_language)
    )
    return _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": "论文上下文（只用于消歧）：\n{}\n\n选中原文：\n{}".format(
                    _paper_context(text, selected_text, 10000),
                    _clip_text(selected_text, 8000),
                ),
            },
        ],
        timeout=60,
    )


def _clip_text(text, limit):
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    return value[:limit]


def _string_list(value):
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def _paper_context(text, focus, limit):
    value = str(text or "").strip()
    if len(value) <= limit:
        return value
    paragraphs = [
        item.strip()
        for item in re.split(r"\n+", value)
        if len(item.strip()) >= 30
    ]
    terms = {
        term.lower()
        for term in re.findall(
            r"[\u4e00-\u9fff]{2,8}|[A-Za-z][A-Za-z0-9_+-]{2,}", focus or ""
        )
    }
    ranked = []
    for index, paragraph in enumerate(paragraphs):
        score = sum(
            3 if term in paragraph.lower() else 0 for term in terms
        )
        if index < 2:
            score += 2
        if index == len(paragraphs) - 1:
            score += 1
        ranked.append((score, index, paragraph))
    selected = []
    used = set()
    size = 0
    for _score, index, paragraph in sorted(ranked, reverse=True):
        if index in used:
            continue
        if selected and size + len(paragraph) > limit:
            break
        selected.append((index, paragraph))
        used.add(index)
        size += len(paragraph)
        if size >= limit:
            break
    return "\n\n".join(paragraph for _index, paragraph in sorted(selected))


def parse_reminder(text, now=None):
    current = now or datetime.datetime.now()
    prompt = (
        "把用户的中文提醒请求解析为 JSON，不要输出 Markdown。"
        '格式：{"content":"提醒内容","remind_at":"YYYY-MM-DD HH:MM",'
        '"repeat_type":"once|daily|interval","repeat_interval":整数}。'
        f"当前时间是 {current.strftime('%Y-%m-%d %H:%M')}。"
        "时间必须明确；无法确定时返回空对象。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {"role": "user", "content": text},
        ],
        timeout=30,
    )
    data = _json_object(raw)
    content = str(data.get("content") or "").strip()
    remind_at = str(data.get("remind_at") or "").strip()
    repeat_type = str(data.get("repeat_type") or "once")
    try:
        datetime.datetime.strptime(remind_at, "%Y-%m-%d %H:%M")
        interval = int(data.get("repeat_interval") or 0)
    except (TypeError, ValueError):
        raise llm.LLMError("模型返回的提醒时间格式不正确")
    if not content or repeat_type not in ("once", "daily", "interval"):
        raise llm.LLMError("模型返回的提醒内容不完整")
    if repeat_type == "interval" and interval <= 0:
        raise llm.LLMError("模型返回的间隔时间不正确")
    return {
        "content": content,
        "remind_at": remind_at,
        "repeat_type": repeat_type,
        "repeat_interval": interval,
    }
