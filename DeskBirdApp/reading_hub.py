"""阅读域: 论文题录、状态和结构化阅读提纲。"""

from study_common import (
    DATETIME_FORMAT,
    DomainError,
    connect_database,
    now_or_default,
    split_sentences,
)


class ReadingStore:
    def __init__(self, db_path):
        self.db_path = db_path
        with connect_database(db_path) as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS paper (
                    paper_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    authors TEXT NOT NULL DEFAULT '',
                    venue TEXT NOT NULL DEFAULT '',
                    year TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'queued',
                    abstract TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    outline TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def add_paper(
        self,
        title,
        abstract,
        authors="",
        venue="",
        year="",
        notes="",
        outline=None,
        now=None,
    ):
        name = (title or "").strip()
        abstract_text = (abstract or "").strip()
        if not name or not abstract_text:
            raise DomainError("论文标题和摘要不能为空")
        outline_items = (
            [str(item).strip() for item in outline if str(item).strip()]
            if isinstance(outline, list)
            else []
        ) or build_paper_outline(abstract_text, notes)
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "INSERT INTO paper"
                "(title, authors, venue, year, abstract, notes, outline, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    name,
                    (authors or "").strip(),
                    (venue or "").strip(),
                    str(year or "").strip(),
                    abstract_text,
                    (notes or "").strip(),
                    "\n".join(outline_items),
                    now_or_default(now).strftime(DATETIME_FORMAT),
                ),
            )
            paper_id = cursor.lastrowid
        return self.get_paper(paper_id)

    def get_paper(self, paper_id):
        with connect_database(self.db_path) as connection:
            row = connection.execute(
                "SELECT * FROM paper WHERE paper_id = ?", (int(paper_id),)
            ).fetchone()
        return dict(row) if row else None

    def list_papers(self):
        with connect_database(self.db_path) as connection:
            rows = connection.execute(
                "SELECT * FROM paper ORDER BY paper_id DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def set_paper_status(self, paper_id, status):
        if status not in ("queued", "reading", "done"):
            raise DomainError("论文状态不正确")
        with connect_database(self.db_path) as connection:
            cursor = connection.execute(
                "UPDATE paper SET status = ? WHERE paper_id = ?",
                (status, int(paper_id)),
            )
        return self.get_paper(paper_id) if cursor.rowcount else None


def build_paper_outline(abstract, notes=""):
    text = "{}\n{}".format(abstract or "", notes or "")
    sentences = split_sentences(text)
    groups = [
        ("研究问题", ("问题", "挑战", "目的", "背景", "针对")),
        ("方法", ("提出", "方法", "模型", "算法", "框架", "设计")),
        ("结果", ("实验", "结果", "验证", "提高", "表明")),
        ("结论与局限", ("结论", "展望", "局限", "未来")),
    ]
    outline = []
    for label, cues in groups:
        match = next(
            (
                sentence
                for sentence in sentences
                if any(cue in sentence for cue in cues)
            ),
            "",
        )
        if match:
            outline.append("{}：{}".format(label, match))
    if not outline:
        outline = ["摘要：{}".format(sentence) for sentence in sentences[:4]]
    return outline
