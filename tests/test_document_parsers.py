from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import pytest

from app.documents.parsers import extract_document_elements, extract_text_from_document


def test_extract_text_from_docx_bytes(tmp_path: Path):
    docx_path = tmp_path / "复习.docx"
    with ZipFile(docx_path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "word/document.xml",
            """
            <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
              <w:body>
                <w:p><w:r><w:t>RIP 路由协议复习</w:t></w:r></w:p>
                <w:p><w:r><w:t>OSPF 使用链路状态算法</w:t></w:r></w:p>
              </w:body>
            </w:document>
            """,
        )

    text = extract_text_from_document("复习.docx", docx_path.read_bytes())

    assert "RIP 路由协议复习" in text
    assert "OSPF 使用链路状态算法" in text


def test_extract_text_from_pptx_bytes_is_rejected(tmp_path: Path):
    pptx_path = tmp_path / "第9讲 复习.pptx"
    with ZipFile(pptx_path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "ppt/slides/slide1.xml",
            """
            <p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
                   xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
              <p:cSld>
                <p:spTree>
                  <p:sp><p:txBody><a:p><a:r><a:t>网络测试评价指标</a:t></a:r></a:p></p:txBody></p:sp>
                </p:spTree>
              </p:cSld>
            </p:sld>
            """,
        )

    with pytest.raises(ValueError, match="只支持 .txt 和 .docx 文件"):
        extract_text_from_document("第9讲 复习.pptx", pptx_path.read_bytes())


def test_extract_pptx_elements_are_rejected(tmp_path: Path):
    pptx_path = tmp_path / "第9讲 复习.pptx"
    with ZipFile(pptx_path, "w", ZIP_DEFLATED) as archive:
        archive.writestr(
            "ppt/slides/slide2.xml",
            """
            <p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
                   xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
              <p:cSld><p:spTree>
                <p:sp><p:txBody><a:p><a:r><a:t>路由引入</a:t></a:r></a:p></p:txBody></p:sp>
                <p:sp><p:txBody><a:p><a:r><a:t>RIP 和 OSPF 需要双向引入</a:t></a:r></a:p></p:txBody></p:sp>
              </p:spTree></p:cSld>
            </p:sld>
            """,
        )

    with pytest.raises(ValueError, match="只支持 .txt 和 .docx 文件"):
        extract_document_elements("第9讲 复习.pptx", pptx_path.read_bytes())
