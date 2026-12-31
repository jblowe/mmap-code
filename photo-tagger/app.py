#!/usr/bin/env python3
"""MMAP Photo Tagger: drop photos, choose their metadata, save it into them."""
import math
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, QSize, QStandardPaths, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QIcon, QImage, QImageIOHandler, QImageReader, QKeySequence,
                           QPainter, QPen, QPixmap, QPolygonF,
                           QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QDialog, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMainWindow,
                               QMessageBox, QPlainTextEdit, QProgressDialog, QPushButton, QTableWidget,
                               QTableWidgetItem, QToolButton, QVBoxLayout, QWidget)

import core

APP_NAME = "MMAP Photo Tagger"
VISIBLE_ROWS = 10
ROW_HEIGHT = 64
# photos read at a time, so that the progress bar can move
BATCH = 100
THUMB = QSize(76, 56)
THUMB_COL, NAME_COL, AUTHOR_COL, TITLE_COL, SUBJECT_COL, DATE_COL, COMMENT_COL, RATING_COL, DELETE_COL = range(9)
# Comments takes whatever width is left
WIDTHS = (86, 147, 170, 200, 170, 110, 210, 108, 36)
OUTLINES = {"red": "#d32f2f", "amber": "#e69500", "green": "#2e7d32"}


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


