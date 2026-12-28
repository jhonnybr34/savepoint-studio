"""Índice consultável das referências importadas na memória pessoal."""

import re
from urllib.parse import quote
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QLineEdit,
    QTreeWidget,
    QTreeWidgetItem,
    QHeaderView,
)
from savepoint.biblioteca.memoria import search_key
from savepoint.widgets import text, line, combo, btn, safe


def index(rows):
    found = {}

    def add(src, title, link):
        value = title.strip().strip("*")
        if not value:
            return
        found[link] = dict(source=src, title=value, category=subject, link=link)

    for item in sorted(rows, key=lambda r: r["title"]):
        kind = search_key(item["title"])
        group = (
            "Clip Studio"
            if "clip" in kind
            else "Saint11"
            if "saint11" in kind
            else "Pixelblog"
            if "pixelblog" in kind
            else None
        )
        if not group:
            continue
        subject = group
        for s in item["notes"].splitlines():
            if s.startswith("## "):
                subject = re.sub(r"\s*\(\d+\)$", "", s[3:].strip())
                continue
            if group == "Pixelblog":
                for title, url in re.findall(
                    r"\[(.+?)\]\((https://www\.slynyrd\.com/blog/[^ )]+)\)", s
                ):
                    add(group, title, url)
            if group == "Saint11":
                m = re.search(r"^\|\s*([^|]+\.(?:gif|png))\s*\|\s*([^|]+)", s, re.I)
                if m and "/" not in m[1]:
                    add(group, m[2], "https://saint11.art/img/pixel-tutorials/" + quote(m[1]))
            if group == "Clip Studio":
                m = re.match(r"^- (\d+)\s+(.+)", s)
                if m:
                    add(group, m[2], "https://tips.clip-studio.com/pt-br/articles/" + m[1])
                m = re.match(r"^\|\s*([0-9, ]+)\s*\|\s*([^|]+)", s)
                if m:
                    for num in re.findall(r"\d+", m[1]):
                        add(
                            group,
                            m[2].strip() + " · " + num,
                            "https://tips.clip-studio.com/pt-br/articles/" + num,
                        )
                m = re.search(
                    r"\[\d+\]\((https://(?:tips\.clip-studio\.com|www\.clipstudio\.net)/[^)]+)\):\s*(.+)",
                    s,
                )
                if m:
                    add(group, m[2], m[1])
    return list(found.values())


def coverage(rows):
    data = index(rows)
    by_link = {item["link"]: item for item in data}
    for row in data:
        row.update(status="Só link", key="")
    for item in rows:
        if item.get("purpose") != "Estudo" or item.get("state") == "Recusado":
            continue
        lines = item["notes"].splitlines()
        if len(lines) < 3 or lines[0] not in ("Resumo pessoal", "Revisado pelo artista"):
            continue
        row = by_link.get(lines[1])
        if row and not row["key"]:
            row["status"] = "Revisado" if lines[0] == "Revisado pelo artista" else "Com resumo"
            row["key"] = str(item["id"])
    return data


def show(parent, query=""):
    data = coverage(parent.lib.items(0))
    d = QDialog(parent)
    d.resize(930, 635)
    d.setWindowTitle("Tutoriais pessoais   •   Memória pessoal")
    lay = QVBoxLayout(d)
    lay.addWidget(text("Referências dos seus estudos", "headline"))
    lay.addWidget(
        text(
            "Índice local do Pixelblog, Saint11 e Clip Studio. Os links vêm dos catálogos importados. Somente Abrir fonte acessa o site.",
            "muted",
            True,
        )
    )
    q = QLineEdit()
    q.setPlaceholderText("Buscar tema, autor ou número da aula…")
    if query:
        q.setText(query)
    elif parent.scope == -1:
        q.setText(parent.query.text())
    src = combo(["Todas as fontes", "Clip Studio", "Saint11", "Pixelblog"])
    count = text("", "section")
    status = combo(["Toda a cobertura", "Só link", "Com resumo", "Revisado"])
    lay.addLayout(line(q, src, status, count))
    table = QTreeWidget()
    table.setRootIsDecorated(False)
    table.setHeaderLabels(["Aula ou assunto", "Tema", "Fonte", "Cobertura"])
    table.setColumnWidth(1, 190)
    table.setColumnWidth(2, 120)
    table.setColumnWidth(3, 130)
    table.header().setStretchLastSection(False)
    table.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
    lay.addWidget(table, 1)
    detail = text("", "muted", True)
    detail.setMinimumHeight(55)
    lay.addWidget(detail)

    def current():
        i = table.currentItem()
        return i.data(0, Qt.ItemDataRole.UserRole) if i else None

    def select():
        row = current()
        detail.setText(
            (row["title"] + "\n" + row["link"])
            if row
            else "Importe os catálogos de estudo em Minha biblioteca."
            if not data
            else "Nenhuma correspondência."
        )

    def filter_rows(*unused):
        table.clear()
        for row in data:
            if src.currentIndex() and row["source"] != src.currentText():
                continue
            if status.currentIndex() and status.currentText() != row["status"]:
                continue
            body = search_key(" ".join(row.values()))
            if not all(w in body for w in search_key(q.text()).split()):
                continue
            it = QTreeWidgetItem([row["title"], row["category"], row["source"], row["status"]])
            it.setData(0, Qt.ItemDataRole.UserRole, row)
            it.setToolTip(0, safe(row["title"]))
            table.addTopLevelItem(it)
        if table.topLevelItemCount():
            table.setCurrentItem(table.topLevelItem(0))
        count.setText(f"{table.topLevelItemCount()} / {len(data)}")
        select()

    def open_link():
        row = current()
        if row:
            QDesktopServices.openUrl(QUrl(row["link"]))

    def save():
        row = current()
        if not row:
            return
        from PySide6.QtWidgets import QPlainTextEdit, QCheckBox
        from savepoint.widgets import form, warn

        notes = QPlainTextEdit()
        notes.setPlaceholderText(
            "Quando usar, como aplicar e o que evitar. Registre a técnica com suas palavras."
        )
        reviewed = QCheckBox("Conferi esta orientação na fonte")
        key = int(row["key"]) if row["key"] else None
        if key:
            old = next(i for i in parent.lib.items(0) if i["id"] == key)
            notes.setPlainText("\n".join(old["notes"].splitlines()[2:]))
            reviewed.setChecked(row["status"] == "Revisado")
        if not form(
            d,
            "Ficha pessoal do tutorial",
            [("", text(row["title"], "section", True)), ("", notes), ("", reviewed)],
        ):
            return
        note = notes.toPlainText().strip()
        if not note or len(note) > 6000:
            return warn(d, "Registre uma orientação de até 6.000 caracteres.")
        meta = dict(
            title=row["title"][:160],
            category=row["source"],
            purpose="Estudo",
            notes=("Revisado pelo artista" if reviewed.isChecked() else "Resumo pessoal")
            + "\n"
            + row["link"]
            + "\n"
            + note,
            state="Referência",
        )
        if key:
            parent.lib.edit(key, meta)
        else:
            key = parent.lib.add(0, meta)
        d.accept()
        parent.load(0, key)

    table.itemSelectionChanged.connect(select)
    q.textChanged.connect(filter_rows)
    src.currentIndexChanged.connect(filter_rows)
    status.currentIndexChanged.connect(filter_rows)
    filter_rows()
    lay.addLayout(
        line(
            btn("Registrar ou revisar estudo", save),
            None,
            btn("Voltar", d.reject),
            btn("Abrir fonte", open_link, "primary"),
        )
    )
    d.exec()
