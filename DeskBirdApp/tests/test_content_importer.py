import io
import unittest
import zipfile
from unittest import mock

import content_importer
from content_importer import extract_material_text
from study_common import DomainError


def build_zip(parts):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, content in parts.items():
            archive.writestr(name, content)
    return output.getvalue()


class ContentImporterTest(unittest.TestCase):
    def test_extracts_docx_paragraphs(self):
        data = build_zip(
            {
                "word/document.xml": (
                    '<w:document xmlns:w="urn:w"><w:body>'
                    "<w:p><w:r><w:t>事务具有原子性。</w:t></w:r></w:p>"
                    "<w:p><w:r><w:t>隔离级别控制并发异常。</w:t></w:r></w:p>"
                    "</w:body></w:document>"
                )
            }
        )
        text = extract_material_text("数据库.docx", data)
        self.assertIn("事务具有原子性", text)
        self.assertIn("隔离级别", text)

    def test_extracts_powerpoint_slides_in_order(self):
        data = build_zip(
            {
                "ppt/slides/slide2.xml": (
                    '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><a:p>'
                    "<a:t>第二页：实验结果</a:t></a:p></p:sld>"
                ),
                "ppt/slides/slide1.xml": (
                    '<p:sld xmlns:p="urn:p" xmlns:a="urn:a"><a:p>'
                    "<a:t>第一页：研究问题</a:t></a:p></p:sld>"
                ),
            }
        )
        text = extract_material_text("论文汇报.pptx", data)
        self.assertLess(text.index("研究问题"), text.index("实验结果"))
        self.assertIn("第1页", text)

    def test_rejects_legacy_powerpoint(self):
        with self.assertRaises(DomainError):
            extract_material_text("旧课件.ppt", b"not-a-zip")

    def test_extracts_pdf_material_text(self):
        with mock.patch.object(
            content_importer,
            "extract_pdf_text",
            return_value={"title": "", "page_count": 3, "text": "PDF 课件正文"},
        ):
            text = extract_material_text("课程资料.pdf", b"%PDF-test")
        self.assertEqual("PDF 课件正文", text)


if __name__ == "__main__":
    unittest.main()
