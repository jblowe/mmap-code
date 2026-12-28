#!/usr/bin/env python3
"""MMAP Photo Tagger: drop photos, choose their metadata, file them by site and subject."""
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QImage, QImageIOHandler, QImageReader, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QProgressDialog, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget)

import core

APP_NAME = "MMAP Photo Tagger"
VISIBLE_ROWS = 10
ROW_HEIGHT = 64
THUMB = QSize(76, 56)
THUMB_COL, NAME_COL, AUTHOR_COL, TITLE_COL, SUBJECT_COL, DATE_COL = range(6)
WIDTHS = (86, 210, 190, 240, 190, 120)
OUTLINES = {"red": "#d32f2f", "amber": "#e69500"}


class Combo(QComboBox):
    """A dropdown that does not change when the table is scrolled over it."""

    def __init__(self, editable=False):
        super().__init__()
        self.setFocusPolicy(Qt.StrongFocus)
        self.setEditable(editable)
        if editable:
            self.setInsertPolicy(QComboBox.NoInsert)

    def wheelEvent(self, event):
        event.ignore()


class Cell(QFrame):
    """An input with a small note under it and an optional coloured outline."""

    def __init__(self, widget):
        super().__init__()
        self.setObjectName("cell")
        self.widget = widget
        self.note = QLabel()
        self.note.setStyleSheet("font-size: 11px; color: #777;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(1)
        layout.addWidget(widget)
        layout.addWidget(self.note)
        self.mark(None)

    def mark(self, colour, note="", tip=""):
        border = OUTLINES.get(colour, "transparent")
        self.setStyleSheet(f"#cell {{ border: 2px solid {border}; border-radius: 4px; }}")
        self.colour = colour
        self.note.setText(self.note.fontMetrics().elidedText(note, Qt.ElideRight, 220))
        self.setToolTip(tip)


class Viewer(QDialog):
    """One photo as large as the screen allows. Click or press Esc to close."""

    def __init__(self, parent, path):
        super().__init__(parent)
        self.setWindowTitle(path.name)
        screen = parent.screen().availableGeometry()
        room = QSize(screen.width() - 80, screen.height() - 120)
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            # the size is that of the stored picture, which may lie on its side
            turned = bool(reader.transformation() & QImageIOHandler.TransformationRotate90)
            box = room.transposed() if turned else room
            if size.width() > box.width() or size.height() > box.height():
                reader.setScaledSize(size.scaled(box, Qt.KeepAspectRatio))
        image = reader.read()
        picture = QLabel(alignment=Qt.AlignCenter)
        if image.isNull():
            picture.setText("This photo cannot be shown.")
            picture.setMinimumSize(360, 160)
        else:
            picture.setPixmap(QPixmap.fromImage(image))
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(picture)

    def mouseReleaseEvent(self, event):
        self.accept()


class Row:
    def __init__(self, window, photo):
        self.window, self.photo = window, photo
        data = window.data
        self.auto_title = False
        self.why = ""
        self.name_item = None

        self.author = Combo()
        self.author.addItems(["", *data["authors"]])
        for i, full in enumerate(data["authors"].values(), 1):
            self.author.setItemData(i, full, Qt.ToolTipRole)
        self.author.setCurrentText(core.guess_author(photo["author"], data["authors"]))

        self.date = QLineEdit(photo["date"])
        self.date.setPlaceholderText("YYYY-MM-DD")

        self.title = Combo(editable=True)
        self.fill_titles()

        self.subject = Combo()
        subject = core.match_subject(photo["subject"], data["subjects"])
        extra = [subject] if subject and subject not in data["subjects"] else []
        self.subject.addItems(["", *data["subjects"], *extra])
        self.subject.setCurrentText(subject)

        self.cells = [Cell(w) for w in (self.author, self.title, self.subject, self.date)]
        self.author.currentTextChanged.connect(self.refresh)
        self.subject.currentTextChanged.connect(self.refresh)
        self.title.currentTextChanged.connect(self.title_edited)
        self.date.editingFinished.connect(self.date_edited)

    def day_sites(self):
        return self.window.data["sites"].get(core.parse_date(self.date.text()), [])

    def fill_titles(self):
        """List the sites of the photo's date, and choose one if it is safe to."""
        sites = self.day_sites()
        typed = "" if self.auto_title else self.title.currentText().strip()
        current = typed or core.match_site(self.photo["title"], sites)
        suggestion, self.why = core.suggest_site(sites, self.photo["here"])
        self.auto_title = not current
        self.title.blockSignals(True)
        self.title.clear()
        self.title.addItems(["", *(s["name"] for s in sites)])
        self.title.setCurrentText(current or suggestion)
        self.title.blockSignals(False)

    def title_edited(self):
        self.auto_title = False
        self.refresh()

    def date_edited(self):
        self.fill_titles()
        self.refresh()

    def values(self):
        return (self.author.currentText(), self.title.currentText().strip(),
                self.subject.currentText(), core.parse_date(self.date.text()) or "")

    def bad_date(self):
        text = self.date.text().strip()
        return bool(text) and not core.parse_date(text)

    def author_disagrees(self):
        key, now = self.author.currentText(), self.photo["author"]
        if not now:
            return False
        return not key or not core.author_agrees(now, key, self.window.data["authors"][key])

    def destination(self):
        """(folder, problems): where Save would put this photo."""
        author, title, subject, day = self.window.written(self)
        now = self.photo
        return core.classify(author or now["author"], title or now["title"],
                             subject or now["subject"], day,
                             self.window.data["sites"], self.window.data["subjects"])

    def show_destination(self):
        if not self.name_item:
            return
        folder, problems = self.destination()
        path = self.photo["path"]
        where = f"{folder.as_posix()}: {', '.join(problems)}" if problems else folder.as_posix()
        tip = f"Save puts it in: {where}"
        if problems and core.in_site_folder(path):
            where = f"stays in its folder: {', '.join(problems)}"
            tip = (f"Already filed, so it is not moved: {', '.join(problems)}.\n"
                   f"Saved to a different folder, it would go to {core.UNCLASSIFIED}.")
        self.name_item.setText(f"{path.name}\n→ {where}")
        self.name_item.setToolTip(f"{path}\n{tip}")

    def refresh(self, *_):
        author, title, subject, date = self.cells
        now = self.photo
        if self.author_disagrees():
            author.mark("red", f"in photo: {now['author']}",
                        f"The photo says: {now['author']}\n" +
                        ("It will be replaced." if self.author.currentText() else
                         "It will be left as it is."))
        else:
            full = self.window.data["authors"].get(self.author.currentText(), "")
            author.mark(None, "" if full else "not set", full)

        chosen = self.title.currentText().strip()
        sites = [s["name"] for s in self.day_sites()]
        if not chosen:
            title.mark("amber", self.why)
        elif now["title"] and chosen != now["title"]:
            title.mark("amber", f"in photo: {now['title']}", f"Replaces: {now['title']}")
        elif chosen not in sites:
            title.mark("amber", "not a listed site for this date")
        else:
            title.mark(None, self.why if self.auto_title else "")

        chosen = self.subject.currentText()
        if now["subject"] and chosen and chosen != now["subject"]:
            subject.mark("amber", f"in photo: {now['subject']}", f"Replaces: {now['subject']}")
        else:
            subject.mark(None, "" if chosen else "not set")

        if self.bad_date():
            date.mark("red", "use YYYY-MM-DD")
        else:
            date.mark(None, "" if self.date.text().strip() else "no date")
        self.show_destination()
        self.window.update_status()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setAcceptDrops(True)
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        self.imported = folder / "sites.csv"
        try:
            self.data = core.load_data(self.imported)
        except ValueError as e:
            QMessageBox.warning(self, APP_NAME, f"The imported site list is unreadable: {e}")
            self.data = core.load_data()
        self.rows, self.thumbs = [], []

        self.drop = QPushButton("Drop photos or folders here, or click to browse")
        self.drop.setMinimumHeight(52)
        self.drop.setStyleSheet("border: 1px dashed gray; border-radius: 6px;")
        self.drop.clicked.connect(self.browse)

        self.table = QTableWidget(0, len(WIDTHS))
        self.table.setHorizontalHeaderLabels(
            ["", "Filename", "Author", "Title (site)", "Subject", "Date"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.table.horizontalHeader()
        for i, width in enumerate(WIDTHS):
            self.table.setColumnWidth(i, width)
        header.setSectionResizeMode(NAME_COL, QHeaderView.Stretch)

        # the "set all rows" dropdowns, kept over their columns
        self.above = QWidget()
        self.above.setFixedHeight(34)
        self.all_label = QLabel("Set all rows:", self.above)
        self.all_author = Combo()
        self.all_author.addItems(["Author…", *self.data["authors"]])
        self.all_subject = Combo()
        self.all_subject.addItems(["Subject…", *self.data["subjects"]])
        for combo in (self.all_author, self.all_subject):
            combo.setParent(self.above)
        self.all_author.activated.connect(lambda: self.set_all(self.all_author, "author"))
        self.all_subject.activated.connect(lambda: self.set_all(self.all_subject, "subject"))
        header.sectionResized.connect(self.place_above)
        header.geometriesChanged.connect(self.place_above)
        self.table.horizontalScrollBar().valueChanged.connect(self.place_above)

        self.status = QLabel()
        self.save_button = QPushButton("Save to folder…")
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        clear = QPushButton("Clear")
        clear.clicked.connect(self.clear)
        remove = QPushButton("Remove selected")
        remove.clicked.connect(self.remove_selected)
        sites = QPushButton("Import site list…")
        sites.clicked.connect(self.import_sites)
        QShortcut(QKeySequence.Delete, self.table, self.remove_selected)
        self.table.cellClicked.connect(self.enlarge)

        bottom = QHBoxLayout()
        bottom.addWidget(self.status, 1)
        for button in (sites, remove, clear, self.save_button):
            button.setAutoDefault(False)
            bottom.addWidget(button)

        body = QWidget()
        layout = QVBoxLayout(body)
        layout.addWidget(self.drop)
        layout.addWidget(self.above)
        layout.addWidget(self.table, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(body)
        self.setMinimumWidth(900)
        self.resize(1080, 260)

        self.thumb_timer = QTimer(self)
        self.thumb_timer.timeout.connect(self.next_thumbnail)
        self.update_status()

    # --- layout ------------------------------------------------------------

    def place_above(self, *_):
        left = self.table.x() - self.above.x() + self.table.frameWidth()
        header = self.table.horizontalHeader()

        def at(column):
            return left + header.sectionViewportPosition(column)

        self.all_label.setGeometry(at(NAME_COL) + 4, 4, header.sectionSize(NAME_COL) - 8, 26)
        for combo, column in ((self.all_author, AUTHOR_COL), (self.all_subject, SUBJECT_COL)):
            combo.setGeometry(at(column) + 6, 3, header.sectionSize(column) - 12, 28)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QTimer.singleShot(0, self.place_above)

    def fit_height(self):
        """As tall as the photos need, up to VISIBLE_ROWS or the screen."""
        rows = min(len(self.rows), VISIBLE_ROWS)
        self.centralWidget().layout().activate()
        chrome = self.height() - self.table.viewport().height()
        wanted = chrome + rows * ROW_HEIGHT
        screen = self.screen().availableGeometry()
        self.resize(self.width(), min(wanted, screen.height() - 60))
        if self.frameGeometry().bottom() > screen.bottom():
            self.move(self.x(), max(screen.top(), screen.bottom() - self.frameGeometry().height()))

    # --- photos ------------------------------------------------------------

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        event.acceptProposedAction()
        # let the drag finish before any message box opens
        QTimer.singleShot(0, lambda: self.add(paths))

    def browse(self):
        pattern = " ".join("*" + s for s in sorted(core.IMAGE_SUFFIXES))
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose photos", "", f"Photos ({pattern})")
        self.add(paths)

    def add(self, paths):
        listed = {row.photo["path"] for row in self.rows}
        new = [p for p in core.find_images(paths) if p not in listed]
        if not new:
            return
        # no wait cursor: setting one crashes Qt on recent macOS
        self.status.setText(f"Reading {len(new)} photo{'' if len(new) == 1 else 's'}…")
        self.status.repaint()
        try:
            photos = core.read_photos(new)
        except (OSError, RuntimeError) as e:
            self.update_status()
            QMessageBox.critical(self, APP_NAME, f"Could not read the photos:\n{e}")
            return
        for photo in photos:
            self.append(photo)
        self.fit_height()
        self.update_status()
        if len(photos) < len(new):
            QMessageBox.warning(self, APP_NAME,
                                f"{len(new) - len(photos)} files could not be read as photos.")

    def append(self, photo):
        row, at = Row(self, photo), self.table.rowCount()
        self.rows.append(row)
        self.table.insertRow(at)
        thumb = QTableWidgetItem()
        thumb.setTextAlignment(Qt.AlignCenter)
        thumb.setToolTip("Click to see the whole photo")
        name = row.name_item = QTableWidgetItem()
        for column, item in ((THUMB_COL, thumb), (NAME_COL, name)):
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.setItem(at, column, item)
        for column, cell in zip((AUTHOR_COL, TITLE_COL, SUBJECT_COL, DATE_COL), row.cells):
            self.table.setCellWidget(at, column, cell)
        row.refresh()
        self.thumbs.append((thumb, photo["path"]))
        self.thumb_timer.start(0)

    def next_thumbnail(self):
        if not self.thumbs:
            self.thumb_timer.stop()
            return
        item, path = self.thumbs.pop(0)
        reader = QImageReader(str(path))
        reader.setAutoTransform(True)
        size = reader.size()
        if size.isValid():
            box = QSize(max(THUMB.width(), THUMB.height()), max(THUMB.width(), THUMB.height()))
            reader.setScaledSize(size.scaled(box, Qt.KeepAspectRatio))
        image = reader.read()
        if image.isNull():
            item.setText("no preview")
        else:
            item.setData(Qt.DecorationRole, QPixmap.fromImage(
                image.scaled(THUMB, Qt.KeepAspectRatio, Qt.SmoothTransformation)))

    def enlarge(self, row, column):
        if column == THUMB_COL:
            Viewer(self, self.rows[row].photo["path"]).exec()

    def set_all(self, combo, field):
        value = combo.currentText()
        chosen = {i.row() for i in self.table.selectionModel().selectedRows()}
        if combo.currentIndex() > 0:
            for i, row in enumerate(self.rows):
                if not chosen or i in chosen:
                    getattr(row, field).setCurrentText(value)
        combo.setCurrentIndex(0)

    def remove_selected(self):
        chosen = sorted({i.row() for i in self.table.selectionModel().selectedRows()}, reverse=True)
        for i in chosen:
            self.thumbs = [t for t in self.thumbs if t[1] != self.rows[i].photo["path"]]
            self.table.removeRow(i)
            del self.rows[i]
        self.fit_height()
        self.update_status()

    def clear(self):
        self.thumbs.clear()
        self.rows.clear()
        self.table.setRowCount(0)
        self.fit_height()
        self.update_status()

    def update_status(self):
        if not hasattr(self, "save_button"):
            return
        n = len(self.rows)
        parts = [f"{n} photo{'' if n == 1 else 's'}"]
        missing = sum(not row.title.currentText().strip() for row in self.rows)
        if missing:
            parts.append(f"{missing} without a site")
        differ = sum(row.author_disagrees() for row in self.rows)
        if differ:
            parts.append(f"{differ} with a different author")
        unclassified = sum(bool(row.destination()[1]) and not core.in_site_folder(row.photo["path"])
                           for row in self.rows)
        if unclassified:
            parts.append(f"{unclassified} will be Unclassified")
        parts.append(f"lists built {self.data['built']}")
        self.status.setText(" · ".join(parts))
        self.save_button.setEnabled(n > 0)

    # --- site list ---------------------------------------------------------

    def import_sites(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import a site list", "",
                                              "Site lists (*.csv *.tsv *.txt)")
        if not path:
            return
        try:
            sites = core.parse_sites_csv(path)
            if not sites:
                raise ValueError("no dated sites found in the file")
            self.imported.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, self.imported)
            self.data = core.load_data(self.imported)
        except (OSError, ValueError, UnicodeError) as e:
            QMessageBox.warning(self, APP_NAME, f"Could not import the site list:\n{e}")
            return
        for row in self.rows:
            row.date_edited()
        QMessageBox.information(
            self, APP_NAME, f"Imported {sum(map(len, sites.values()))} sites on {len(sites)} dates.")

    # --- saving ------------------------------------------------------------

    def save(self):
        if any(row.bad_date() for row in self.rows):
            QMessageBox.warning(self, APP_NAME, "Correct the dates outlined in red first.")
            return
        root = self.choose_folder()
        if not root:
            return
        plans, kept, unclassified = [], 0, 0
        for row in self.rows:
            folder, problems = row.destination()
            if problems:
                current = core.stays_in(row.photo["path"], root)
                if current is None:
                    unclassified += 1
                else:
                    folder, kept = current, kept + 1
            plans.append((row, folder))
        moved = sum(core.filed_root(row.photo["path"]) == root
                    or core.stays_in(row.photo["path"], root) is not None for row, _ in plans)
        replaced = sum(row.author_disagrees() and bool(row.author.currentText()) for row in self.rows)
        question = (f"File {len(plans)} photo{'' if len(plans) == 1 else 's'} in\n{root}\n\n"
                    f"{len(plans) - unclassified - kept} by site and subject, "
                    f"{unclassified} in {core.UNCLASSIFIED}.")
        if kept:
            question += f"\n{kept} incomplete but already filed: they stay where they are."
        if moved < len(plans):
            question += f"\n{len(plans) - moved} will be copied; the originals are not changed."
        if moved:
            question += f"\n{moved} are already in this folder; any you changed will be updated or moved."
        if replaced:
            question += f"\nThe author in {replaced} of them will be replaced."
        clashes = core.already_there([row.photo["path"] for row, _ in plans], root)
        if clashes:
            listed = [f"{path.name} is in {', '.join(folders)}" for path, folders in clashes.items()]
            if len(listed) > 8:
                listed[8:] = [f"and {len(listed) - 8} more"]
            question = (f"WARNING: {len(clashes)} of these photos have the name of a file already "
                        f"in this folder:\n\n" + "\n".join(listed) +
                        f"\n\nNothing will be overwritten, but you may get duplicates.\n\n"
                        f"{question}\n\nSave anyway?")
            answer = QMessageBox.warning(self, APP_NAME, question,
                                         QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        else:
            answer = QMessageBox.question(self, APP_NAME, question)
        if answer != QMessageBox.Yes:
            return
        progress = QProgressDialog("Saving…", "Stop", 0, len(plans), self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        saved, failed = {}, []
        for i, (row, folder) in enumerate(plans):
            path = row.photo["path"]
            progress.setLabelText(f"Saving {path.name}")
            progress.setValue(i)
            QApplication.processEvents()
            if progress.wasCanceled():
                break
            try:
                write = core.changes(row.photo, *self.written(row))
                saved[row], _ = core.place(path, root, folder, write)
            except (OSError, RuntimeError) as e:
                failed.append(f"{path.name}: {e}")
        progress.setValue(len(plans))
        self.reload(saved)
        message = f"Filed {len(saved)} of {len(plans)} photos in\n{root}"
        if unclassified:
            message += (f"\n\nTo finish the unclassified ones later, drop the "
                        f"{core.UNCLASSIFIED} folder on the app and save to the same folder.")
        if failed:
            message += "\n\nFailed:\n" + "\n".join(failed[:15])
        QMessageBox.information(self, APP_NAME, message)

    def choose_folder(self):
        """Ask for the destination, suggesting the one the photos came from or the last used."""
        settings = QSettings(APP_NAME, APP_NAME)
        filed = (core.filed_root(row.photo["path"]) for row in self.rows)
        start = next((str(f) for f in filed if f), settings.value("destination", ""))
        chosen = QFileDialog.getExistingDirectory(
            self, "Choose or create the folder to file the photos in", start)
        if not chosen:
            return None
        root = core.output_root(chosen)
        settings.setValue("destination", str(root))
        return root

    def written(self, row):
        author, title, subject, date = row.values()
        return self.data["authors"].get(author, ""), title, subject, date

    def reload(self, saved):
        """Show the saved rows as their new files now are. saved is {row: path}."""
        fresh = {p["path"]: p for p in core.read_photos(list(dict.fromkeys(saved.values())))}
        for row, path in saved.items():
            if path in fresh:
                row.photo = fresh[path]
                row.refresh()


def selftest():
    """For the build: can the packaged app write and read back a photo?"""
    import tempfile
    data = core.load_data()
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "ທົດສອບ ทดสอบ.jpg"
        image = QImage(16, 16, QImage.Format_RGB32)
        image.fill(Qt.gray)
        assert image.save(str(path), "JPG"), "no JPEG support"
        full = next(v for v in data["authors"].values() if ":" in v)
        photo = core.read_photos([path])[0]
        write = core.changes(photo, full, "Tham Din", "Feature", "2026-12-03")
        filed, _ = core.place(path, Path(folder) / "out", "2026_12_03 Tham Din/Feature", write)
        now = core.read_photos([filed])[0]
        assert (now["author"], now["title"], now["subject"], now["date"]) == \
            (full.strip(), "Tham Din", "Feature", "2026-12-03"), now
        assert core.read_photos([path])[0]["title"] == "", "the original was changed"


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    if "--selftest" in sys.argv:
        try:
            selftest()
        except Exception as e:
            Path("selftest-error.txt").write_text(repr(e), encoding="utf-8")
            print(repr(e), file=sys.stderr)
            return 1
        return 0
    window = Window()
    window.show()
    paths = [a for a in app.arguments()[1:] if os.path.exists(a)]
    if paths:
        QTimer.singleShot(0, lambda: window.add(paths))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
