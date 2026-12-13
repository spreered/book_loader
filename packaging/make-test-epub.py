"""Write a small DRM-free EPUB for the smoke test: make-test-epub.py OUT.epub"""

import sys

from ebooklib import epub

book = epub.EpubBook()
book.set_identifier("book-loader-smoke-test")
book.set_title("Smoke Test")
book.set_language("en")
book.add_author("book-loader")

chapter = epub.EpubHtml(title="Chapter 1", file_name="ch1.xhtml", lang="en")
chapter.content = (
    "<h1>Chapter 1</h1>"
    "<p>The quick brown fox jumps over the lazy dog.</p>"
    "<p>繁體中文測試：這是一段中文文字。</p>"
    "<p><em>Italic</em>, <strong>bold</strong>, and a ligature: office, ﬁne.</p>"
)
book.add_item(chapter)
book.toc = (chapter,)
book.add_item(epub.EpubNcx())
book.add_item(epub.EpubNav())
book.spine = ["nav", chapter]

epub.write_epub(sys.argv[1], book)
