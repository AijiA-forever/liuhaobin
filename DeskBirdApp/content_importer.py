"""课程资料与 PDF 上传内容解析。"""

import base64
import io
import os
import re
import zipfile
from xml.etree import ElementTree

from study_common import DomainError


MAX_UPLOAD_BYTES = 20 * 1024 * 1024
MAX_EXTRACTED_CHARS = 120000


def decode_upload(value, max_bytes=MAX_UPLOAD_BYTES):
    text = str(value or "").strip()
    if not text:
        raise DomainError("没有收到上传文件")
    if "," in text and text.lower().startswith("data:"):
        text = text.split(",", 1)[1]
    try:
        data = base64.b64decode(text, validate=True)
    except (ValueError, TypeError):
        raise DomainError("上传文件编码不正确")
    if not data:
        raise DomainError("上传文件为空")
    if len(data) > max_bytes:
        raise DomainError("文件超过 20 MB，暂时无法导入")
    return data


def extract_material_text(filename, data):
    name = os.path.basename(str(filename or "")).strip()
    suffix = os.path.splitext(name)[1].lower()
    if suffix == ".docx":
        text = _extract_docx(data)
    elif suffix == ".pptx":
        text = _extract_pptx(data)
    elif suffix == ".pdf":
        text = extract_pdf_text(data)["text"]
    elif suffix in (".txt", ".md"):
        text = _decode_text(data)
    elif suffix in (".doc", ".ppt"):
        raise DomainError("暂不支持旧版 .doc/.ppt，请另存为 .docx 或 .pptx")
    else:
        raise DomainError("课程资料只支持 .pdf、.docx、.pptx、.txt 和 .md")
    cleaned = _clean_text(text)
    if not cleaned:
        raise DomainError("没有从文档中提取到可读文字")
    return cleaned[:MAX_EXTRACTED_CHARS]


def extract_pdf_text(data):
    if not data.lstrip().startswith(b"%PDF-"):
        raise DomainError("上传文件不是有效的 PDF")
    try:
        from pypdf import PdfReader
    except ImportError:
        raise DomainError("PDF 解析组件未安装，请先执行 pip install pypdf")

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")
            except Exception:
                raise DomainError("PDF 已加密，无法提取文字")
        pages = []
        for page in reader.pages:
            try:
                pages.append(page.extract_text() or "")
            except Exception:
                pages.append("")
        title = ""
        try:
            title = str((reader.metadata or {}).get("/Title") or "").strip()
        except Exception:
            title = ""
        return {
            "title": title,
            "page_count": len(reader.pages),
            "text": _clean_text("\n\n".join(pages))[:MAX_EXTRACTED_CHARS],
        }
    except DomainError:
        raise
    except Exception as error:
        raise DomainError("PDF 解析失败：{}".format(error))


def _extract_docx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [
                name
                for name in archive.namelist()
                if name == "word/document.xml"
                or re.fullmatch(
                    r"word/(header|footer|footnotes|endnotes)\d*\.xml", name
                )
            ]
            parts = [_paragraph_text(archive.read(name), "p", "t") for name in names]
    except (zipfile.BadZipFile, KeyError):
        raise DomainError("无法读取 Word 文档，请确认文件是有效的 .docx")
    return "\n".join(part for part in parts if part.strip())


def _extract_pptx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            slides = sorted(
                (
                    name
                    for name in archive.namelist()
                    if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
                ),
                key=lambda name: int(re.search(r"(\d+)", name).group(1)),
            )
            parts = []
            for index, name in enumerate(slides, start=1):
                text = _paragraph_text(archive.read(name), "p", "t")
                if text.strip():
                    parts.append("第{}页\n{}".format(index, text))
    except (zipfile.BadZipFile, KeyError):
        raise DomainError("无法读取 PowerPoint，请确认文件是有效的 .pptx")
    return "\n".join(parts)


def _paragraph_text(data, paragraph_tag, text_tag):
    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError:
        return ""
    paragraphs = []
    for element in root.iter():
        if _local_name(element.tag) != paragraph_tag:
            continue
        texts = [
            child.text or ""
            for child in element.iter()
            if _local_name(child.tag) == text_tag
        ]
        line = "".join(texts).strip()
        if line:
            paragraphs.append(line)
    return "\n".join(paragraphs)


def _local_name(tag):
    return str(tag).rsplit("}", 1)[-1]


def _decode_text(data):
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise DomainError("文本文件编码无法识别，请另存为 UTF-8")


def _clean_text(text):
    value = str(text or "").replace("\x00", "").replace("\r\n", "\n")
    value = re.sub(r"[ \t\u3000]+", " ", value)
    value = re.sub(r"\n{3,}", "\n\n", value)
    return value.strip()
