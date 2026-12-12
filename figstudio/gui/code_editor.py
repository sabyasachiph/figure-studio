"""Small Python editor with an independent undo history per panel."""
import keyword
import re

from PySide6.QtCore import Qt
from PySide6.QtGui import (
    QColor, QFontDatabase, QSyntaxHighlighter, QTextCharFormat, QTextCursor, QTextDocument,
)
from PySide6.QtWidgets import QPlainTextDocumentLayout, QPlainTextEdit


class PythonHighlighter(QSyntaxHighlighter):
    tokens = re.compile(
        r"""(?P<comment>\#.*)|(?P<triple>'''|"{3})"""
        r"""|(?P<string>'(?:\\.|[^'\\])*'?|"(?:\\.|[^"\\])*"?)"""
        r"|(?P<number>\b\d+(?:\.\d*)?(?:[eE][+-]?\d+)?\b)"
        r"|(?P<keyword>\b(?:" + "|".join(keyword.kwlist) + r")\b)"
        r"|(?P<call>\b\w+(?=\())"
    )
    quotes = ("", "'''", '"""')

    def __init__(self, doc: QTextDocument):
        super().__init__(doc)
        self.formats = {}
        for role, color in {"comment": "#66778D", "string": "#087353", "number": "#A54E14",
                            "keyword": "#923C91", "call": "#215FB1"}.items():
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            self.formats[role] = fmt

    def highlightBlock(self, text: str) -> None:
        pos = 0
        state = max(0, self.previousBlockState())
        self.setCurrentBlockState(0)
        while pos < len(text) or state:
            start = pos
            if state:
                end = text.find(self.quotes[state], pos)
                pos = len(text) if end < 0 else end + 3
                if end < 0:
                    self.setCurrentBlockState(state)
                state = 0
                kind = "string"
            else:
                match = self.tokens.search(text, pos)
                if not match:
                    break
                start, pos = match.span()
                kind = match.lastgroup
                if kind == "triple":
                    state = self.quotes.index(match.group())
                    kind = "string"
            self.setFormat(start, pos - start, self.formats[kind])


class CodeEditor(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setObjectName("editor")
        self.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.setPlaceholderText("Paste Python code here or describe your plot below.")
        font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        font.setFamilies(["Menlo", "Monaco", "Courier New", font.family()])
        font.setFixedPitch(True)
        font.setPixelSize(13)
        self.setFont(font)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * 4)
        self.setMinimumHeight(134)
        self.documents: dict[str, QTextDocument] = {}

    def document_for(self, panel_id: str, code: str) -> QTextDocument:
        if panel_id not in self.documents:
            doc = QTextDocument(self)
            doc.setDocumentLayout(QPlainTextDocumentLayout(doc))
            doc.setDefaultFont(self.font())
            doc.setDocumentMargin(9)
            doc.setPlainText(code)
            PythonHighlighter(doc)
            self.documents[panel_id] = doc
        return self.documents[panel_id]

    def show_code(self, panel_id: str, code: str) -> None:
        doc = self.document_for(panel_id, code)
        if self.document() != doc:
            self.setDocument(doc)

    def replace_code(self, panel_id: str, code: str) -> None:
        doc = self.documents.get(panel_id)
        if doc is None or doc.toPlainText() == code:
            return
        cursor = QTextCursor(doc)
        cursor.beginEditBlock()
        cursor.select(QTextCursor.Document)
        cursor.insertText(code)
        cursor.endEditBlock()

    def forget(self, panel_id: str) -> None:
        doc = self.documents.pop(panel_id, None)
        if doc is not None:
            if doc == self.document():
                blank = QTextDocument(self)
                blank.setDocumentLayout(QPlainTextDocumentLayout(blank))
                self.setDocument(blank)
            doc.deleteLater()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Tab and event.modifiers() == Qt.NoModifier:
            self.insertPlainText("    ")
        else:
            super().keyPressEvent(event)
