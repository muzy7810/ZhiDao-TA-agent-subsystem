"""Bounded text extraction only. Never execute macros or follow document links."""
import hashlib
import io
import zipfile
from pathlib import PurePosixPath

from defusedxml.ElementTree import fromstring
from pypdf import PdfReader

MAX_BYTES = 10 * 1024 * 1024
MAX_TEXT = 20000


class TaskbookError(ValueError):
    pass


def extract_taskbook(filename, data):
    if not data or len(data) > MAX_BYTES:
        raise ValueError("项目书不能为空，且不能超过10 MB")
    name = (filename or "").replace("\\", "/").split("/")[-1][:200]
    suffix = PurePosixPath(name).suffix.lower()
    try:
        if suffix in {".md", ".txt"}:
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("gb18030")
        elif suffix == ".docx":
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                entries = z.infolist()
                if len(entries) > 2000 or sum(x.file_size for x in entries) > 30 * 1024 * 1024:
                    raise TaskbookError("DOCX展开内容超过限制")
                xml = z.read("word/document.xml")
                root = fromstring(xml)
                ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
                text = "\n".join("".join(p.itertext()) for p in root.iter(ns + "p"))
        elif suffix == ".pdf":
            reader = PdfReader(io.BytesIO(data))
            if reader.is_encrypted:
                raise TaskbookError("请先移除PDF密码再上传")
            if len(reader.pages) > 100:
                raise TaskbookError("PDF最多支持100页")
            chunks = []
            for page in reader.pages:
                # Prevent extremely large decompressed content streams from reaching layout parsing.
                stream = page.get_contents()
                if stream and len(stream.get_data()) > 2 * 1024 * 1024:
                    raise TaskbookError("PDF页面内容过大，请精简后上传")
                chunks.append(page.extract_text() or "")
                if sum(map(len, chunks)) > MAX_TEXT:
                    raise TaskbookError("项目书提取文字超过20000字，请精简后上传")
            text = "\n".join(chunks)
        else:
            raise TaskbookError("支持 PDF、DOCX、MD、TXT；旧版 DOC 请另存为 DOCX")
    except TaskbookError:
        raise
    except Exception as exc:
        raise ValueError("文件损坏、编码不支持或无法解析，请换用文字版PDF、DOCX或UTF-8文本") from exc
    text = text.strip()
    if not text or "\x00" in text:
        raise ValueError("未提取到有效文字；扫描件请先OCR或上传文字版文件")
    if len(text) > MAX_TEXT:
        raise ValueError("项目书提取文字超过20000字，请精简后上传")
    return text, {"filename": name, "sha256": hashlib.sha256(data).hexdigest(),
                  "bytes": len(data), "characters": len(text), "format": suffix[1:],
                  "extraction": "text-only", "original_retained": False}
