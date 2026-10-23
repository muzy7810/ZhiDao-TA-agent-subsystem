"""Text extraction only: no original uploads persisted, no OCR, bounded ZIP/PDF inputs."""

import io
import zipfile
from pathlib import Path

from fastapi import HTTPException

MAX_BYTES = 10 * 1024 * 1024
MAX_TEXT = 20000


def extract(filename, data):
    suffix = Path(filename or "").suffix.lower()
    try:
        if suffix in (".md", ".txt"):
            text = data.decode("utf-8-sig")
        elif suffix == ".docx":
            from docx import Document

            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > 30 * 1024 * 1024:
                    raise HTTPException(400, "文档解压后过大，请拆分文件")
            doc = Document(io.BytesIO(data))
            # Iterate body order so tables stay adjacent to their headings.
            from docx.table import Table
            from docx.text.paragraph import Paragraph

            parts = []
            for child in doc.element.body.iterchildren():
                if child.tag.endswith("}p"):
                    parts.append(Paragraph(child, doc).text)
                elif child.tag.endswith("}tbl"):
                    parts.extend(
                        " | ".join(c.text for c in row.cells) for row in Table(child, doc).rows
                    )
            text = "\n".join(parts)
        elif suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise HTTPException(400, "请先解除 PDF 加密后再导入")
            if len(reader.pages) > 100:
                raise HTTPException(400, "PDF 超过 100 页，请拆分后导入")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            raise HTTPException(
                400, "支持 PDF、DOCX、Markdown 和 UTF-8 TXT；旧版 DOC 请先转换为 DOCX"
            )
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "文件无法解析，请检查格式、编码或文件是否损坏") from None
    text = text.strip()
    if not text:
        raise HTTPException(400, "未提取到正文；扫描 PDF 请先进行文字识别再导入")
    if len(text) > MAX_TEXT:
        raise HTTPException(400, "正文超过 20000 字符，请拆分或精简后导入，未保存任何版本")
    return {
        "title": Path(filename).stem[:200],
        "content": text,
        "filename": filename,
        "notice": "请预览并校正正文后确认保存。系统仅保存确认后的文字版本，不保存原文件。",
    }
