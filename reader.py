import json
import os
import sys
import hashlib
import html
from pathlib import Path
from urllib.parse import unquote

from PySide6.QtCore import Qt, QThread, Signal, QStandardPaths
from PySide6.QtGui import QImage, QIcon, QAction, QTextCursor
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtWidgets import QDialog, QStackedWidget
from PySide6.QtCore import qVersion
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QListWidget, QComboBox, QTextBrowser, QFileDialog,
    QMessageBox, QInputDialog, QCheckBox, QSplitter)
import archive

VERSION = '1.0.0'
ROOT = Path(__file__).resolve().parent


class Worker(QThread):
    progress = Signal(int)

    def run(self):
        self.error = ''
        try:
            db = archive.connect(self.database)
            archive.index(db, self.path, self.progress.emit, self.isInterruptionRequested)
            db.close()
        except Exception as exc:
            self.error = str(exc)


class Viewer(QTextBrowser):
    def loadResource(self, kind, url):
        return self.images.get(unquote(url.toString()), QImage())

    def show_mail(self, fields, files, msg):
        self.clear()
        self.images = {}
        part = msg.get_body(preferencelist=('html',))
        try:
            body = part.get_content() if part is not None else ''
        except (LookupError, KeyError):
            body = ''
        extra = []
        for i, (name, item) in enumerate(files):
            if item.get_content_maintype() != 'image':
                continue
            image = QImage.fromData(archive.decoded(item))
            if image.isNull():
                continue
            if image.width() > 720:
                image = image.scaledToWidth(720, Qt.SmoothTransformation)
            cid = 'cid:' + str(item.get('Content-ID', '')).strip('<> ')
            location = str(item.get('Content-Location', ''))
            key = f'attachment:{i}'
            self.images[key] = image
            if len(cid) > 4:
                self.images[cid] = image
                if cid in unquote(body):
                    continue
            if location:
                self.images[location] = image
                if location in body:
                    continue
            extra.append(f'<p>{html.escape(name)}</p><img src="{key}">')
        if not body:
            body = '<div style="white-space: pre-wrap">' + html.escape(fields[3]) + '</div>'
        self.setHtml(body + ''.join(extra))
        self.verticalScrollBar().setValue(0)


def button(label, action):
    widget = QPushButton(label)
    widget.clicked.connect(action)
    return widget


def line(parent, *items):
    row = QHBoxLayout()
    parent.addLayout(row)
    for item in items:
        row.addWidget(item)
    return row


def label():
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setWordWrap(True)
    widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return widget