class Stars(QWidget):
    """
    Five stars, gold up to the rating. Click a star to rate; click the rating's
    own star again to remove it. The mouse shows what a click would give.
    """

    picked = Signal()           # by the user
    SIZE = 18

    def __init__(self, value=0):
        super().__init__()
        self.rating, self.hover = value, None
        self.setFixedSize(5 * self.SIZE, self.SIZE + 6)
        self.setFocusPolicy(Qt.TabFocus)     # no focus box after a click
        self.setMouseTracking(True)
        self.setCursor(Qt.PointingHandCursor)

    def value(self):
        return self.rating

    def pick(self, value):
        if value != self.rating:
            self.rating = value
            self.update()
            self.picked.emit()

    def star_at(self, event):
        return min(max(int(event.position().x()) // self.SIZE + 1, 1), 5)

    def mouseMoveEvent(self, event):
        self.hover = self.star_at(event)
        self.update()

    def leaveEvent(self, event):
        self.hover = None
        self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            star = self.star_at(event)
            self.hover = None       # show the result, not what another click would do
            self.pick(0 if star == self.rating else star)

    def keyPressEvent(self, event):
        steps = {Qt.Key_Left: -1, Qt.Key_Right: 1}
        if event.key() in steps:
            self.pick(min(max(self.rating + steps[event.key()], 0), 5))
        elif Qt.Key_0 <= event.key() <= Qt.Key_5:
            self.pick(event.key() - Qt.Key_0)
        else:
            super().keyPressEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        middle = self.height() / 2
        for i in range(5):
            centre = QPointF(i * self.SIZE + self.SIZE / 2, middle)
            points = []
            for point in range(10):     # outer and inner corners in turn
                radius = self.SIZE * (0.48 if point % 2 == 0 else 0.21)
                angle = math.radians(36 * point - 90)
                points.append(centre + QPointF(math.cos(angle), math.sin(angle)) * radius)
            full = i < (self.rating if self.hover is None else self.hover)
            gold = QColor("#f5b301" if self.hover is None else "#ffd45e")
            painter.setPen(QPen(gold.darker(115) if full else QColor("#9a9a9a"), 1.2))
            painter.setBrush(gold if full else Qt.NoBrush)
            painter.drawPolygon(QPolygonF(points))
        if self.hasFocus():
            painter.setPen(QPen(self.palette().highlight().color(), 1, Qt.DotLine))
            painter.setBrush(Qt.NoBrush)
            painter.drawRect(self.rect().adjusted(0, 0, -1, -1))


class Cell(QFrame):
    """An input with a small note under it and an optional coloured outline."""

    def __init__(self, widget):
        super().__init__()
        self.setObjectName("cell")
        self.widget = widget
        self.colour = ""
        self.note = QLabel()
        self.note.setStyleSheet("font-size: 11px; color: #777;")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 2, 4, 2)
        layout.setSpacing(1)
        layout.addWidget(widget)
        layout.addWidget(self.note)
        self.mark(None)

    def mark(self, colour, note="", tip=""):
        if colour != self.colour:    # restyling is slow, with hundreds of photos
            border = OUTLINES.get(colour, "transparent")
            self.setStyleSheet(f"#cell {{ border: 2px solid {border}; border-radius: 4px; }}")
            self.colour = colour
        self.note.setText(self.note.fontMetrics().elidedText(note, Qt.ElideRight, 220))
        self.setToolTip(tip)


class Comment(QPlainTextEdit):
    """Two lines of free text; Tab moves on to the next field."""

    def __init__(self, text):
        super().__init__(text)
        self.setTabChangesFocus(True)
        self.setFixedHeight(2 * self.fontMetrics().lineSpacing() + 10)


def trash_icon():
    """A red bin, drawn here so that it looks the same on Windows and Mac."""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setPen(QPen(QColor(OUTLINES["red"]), 5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    painter.drawLine(10, 16, 54, 16)                        # lid
    painter.drawPolyline([QPoint(24, 15), QPoint(24, 7), QPoint(40, 7), QPoint(40, 15)])
    painter.drawPolyline([QPoint(16, 17), QPoint(19, 57), QPoint(45, 57), QPoint(48, 17)])
    for x in (27, 37):
        painter.drawLine(x, 27, x, 47)
    painter.end()
    return QIcon(pixmap)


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
        self.chosen = set()         # fields the user has set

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

        self.comment = Comment(photo["comment"])

        self.rating = Stars(photo["rating"])

        self.cells = [Cell(w) for w in (self.author, self.title, self.subject, self.date,
                                        self.comment, self.rating)]
        # these signals come only from the user; the ones below also from the app
        for field, combo in (("author", self.author), ("title", self.title),
                             ("subject", self.subject)):
            combo.activated.connect(lambda _, field=field: self.choose(field))
        self.title.lineEdit().textEdited.connect(lambda _: self.choose("title"))
        self.date.textEdited.connect(lambda _: self.chosen.add("date"))
        self.comment.textChanged.connect(lambda: self.choose("comment"))

        self.author.currentTextChanged.connect(self.refresh)
        self.subject.currentTextChanged.connect(self.refresh)
        self.title.currentTextChanged.connect(self.title_edited)
        self.date.editingFinished.connect(self.date_edited)
        self.rating.picked.connect(lambda: self.choose("rating"))

    def day_sites(self):
        return self.window.data["sites"].get(core.parse_date(self.date.text()), [])

    def fill_titles(self):
        """List the sites of the photo's date, and choose one if it is safe to."""
        sites = self.day_sites()
        typed = "" if self.auto_title else self.title.currentText().strip()
        current = typed or core.match_site(self.photo["title"], sites)
        suggestion, self.why = core.suggest_site(sites, self.photo["here"])
        # a description counts only if it is one of that day's sites
        described = core.match_site(self.photo["description"], sites)
        if described in [s["name"] for s in sites]:
            suggestion, self.why = described, "from the description"
        self.auto_title = not current
        if self.auto_title:
            self.chosen.discard("title")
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
                self.subject.currentText(), core.parse_date(self.date.text()) or "",
                core.lines_of(self.comment.toPlainText()), self.rating.value())

    def bad_date(self):
        text = self.date.text().strip()
        return bool(text) and not core.parse_date(text)

    def author_disagrees(self):
        key, now = self.author.currentText(), self.photo["author"]
        if not now:
            return False
        return not key or not core.author_agrees(now, key, self.window.data["authors"][key])

    def choose(self, field):
        """Note that the user set this field, even to the value it already showed."""
        self.chosen.add(field)
        self.refresh()

    def refresh(self, *_):
        """
        Outline what Save would do to each field: nothing (none), write the
        app's value (amber) or the user's (green). Red is for things to check.
        """
        author, title, subject, date, comment, rating = self.cells
        now = self.photo
        changing = core.changed_fields(core.changes(now, *self.window.written(self)))

        def colour(field):
            if field not in changing:
                return None
            return "green" if field in self.chosen else "amber"

        def was(field, value, new):
            """The note for a field: what Save does to what is in the photo."""
            if field not in changing:
                return ""
            if not now[field]:
                return new
            return f"in photo: {now[field]}" if now[field] != value else "completes other tags"

        key = self.author.currentText()
        full = self.window.data["authors"].get(key, "")
        # red asks the user to look; once they have picked a name it is their change
        if self.author_disagrees() and not (key and "author" in self.chosen):
            author.mark("red", f"in photo: {now['author']}",
                        f"The photo says: {now['author']}\n" +
                        ("It will be replaced." if key else "It will be left as it is."))
        else:
            author.mark(colour("author"),
                        was("author", full, "not in photo") or ("" if full or now["author"] else "not set"),
                        full)

        chosen = self.title.currentText().strip()
        note = was("title", chosen, self.why if self.auto_title else "not in photo")
        if "title" not in changing:
            if not chosen:
                note = self.why
            elif chosen not in [s["name"] for s in self.day_sites()]:
                note = "not a listed site for this date"
        title.mark(colour("title"), note,
                   f"Replaces: {now['title']}" if note.startswith("in photo") else "")

        chosen = self.subject.currentText()
        note = was("subject", chosen, "not in photo")
        if note == "completes other tags":
            note = "adds it to keywords"
        listed = self.window.data["subjects"]
        shown = chosen or core.match_subject(now["subject"], listed)
        if shown and shown not in listed:
            subject.mark("red", "not on the list, remains as is",
                         f"The photo says: {now['subject']}\nIt is kept unless you choose another.")
        else:
            subject.mark(colour("subject"),
                         note or ("" if chosen or now["subject"] else "not set"))

        if self.bad_date():
            date.mark("red", "use YYYY-MM-DD")
        else:
            note = "not in photo" if "date" in changing else ""
            if "date" in changing and core.parse_date(now["meta"].get(core.TAGS["date"][0])):
                note = "changes the date"
            date.mark(colour("date"), note or ("" if self.date.text().strip() else "no date"))

        before = core.lines_of(now["comment"])
        typed = core.lines_of(self.comment.toPlainText())
        note = ""
        if "comment" in changing:
            note = "replaces the comment" if before else "new comment"
        elif before and not typed:
            note = "empty: old one is kept"
        comment.mark(colour("comment"), note, f"In photo: {before}" if before and typed != before else "")
        note = ""
        if "rating" in changing:
            note = "was " + ("★" * now["rating"] or "not rated")
        rating.mark(colour("rating"), note)
        self.window.update_status()


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)
        folder = Path(QStandardPaths.writableLocation(QStandardPaths.AppDataLocation))
        self.imported = folder / "sites.csv"
        try:
            self.data = core.load_data(self.imported)
        except ValueError as e:
            QMessageBox.warning(self, APP_NAME, f"The imported site list is unreadable: {e}")
            self.data = core.load_data()
        self.setWindowTitle(f"{APP_NAME} {self.data.get('version', 'dev')}")
        self.rows, self.thumbs = [], []
        self.loading = False

        self.drop = QLabel("Drop photos or folders here", alignment=Qt.AlignCenter)
        self.drop.setMinimumHeight(52)
        self.drop.setStyleSheet("border: 1px dashed gray; border-radius: 6px;")
        # two buttons: a Windows file dialog picks files or a folder, never both
        self.choose_folder = QPushButton("Choose folder…")
        self.choose_folder.clicked.connect(self.browse_folder)
        self.choose_photos = QPushButton("Choose photos…")
        self.choose_photos.clicked.connect(self.browse_photos)

        self.table = QTableWidget(0, len(WIDTHS))
        self.table.setHorizontalHeaderLabels(
            ["", "Filename", "Author", "Title (site)", "Subject", "Date", "Comments", "Rating", ""])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(ROW_HEIGHT)
        header = self.table.horizontalHeader()
        for i, width in enumerate(WIDTHS):
            self.table.setColumnWidth(i, width)
        header.setStretchLastSection(False)
        header.setSectionResizeMode(COMMENT_COL, QHeaderView.Stretch)
        header.setSectionResizeMode(DELETE_COL, QHeaderView.Fixed)
        self.trash = trash_icon()
        # a long filename keeps its start and its end; the tooltip has all of it
        self.table.setWordWrap(False)
        self.table.setTextElideMode(Qt.ElideMiddle)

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
        self.save_button = QPushButton("Save")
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
        top = QHBoxLayout()
        top.addWidget(self.drop, 1)
        for button in (self.choose_folder, self.choose_photos):
            button.setAutoDefault(False)
            button.setMinimumHeight(52)
            top.addWidget(button)
        layout.addLayout(top)
        layout.addWidget(self.above)
        layout.addWidget(self.table, 1)
        layout.addLayout(bottom)
        self.setCentralWidget(body)
        self.setMinimumWidth(980)
        self.resize(1200, 260)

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

    def browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder of photos")
        if not folder:
            return
        if not core.find_images([folder]):
            QMessageBox.information(self, APP_NAME, f"There are no photos in\n{folder}")
            return
        self.add([folder])

    def browse_photos(self):
        pattern = " ".join("*" + s for s in sorted(core.IMAGE_SUFFIXES))
        paths, _ = QFileDialog.getOpenFileNames(self, "Choose photos", "", f"Photos ({pattern})")
        self.add(paths)

    def add(self, paths):
        if self.loading:            # a second drop while the first is still being read
            return
        listed = {row.photo["path"] for row in self.rows}
        new = [p for p in core.find_images(paths) if p not in listed]
        if not new:
            return
        self.loading = True
        try:
            error, stopped, unread = self.load(new)
        finally:
            self.loading = False
        self.fit_height()
        self.update_status()
        if self.thumbs:
            self.thumb_timer.start(0)
        if error:
            QMessageBox.critical(self, APP_NAME, f"Could not read the photos:\n{error}")
        elif unread and not stopped:
            QMessageBox.warning(self, APP_NAME, f"{unread} files could not be read as photos.")

    def load(self, paths):
        """Add rows for paths, showing progress. Returns (error, stopped, unreadable)."""
        # no wait cursor: setting one crashes Qt on recent macOS
        total = len(paths)
        progress = QProgressDialog(f"Reading {total} photo{'' if total == 1 else 's'}…",
                                   "Stop", 0, total, self)
        progress.setWindowTitle(APP_NAME)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumWidth(320)
        # at once for a big folder; a few photos are done before it would be seen
        progress.setMinimumDuration(0 if total > 20 else 1000)
        progress.setValue(0)
        QApplication.processEvents()
        done = unread = 0
        error, stopped = None, False
        self.table.setUpdatesEnabled(False)     # draw the rows once, at the end
        self.table.setRowCount(len(self.rows) + total)      # much quicker than one by one
        for start in range(0, total, BATCH):
            batch = paths[start:start + BATCH]
            try:
                photos = core.read_photos(batch)
            except (OSError, RuntimeError) as e:
                error = e
                break
            unread += len(batch) - len(photos)
            for photo in photos:
                self.append(photo)
                done += 1
                if done % 10 == 0:
                    progress.setLabelText(f"Loading photos… {done} of {total}")
                    progress.setValue(done)
                    QApplication.processEvents()
                    if progress.wasCanceled():
                        stopped = True
                        break
            if stopped:
                break
        self.table.setRowCount(len(self.rows))      # drop any not filled
        self.table.setUpdatesEnabled(True)
        progress.reset()
        progress.deleteLater()
        return error, stopped, unread

    def append(self, photo):
        row, at = Row(self, photo), len(self.rows)
        self.rows.append(row)
        if at >= self.table.rowCount():
            self.table.insertRow(at)
        thumb = QTableWidgetItem()
        thumb.setTextAlignment(Qt.AlignCenter)
        thumb.setToolTip("Click to see the whole photo")
        name = QTableWidgetItem(photo["path"].name)
        name.setToolTip(str(photo["path"]))
        for column, item in ((THUMB_COL, thumb), (NAME_COL, name)):
            item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            self.table.setItem(at, column, item)
        row.refresh()               # before the cells are in the table: much quicker
        for column, cell in zip((AUTHOR_COL, TITLE_COL, SUBJECT_COL, DATE_COL, COMMENT_COL,
                                 RATING_COL),
                                row.cells):
            self.table.setCellWidget(at, column, cell)
        self.table.setCellWidget(at, DELETE_COL, self.delete_button(row))
        self.thumbs.append((thumb, photo["path"]))

    def delete_button(self, row):
        button = QToolButton()
        button.setIcon(self.trash)
        button.setIconSize(QSize(18, 18))
        button.setAutoRaise(True)
        button.setFocusPolicy(Qt.NoFocus)       # never pressed by the keyboard by mistake
        button.setToolTip("Delete this photo from the disk")
        button.clicked.connect(lambda: self.delete_photo(row))
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(button, alignment=Qt.AlignCenter)
        return cell

    def delete_photo(self, row):
        """Delete the file itself, after asking."""
        if self.loading:
            return
        path = row.photo["path"]
        box = QMessageBox(QMessageBox.Warning, APP_NAME, f"Delete {path.name}?",
                          QMessageBox.NoButton, self)
        box.setTextFormat(Qt.PlainText)
        box.setInformativeText("The photo file is deleted from the disk, not just removed "
                               f"from this list.\nThis cannot be undone.\n\n{path}")
        delete = box.addButton("Delete", QMessageBox.DestructiveRole)
        box.setDefaultButton(box.addButton(QMessageBox.Cancel))
        box.exec()
        if box.clickedButton() is not delete:
            return
        try:
            path.unlink()
        except OSError as e:
            QMessageBox.warning(self, APP_NAME, f"Could not delete {path.name}:\n{e}")
            return
        self.remove_rows([self.rows.index(row)])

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
                    row.choose(field)
        combo.setCurrentIndex(0)

    def remove_selected(self):
        self.remove_rows({i.row() for i in self.table.selectionModel().selectedRows()})

    def remove_rows(self, indexes):
        """Take photos off the list; their files are not touched."""
        for i in sorted(indexes, reverse=True):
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
        if not hasattr(self, "save_button") or self.loading:
            return
        n = len(self.rows)
        parts = [f"{n} photo{'' if n == 1 else 's'}"]
        missing = sum(not row.title.currentText().strip() for row in self.rows)
        if missing:
            parts.append(f"{missing} without a site")
        differ = sum(row.author_disagrees() for row in self.rows)
        if differ:
            parts.append(f"{differ} with a different author")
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
        work = [(row, core.changes(row.photo, *self.written(row))) for row in self.rows]
        work = [(row, write) for row, write in work if write]
        if not work:
            QMessageBox.information(self, APP_NAME, "Nothing to change.")
            return
        question = f"Rewrite {len(work)} photo{'' if len(work) == 1 else 's'}?"
        authors = [row for row, write in work if "author" in core.changed_fields(write)]
        if authors:
            added = sum(not row.photo["author"] for row in authors)
            different = sum(row.author_disagrees() for row in authors)
            counts = [(different, "replace a different name or spelling"),
                      (len(authors) - different - added, "write the same person's name in full"),
                      (added, "add a name where there is none")]
            question += f"\n\nAuthor is written in {len(authors)} of them:"
            question += "".join(f"\n    {n}  {what}" for n, what in counts if n)
        if QMessageBox.question(self, APP_NAME, question) != QMessageBox.Yes:
            return
        progress = QProgressDialog("Saving…", "Stop", 0, len(work), self)
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)
        saved, failed = [], []
        for i, (row, write) in enumerate(work):
            progress.setLabelText(f"Saving {row.photo['path'].name}")
            progress.setValue(i)
            QApplication.processEvents()
            if progress.wasCanceled():
                break
            try:
                core.save(row.photo["path"], write)
                saved.append(row)
            except (OSError, RuntimeError) as e:
                failed.append(f"{row.photo['path'].name}: {e}")
        progress.setValue(len(work))
        self.reload(saved)
        message = f"Saved {len(saved)} of {len(work)} photos."
        if failed:
            message += "\n\nFailed:\n" + "\n".join(failed[:15])
        QMessageBox.information(self, APP_NAME, message)

    def written(self, row):
        author, *others = row.values()
        return (self.data["authors"].get(author, ""), *others)

    def reload(self, saved):
        """Show the saved rows as their files now are."""
        fresh = {p["path"]: p for p in core.read_photos([r.photo["path"] for r in saved])}
        for row in saved:
            if row.photo["path"] in fresh:
                row.photo = fresh[row.photo["path"]]
                row.chosen.clear()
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
        note = "ຄຳເຫັນ \\ one & <two>\nความเห็น $three @four &amp;"
        core.save(path, core.changes(photo, full, "Tham Din", "Feature", "2026-12-03", note, 4))
        now = core.read_photos([path])[0]
        assert (now["author"], now["title"], now["subject"], now["date"]) == \
            (full.strip(), "Tham Din", "Feature", "2026-12-03"), now
        assert now["comment"] == note, now["comment"]
        assert now["rating"] == 4, now["rating"]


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
