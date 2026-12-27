"""Syntax highlighting for common development languages."""

from __future__ import annotations

from PySide6.QtCore import QRegularExpression
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

KEYWORDS = {
    "python": ["def", "class", "return", "if", "elif", "else", "for", "while", "import", "from", "as", "try",
               "except", "finally", "with", "lambda", "yield", "pass", "raise", "in", "is", "not", "and", "or",
               "None", "True", "False", "async", "await"],
    "js": ["function", "const", "let", "var", "return", "if", "else", "for", "while", "import", "export",
           "from", "class", "new", "this", "try", "catch", "throw", "async", "await", "null", "true", "false"],
    "php": ["function", "class", "return", "if", "else", "foreach", "while", "public", "private", "protected",
            "namespace", "use", "new", "try", "catch", "throw", "echo", "null", "true", "false"],
}


def language_for(path: str) -> str:
    lower = path.lower()
    if lower.endswith(".py"):
        return "python"
    if lower.endswith((".js", ".jsx", ".ts", ".tsx")):
        return "js"
    if lower.endswith(".php"):
        return "php"
    return ""


class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document, language: str = "python") -> None:
        super().__init__(document)
        self.rules = []
        keyword_fmt = QTextCharFormat()
        keyword_fmt.setForeground(QColor("#e28aa0"))
        keyword_fmt.setFontWeight(QFont.Weight.Bold)
        string_fmt = QTextCharFormat()
        string_fmt.setForeground(QColor("#b8d69a"))
        comment_fmt = QTextCharFormat()
        comment_fmt.setForeground(QColor("#6f666b"))
        number_fmt = QTextCharFormat()
        number_fmt.setForeground(QColor("#d9b98a"))
        words = KEYWORDS.get(language, [])
        if words:
            pattern = r"\b(" + "|".join(words) + r")\b"
            self.rules.append((QRegularExpression(pattern), keyword_fmt))
        self.rules.append((QRegularExpression(r'"[^"\\]*(\\.[^"\\]*)*"|\'[^\'\\]*(\\.[^\'\\]*)*\''), string_fmt))
        self.rules.append((QRegularExpression(r"\b\d+(\.\d+)?\b"), number_fmt))
        comment_marker = "#" if language in ("python", "") else "//"
        self.rules.append((QRegularExpression(comment_marker + r".*$"), comment_fmt))

    def highlightBlock(self, text: str) -> None:
        for regex, fmt in self.rules:
            it = regex.globalMatch(text)
            while it.hasNext():
                match = it.next()
                self.setFormat(match.capturedStart(), match.capturedLength(), fmt)