class Reader(QMainWindow):
    def __init__(self, database):
        super().__init__()
        self.setWindowTitle('Mbox Reader')
        self.resize(1160, 760)
        self.database = database
        self.db = archive.connect(database)
        self.worker = None
        self.path = None
        self.folder = Path(dict(self.db.execute('select * from state')).get('folder', Path.home()))
        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(18, 16, 18, 14)
        layout.setSpacing(14)
        self.create_menus()
        self.scope = QComboBox()
        self.scope.setAccessibleName('Search field')
        self.fields = dict(all='Keywords', sender='From', day='Date', subject='Subject', body='Content')
        for key, name in self.fields.items():
            self.scope.addItem(name, key)
        self.terms = {}
        self.keyword = QLineEdit()
        self.keyword.setClearButtonEnabled(True)
        self.keyword.returnPressed.connect(self.query)
        self.scope.currentIndexChanged.connect(self.change_scope)
        self.change_scope()
        self.filter = QComboBox()
        self.filter.setMaximumWidth(150)
        self.filter.activated.connect(self.query)
        self.has_attachments = QCheckBox('Has attachments')
        self.has_attachments.clicked.connect(self.query)
        search = button('Search', self.query)
        search.setObjectName('primary')
        bar = line(layout, self.scope, self.keyword, search, self.filter,
                   self.has_attachments, button('Clear', self.reset))
        bar.setStretch(1, 1)
        self.criteria = QHBoxLayout()
        layout.addLayout(self.criteria)
        split = QSplitter()
        split.setChildrenCollapsible(False)
        layout.addWidget(split, 1)
        sidebar = QWidget()
        left = QVBoxLayout(sidebar)
        left.setContentsMargins(0, 0, 8, 0)
        self.sort_order = QComboBox()
        self.sort_order.setAccessibleName('Sort messages by date')
        self.sort_order.addItem('Newest to oldest', 'newest')
        self.sort_order.addItem('Oldest to newest', 'oldest')
        if self.db.execute("select v from state where k='sort_order'").fetchone() == ('oldest',):
            self.sort_order.setCurrentIndex(1)
        self.sort_order.currentIndexChanged.connect(self.change_sort)
        line(left, QLabel('Date order'), self.sort_order).setStretch(1, 1)
        self.list = QListWidget()
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.currentRowChanged.connect(self.read)
        left.addWidget(self.list)
        split.addWidget(sidebar)
        panel = QWidget()
        panel.setObjectName('paper')
        right = QVBoxLayout(panel)
        right.setContentsMargins(22, 18, 22, 16)
        right.setSpacing(10)
        self.subject = label()
        self.subject.setObjectName('subject')
        self.subject.setMaximumHeight(78)
        self.tag_button = button('Tag…', self.edit_tags)
        self.tag_button.hide()
        line(right, self.subject, self.tag_button).setStretch(0, 1)
        self.header = label()
        self.header.setMaximumHeight(90)
        right.addWidget(self.header)
        self.view = Viewer()
        self.view.setOpenLinks(False)
        self.view.setPlaceholderText('Choose an archive from the File menu to start reading.')
        right.addWidget(self.view, 1)
        self.files = QComboBox()
        self.files.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.save_one = button('Save…', self.export)
        self.save_all = button('Save all…', self.export_all)
        self.attachments = QWidget()
        actions = QHBoxLayout(self.attachments)
        actions.setContentsMargins(0, 6, 0, 0)
        actions.addWidget(self.files, 1)
        actions.addWidget(self.save_one)
        actions.addWidget(self.save_all)
        right.addWidget(self.attachments)
        self.attachments.hide()
        self.save_one.setEnabled(False)
        self.save_all.setEnabled(False)
        split.addWidget(panel)
        split.setSizes([340, 760])
        self.status = label()
        self.prev = button('Previous', lambda: self.page(-100))
        self.next = button('Next', lambda: self.page(100))
        self.prev.hide()
        self.next.hide()
        line(layout, self.status, self.prev, self.next).setStretch(0, 1)
        self.rows = []
        self.offset = 0
        self.refresh_tags()
        self.setStyleSheet("""
        QMainWindow {background:#f2f5f8}
        QWidget {font-size:14px}
        QLabel,QCheckBox {color:#526479}
        QLabel#subject {font-size:20px;font-weight:600;color:#152944}
        QWidget#paper {background:white;border-radius:14px}
        QPushButton,QComboBox,QLineEdit {background:#fff;color:#273e56;border:1px solid #d7dfe8;
            padding:7px 10px;border-radius:8px;min-height:18px}
        QPushButton:hover,QComboBox:hover {background:#e6eef7}
        QLineEdit:focus {border-color:#3070d8}
        QPushButton#primary {background:#235cc4;color:white;border-color:#235cc4;padding:7px 19px}
        QPushButton#primary:hover {background:#174ca9}
        QPushButton#term {background:#dfebfc;color:#16468a;border:none;padding:4px 9px}
        QListWidget {background:transparent;color:#243850;border:none;outline:none}
        QListWidget::item {background:white;padding:14px;margin-bottom:6px;border-radius:10px}
        QListWidget::item:hover {background:#e8eff8}
        QListWidget::item:selected {background:#d9e8ff;color:#123c80}
        QTextBrowser {background:white;color:#182426;border:none;border-top:1px solid #e5ebf0;padding-top:12px}
        """)

    def create_menus(self):
        def command(menu, title, callback, shortcut='', role=QAction.NoRole):
            action = QAction(title, self)
            action.setMenuRole(role)
            if shortcut:
                action.setShortcut(shortcut)
            action.triggered.connect(callback)
            menu.addAction(action)
            return action

        menu = self.menuBar().addMenu('&File')
        self.change = command(menu, 'Open Archive…', self.select, 'Ctrl+O')
        self.choose = command(menu, 'Open Folder…', self.pick, 'Ctrl+Shift+O')
        self.recent = menu.addMenu('Open Recent')
        state = dict(self.db.execute('select * from state'))
        self.history = json.loads(state.get('recent', '[]'))
        self.update_recent()
        menu.addSeparator()
        self.close_archive_action = command(menu, 'Close Archive', self.close_archive, 'Ctrl+W')
        self.close_archive_action.setEnabled(False)
        menu.addSeparator()
        self.save_email = command(menu, 'Save Message As…', self.export_message, 'Ctrl+Shift+S')
        self.save_file = command(menu, 'Save Attachment…', self.export, 'Ctrl+S')
        self.save_files = command(menu, 'Save All Attachments…', self.export_all)
        menu.addSeparator()
        self.print_action = command(menu, 'Print Message…', self.print_message, 'Ctrl+P')
        for action in (self.save_email, self.save_file, self.save_files, self.print_action):
            action.setEnabled(False)
        menu.addSeparator()
        native_mac = sys.platform == 'darwin' and self.menuBar().isNativeMenuBar()
        self.quit_action = command(menu, 'Quit Mbox Reader', self.close,
                                   '' if native_mac else 'Ctrl+Q')
        if native_mac:
            command(menu, 'Quit Mbox Reader', self.close, 'Ctrl+Q', QAction.QuitRole)
        help_menu = self.menuBar().addMenu('&Help')
        self.about_action = command(help_menu, 'About Mbox Reader', self.about)
        if native_mac:
            command(help_menu, 'About Mbox Reader', self.about, role=QAction.AboutRole)
        if not native_mac:
            self.menuBar().setStyleSheet("""
                QMenuBar {background:white;color:#213954;padding:3px}
                QMenuBar::item {padding:5px 12px}
                QMenu {background:white;color:#213954;border:1px solid #d6dee9;padding:5px}
                QMenu::item {padding:7px 28px 7px 14px;border-radius:5px}
                QMenu::item:disabled {color:#8996a5}
                QMenu::item:selected,QMenuBar::item:selected {background:#235cc4;color:white}
                QMenu::separator {height:1px;background:#e0e6ef;margin:5px 10px}
            """)

    def update_recent(self):
        self.recent.clear()
        for item in self.history:
            action = self.recent.addAction(item.replace('&', '&&'))
            action.triggered.connect(lambda _, path=item: self.open_path(Path(path)))
        if self.history:
            self.recent.addSeparator()
            self.recent.addAction('Clear Menu').triggered.connect(self.clear_history)
        self.recent.setEnabled(bool(self.history))

    def store_history(self):
        with self.db:
            self.db.execute("replace into state values('recent',?)", (json.dumps(self.history),))
        self.update_recent()

    def clear_history(self):
        self.history.clear()
        self.store_history()

    def close_archive(self):
        self.path = None
        self.list.clear()
        self.rows = []
        self.reset()
        self.prev.hide()
        self.next.hide()
        self.close_archive_action.setEnabled(False)
        self.status.clear()
        self.setWindowTitle('Mbox Reader')
        self.view.setPlaceholderText('Choose an archive from the File menu to start reading.')

    def export_message(self):
        target, _ = QFileDialog.getSaveFileName(self, 'Save Message As',
            str(self.save_folder() / 'Message.eml'), 'Email message (*.eml)')
        if target:
            try:
                with open(target, 'xb') as out:
                    out.write(self.raw)
                self.status.setText('Saved ' + target)
            except Exception as exc:
                self.warn(exc)

    def print_message(self):
        printer = QPrinter(QPrinter.HighResolution)
        printer.setDocName(self.subject.text())
        if QPrintDialog(printer, self).exec() == QDialog.Accepted:
            doc = self.view.document().clone()
            cursor = QTextCursor(doc)
            cursor.insertText(self.subject.text() + '\n' + self.header.text() + '\n\n')
            doc.print_(printer)

    def about(self):
        dialog = self.about_dialog()
        dialog.exec()
        dialog.deleteLater()

    def about_dialog(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('About Mbox Reader')
        dialog.setFixedWidth(430)
        dialog.setStyleSheet('QDialog {background:#f6f8fc} QLabel {color:#304761}')
        outer = QVBoxLayout(dialog)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(18)
        pages = QStackedWidget()
        outer.addWidget(pages)
        info = QWidget()
        pages.addWidget(info)
        layout = QVBoxLayout(info)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)
        icon = QLabel()
        icon.setPixmap(QIcon(str(ROOT / 'assets/mbox.png')).pixmap(104, 104))
        layout.addWidget(icon, alignment=Qt.AlignCenter)
        for text, style in [
            ('Mbox Reader', 'font-size:24px;font-weight:600;color:#183354'),
            (f'Version {VERSION}  ·  Qt {qVersion()}', 'color:#58718d'),
            ('Search, tag and read archived email offline. Your original mailboxes stay unchanged.', ''),
            ('The search index, tags and recent file paths are stored locally without encryption.', ''),
            ('Built with Python, SQLite and Qt for Python', 'font-size:12px'),
            ('© 2026 Mbox Reader contributors  ·  MIT License', 'font-size:12px')]:
            item = label()
            item.setAlignment(Qt.AlignCenter)
            item.setText(text)
            item.setStyleSheet(style)
            layout.addWidget(item)
        license_view = QTextBrowser()
        paragraphs = (ROOT / 'LICENSE').read_text().strip().split('\n\n')
        license_view.setPlainText('\n\n'.join(p.replace('\n', ' ') for p in paragraphs))
        license_view.setStyleSheet('background:white;color:#20334b;border:1px solid #dce4ef;'
                                   'border-radius:8px;padding:10px')
        pages.addWidget(license_view)
        toggle = QPushButton('License')

        def switch_page():
            show_license = pages.currentWidget() == info
            pages.setCurrentWidget(license_view if show_license else info)
            toggle.setText('Back' if show_license else 'License')
            if show_license:
                license_view.verticalScrollBar().setValue(0)
                license_view.setFocus()

        toggle.clicked.connect(switch_page)
        done = button('Done', dialog.accept)
        done.setDefault(True)
        done.setObjectName('primary')
        line(outer, toggle, done)
        return dialog

    def change_scope(self):
        key = self.scope.currentData()
        self.keyword.setText(self.terms.get(key, ''))
        self.keyword.setPlaceholderText('YYYY, YYYY-MM or YYYY-MM-DD' if key == 'day'
                                        else 'Search messages…')
        self.keyword.setFocus()
        self.keyword.selectAll()

    def remove_term(self, key):
        self.terms.pop(key, None)
        if self.scope.currentData() == key:
            self.keyword.clear()
        self.display_terms()
        self.offset = 0
        self.page(0)

    def display_terms(self):
        while self.criteria.count():
            widget = self.criteria.takeAt(0).widget()
            if widget:
                widget.deleteLater()
        for key, value in self.terms.items():
            text = f'{self.fields[key]}: {value}'
            short = self.keyword.fontMetrics().elidedText(text, Qt.ElideRight, 105)
            chip = button(short + '  ×', lambda _, k=key: self.remove_term(k))
            chip.setObjectName('term')
            chip.setToolTip(text)
            self.criteria.addWidget(chip)
        if self.terms:
            self.criteria.addStretch()

    def edit_tags(self):
        row = self.list.currentRow()
        if row >= 0:
            value, ok = QInputDialog.getText(self, 'Edit tags', 'Tags separated by commas',
                                             text=self.rows[row][7] or '')
            if ok:
                self.save_tags(value)

    def warn(self, exc):
        QMessageBox.warning(self, 'Mbox Reader', str(exc))

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose your mbox folder', str(self.folder))
        if folder:
            self.folder = Path(folder)
            with self.db:
                self.db.execute("replace into state values('folder',?)", (folder,))
            self.select()

    def select(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Open a mail archive', str(self.folder),
                                               'Mail archives (*.mbox *.MBOX *.mbx *.mboxrd);;All files (*)')
        if path:
            self.open_path(Path(path))

    def open_path(self, path):
        self.folder = path.parent
        with self.db:
            self.db.execute("replace into state values('folder',?)", (str(self.folder),))
        self.path = path
        self.setWindowTitle(f'{path.name} — Mbox Reader')
        self.view.setPlaceholderText('')
        self.list.clear()
        self.rows = []
        self.status.setText('Indexing mail…')
        self.close_archive_action.setEnabled(False)
        self.recent.setEnabled(False)
        self.choose.setEnabled(False)
        self.sort_order.setEnabled(False)
        self.change.setEnabled(False)
        self.worker = Worker()
        self.worker.database = self.database
        self.worker.path = path
        self.worker.progress.connect(lambda n: self.status.setText(f'Indexed {n:,} messages…'))
        self.worker.finished.connect(self.ready)
        self.worker.start()

    def ready(self):
        self.choose.setEnabled(True)
        self.sort_order.setEnabled(True)
        self.change.setEnabled(True)
        error = self.worker.error
        self.worker = None
        if error:
            self.recent.setEnabled(bool(self.history))
            self.close_archive()
            self.status.setText('Could not open archive')
            self.warn(error)
        else:
            self.close_archive_action.setEnabled(True)
            self.history = [str(self.path)] + [p for p in self.history if p != str(self.path)][:9]
            self.store_history()
            self.reset()

    def closeEvent(self, event):
        if self.worker:
            self.worker.requestInterruption()
            self.worker.wait()
        self.db.close()
        event.accept()

    def refresh_tags(self):
        old = self.filter.currentText()
        self.filter.clear()
        self.filter.addItem('All tags', '')
        for tag, in self.db.execute('select distinct tag from tags order by tag collate nocase'):
            self.filter.addItem(tag, tag)
        self.filter.setCurrentText(old)

    def reset(self):
        self.terms.clear()
        self.scope.setCurrentIndex(0)
        self.keyword.clear()
        self.has_attachments.setChecked(False)
        self.filter.setCurrentIndex(0)
        self.query()

    def query(self, *_):
        key = self.scope.currentData()
        value = self.keyword.text().strip()
        if value:
            self.terms[key] = value
        else:
            self.terms.pop(key, None)
        self.display_terms()
        self.offset = 0
        self.page(0)

    def change_sort(self):
        with self.db:
            self.db.execute("replace into state values('sort_order',?)",
                            (self.sort_order.currentData(),))
        self.offset = 0
        self.page(0)

    def page(self, delta):
        if self.worker or not self.path:
            return
        self.offset = max(0, self.offset + delta)
        try:
            result = archive.search(self.db, self.terms,
                                    self.filter.currentData(), self.offset,
                                    has_attachments=self.has_attachments.isChecked(),
                                    oldest_first=self.sort_order.currentData() == 'oldest')
        except Exception as exc:
            return self.warn(exc)
        self.list.clear()
        self.rows = result[:100]
        for sender, date, subject, _, _, _, files, tags in self.rows:
            details = [date[:16] or "Unknown date", tags, f'{files} attached' if files else '']
            clip = "📎 " if files else ""
            self.list.addItem(f"{clip}{subject or '(No subject)'}\n{sender}\n" + '  ·  '.join(filter(None, details)))
        self.prev.setVisible(self.offset > 0)
        self.next.setVisible(len(result)>100)
        self.status.setText(f'Messages {self.offset+1}–{self.offset+len(self.rows)}' if result else 'No matches')
        self.list.setCurrentRow(0)

    def read(self, row):
        self.raw = b''
        for action in (self.save_email, self.save_file, self.save_files, self.print_action):
            action.setEnabled(False)
        self.save_one.setEnabled(False)
        self.save_all.setEnabled(False)
        self.files.clear()
        self.tag_button.hide()
        self.attachments.hide()
        self.subject.clear()
        self.view.clear()
        self.view.images = {}
        self.parts = []
        self.header.clear()
        if row < 0:
            return
        sender, date, subject, digest, start, size, _, tags = self.rows[row]
        try:
            with self.path.open('rb') as f:
                f.seek(start)
                raw = f.read(size)
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError('Archive changed. Please reopen it.')
            fields, self.parts, msg = archive.parse(raw)
            self.subject.setText(subject or '(No subject)')
            self.subject.setToolTip(subject)
            recipient = msg.get('To')
            self.header.setText(f'{sender}   ·   {date}' + (f'\nTo  {recipient}' if recipient else ''))
            self.tag_button.setText('Edit tags…' if tags else 'Tag…')
            self.tag_button.show()
            self.attachments.setVisible(bool(self.parts))
            self.files.addItems([name for name, _ in self.parts])
            self.save_one.setEnabled(bool(self.parts))
            self.save_all.setEnabled(bool(self.parts))
            self.view.show_mail(fields, self.parts, msg)
            self.raw = raw
            self.save_email.setEnabled(True)
            self.print_action.setEnabled(True)
            self.save_file.setEnabled(bool(self.parts))
            self.save_files.setEnabled(bool(self.parts))
        except Exception as exc:
            self.warn(exc)

    def save_tags(self, value):
        row = self.list.currentRow()
        if row < 0:
            return
        digest = self.rows[row][3]
        with self.db:
            self.db.execute('delete from tags where id=?', (digest,))
            for tag in value.split(','):
                if tag.strip():
                    self.db.execute('insert or ignore into tags values(?,?)', (digest,tag.strip()))
        self.refresh_tags()
        self.page(0)
        self.list.setCurrentRow(min(row,len(self.rows)-1))

    def save_folder(self):
        row = self.db.execute("select v from state where k='save_folder'").fetchone()
        return Path(row[0]) if row and Path(row[0]).is_dir() else Path.home()

    def remember_folder(self, folder):
        with self.db:
            self.db.execute("replace into state values('save_folder',?)", (str(folder),))

    @staticmethod
    def filename(name):
        return Path(name.replace('\\', '/').replace('\x00', '_')).name.strip('.') or 'attachment'

    @staticmethod
    def write_copy(target, part, rename=False):
        data = archive.decoded(part)
        candidate = target
        number = 1
        while True:
            try:
                out = candidate.open('xb')
                break
            except FileExistsError:
                if not rename:
                    raise
                number += 1
                candidate = target.with_name(f'{target.stem} ({number}){target.suffix}')
        try:
            with out:
                out.write(data)
        except OSError:
            candidate.unlink(missing_ok=True)
            raise

    def export(self):
        i = self.files.currentIndex()
        if i < 0:
            return
        name, part = self.parts[i]
        target, _ = QFileDialog.getSaveFileName(
            self, 'Save a decoded copy', str(self.save_folder() / self.filename(name)))
        if target:
            try:
                self.write_copy(Path(target), part)
                self.remember_folder(Path(target).parent)
                self.status.setText('Saved ' + target)
            except FileExistsError:
                self.warn('Choose a new filename. Existing files are never replaced.')
            except Exception as exc:
                self.warn(exc)

    def export_all(self):
        if not self.files.count():
            return
        folder = QFileDialog.getExistingDirectory(
            self, 'Save all attachments', str(self.save_folder()))
        if not folder:
            return
        failures = []
        for name, part in self.parts:
            try:
                self.write_copy(Path(folder) / self.filename(name), part, rename=True)
            except Exception as exc:
                failures.append(f'{name} — {exc}')
        saved = len(self.parts) - len(failures)
        if saved:
            self.remember_folder(folder)
        self.status.setText(f'Saved {saved} of {len(self.parts)} attachments to {folder}')
        if failures:
            self.warn('Could not save these attachments\n' + '\n'.join(failures))


if __name__ == '__main__':
    os.umask(0o077)
    app = QApplication(sys.argv)
    app.setApplicationName('Mbox Reader')
    app.setApplicationVersion(VERSION)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "assets" / "mbox.png")))
    data = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    if '--smoke-test' in sys.argv:
        import tempfile
        temporary = tempfile.TemporaryDirectory()
        data = Path(temporary.name)
    data.mkdir(parents=True, exist_ok=True)
    window = Reader(data / 'reader.sqlite')
    if '--smoke-test' in sys.argv:
        window.close()
        sys.exit(0)
    window.show()
    if window.db.execute("select 1 from state where k='folder'").fetchone():
        window.select()
    else:
        window.pick()
    sys.exit(app.exec())
