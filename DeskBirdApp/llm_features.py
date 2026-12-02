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
        "请把下面的课程笔记整理成 JSON，不要输出 Markdown。"
        '格式：{"summary":"不超过120字的中文摘要",'
        '"keywords":["2到6个关键词"],'
        '"cards":[{"question":"问题","answer":"答案"}]}。'
        "复习卡最多生成 5 张，问题和答案必须来自笔记事实。"
    )
    raw = _text(
        [
            {"role": "system", "content": prompt},
            {
                "role": "user",
                "content": "标题：{}\n课程笔记：\n{}".format(title, content),
            },
        ]
    )
    data = _json_object(raw)
    summary = str(data.get("summary") or "").strip()
    keywords = [
        str(item).strip()
        for item in data.get("keywords", [])
        if str(item).strip()
    ][:8]
    cards = []
    for item in data.get("cards", []):
        if not isinstance(item, dict):
            continue
        question = str(item.get("question") or "").strip()
        answer = str(item.get("answer") or "").strip()
        if question and answer:
            cards.append({"question": question, "answer": answer})
        if len(cards) >= 5:
            break
    if not summary or not keywords or not cards:
        raise llm.LLMError("模型返回的笔记分析不完整")
    return {"summary": summary, "keywords": keywords, "cards": cards}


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
