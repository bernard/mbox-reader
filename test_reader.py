import os
os.environ['QT_QPA_PLATFORM']='offscreen'
from email.message import EmailMessage
from tempfile import TemporaryDirectory
from unittest import TestCase, mock
from reader import QApplication, Reader, Path, archive, QImage, QFileDialog
from PySide6.QtTest import QTest

app=QApplication([])

class TestReader(TestCase):
    def test_archive(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            path=root/'test.mbox'
            image=QImage(16,16,QImage.Format_RGB32)
            image.fill(0xff0000)
            image.save(str(root/'red.png'))
            png=(root/'red.png').read_bytes()
            msg=EmailMessage()
            msg['From']='Alice <alice@example.com>'
            msg['Date']='Wed, 01 Jan 2025 00:00:00 +0000'
            msg['Subject']='Café receipt'
            msg.set_content('<p>Blue bicycle</p><img src="cid:red">',subtype='html')
            msg.add_related(png,maintype='image',subtype='png',cid='<red>')
            msg.add_attachment(b'abc\x00',maintype='application',subtype='octet-stream',filename='sample.bin')
            msg.add_attachment(png,maintype='image',subtype='png',filename='sample.png')
            raw=b'From user Wed Jan  1 00:00:00 2025\n'+msg.as_bytes()
            raw = b'From user Wed Jan  1 00:00:00 2025\nSubject: Plain\n\nNo files\n' + raw
            path.write_bytes(raw)
            reader=Reader(root/'index')
            reader.warn=lambda e: self.fail(str(e))
            reader.open_path(path)
            reader.worker.wait()
            app.processEvents()
            self.assertEqual(len(reader.rows),2)
            self.assertTrue(reader.list.item(0).text().startswith('📎'))
            self.assertFalse(reader.list.item(1).text().startswith('📎'))
            self.assertEqual(reader.menuBar().actions()[0].menu().actions()[:2],
                             [reader.change, reader.choose])
            self.assertTrue(reader.save_files.isEnabled())
            self.assertEqual(reader.history,[str(path)])
            with mock.patch.object(QFileDialog,'getSaveFileName',return_value=(str(root/'copy.eml'),'')):
                reader.save_email.trigger()
            self.assertEqual((root/'copy.eml').read_bytes(),msg.as_bytes())
            reader.scope.setCurrentIndex(reader.scope.findData('sender'))
            reader.keyword.setText('Alice')
            reader.keyword.returnPressed.emit()
            self.assertEqual(len(reader.rows),1)
            reader.scope.setCurrentIndex(reader.scope.findData('subject'))
            reader.keyword.setText('Plain')
            reader.query()
            self.assertEqual(len(reader.rows),0)
            reader.criteria.itemAt(0).widget().click()
            self.assertEqual(reader.rows[0][2],'Plain')
            self.assertTrue(reader.attachments.isHidden())
            reader.reset()
            self.assertEqual(len(reader.rows),2)
            self.assertFalse(reader.attachments.isHidden())
            reader.list.setCurrentRow(1)
            self.assertFalse(reader.save_all.isEnabled())
            reader.has_attachments.click()
            self.assertEqual(len(reader.rows),1)
            self.assertTrue(reader.save_all.isEnabled())
            self.assertEqual(len(archive.search(reader.db,dict(sender='alice',subject='cafe',day='2025-01',body='bicycle',all='blue receipt'))),1)
            self.assertEqual(len(archive.search(reader.db,dict(body='missing'))),0)
            self.assertEqual(reader.view.toPlainText().count('\ufffc'),2)
            self.assertFalse(reader.view.images['cid:red'].isNull())
            reader.save_tags('Travel, Taxes')
            reader.files.setCurrentIndex(1)
            with mock.patch.object(QFileDialog,'getSaveFileName',return_value=(str(root/'out'),'')):
                reader.export()
            self.assertEqual((root/'out').read_bytes(),b'abc\x00')
            dest=root/'copies'
            dest.mkdir()
            (dest/'sample.bin').write_bytes(b'keep')
            reader.parts.append(('../sample.bin',reader.parts[1][1]))
            with mock.patch.object(QFileDialog,'getExistingDirectory',return_value=str(dest)) as dialog:
                reader.save_all.click()
                self.assertEqual(dialog.call_args.args[2],str(root))
            self.assertEqual((dest/'sample.bin').read_bytes(),b'keep')
            for n in (2,3):
                self.assertEqual((dest/f'sample ({n}).bin').read_bytes(),b'abc\x00')
            self.assertEqual((dest/'sample.png').read_bytes(),png)
            self.assertEqual((dest/'attachment-1').read_bytes(),png)
            reader.close()
            reader=Reader(root/'index')
            self.assertEqual(reader.folder,root)
            reader.open_path(path)
            reader.worker.wait()
            app.processEvents()
            with mock.patch.object(QFileDialog,'getSaveFileName',return_value=('', '')) as dialog:
                reader.save_one.click()
                self.assertEqual(Path(dialog.call_args.args[2]).parent,dest)
            self.assertEqual(reader.save_folder(),dest)
            self.assertEqual(len(archive.search(reader.db,{},'Travel')),1)
            reader.close_archive_action.trigger()
            self.assertFalse(reader.print_action.isEnabled())
            self.assertFalse(reader.save_files.isEnabled())
            reader.recent.actions()[0].trigger()
            reader.worker.wait()
            app.processEvents()
            self.assertEqual(reader.path,path)
            reader.clear_history()
            self.assertFalse(reader.recent.isEnabled())
            reader.quit_action.trigger()
            self.assertEqual(path.read_bytes(),raw)

    def test_license_layout(self):
        from PySide6.QtWidgets import QPushButton, QTextBrowser
        with TemporaryDirectory() as tmp:
            reader = Reader(Path(tmp) / 'index')
            dialog = reader.about_dialog()
            dialog.show()
            app.processEvents()
            buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
            toggle = buttons['License']
            view = dialog.findChild(QTextBrowser)
            size = dialog.size()
            for _ in range(2):
                toggle.click()
                app.processEvents()
                self.assertTrue(view.isVisible())
                self.assertEqual(dialog.size(), size)
                self.assertEqual(toggle.text(), 'Back')
                self.assertLess(view.mapTo(dialog, view.rect().bottomLeft()).y(),
                                min(toggle.y(), buttons['Done'].y()))
                scroll = view.verticalScrollBar()
                self.assertEqual(scroll.value(), 0)
                scroll.setValue(scroll.maximum())
                toggle.click()
                self.assertFalse(view.isVisible())
            buttons['Done'].click()
            self.assertFalse(dialog.isVisible())
            reader.close()

    def test_date_order(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / 'dates.mbox'
            def message(subject, date):
                return f'From demo Wed Jan  1 00:00:00 2025\nSubject: {subject}\nDate: {date}\n\nText\n'
            path.write_text(message('Match late', '1 Jan 2025 10:00:59 +0000')
                            + message('Missing', '')
                            + message('Match early', '1 Jan 2025 11:00:01 +0100')
                            + message('Invalid', 'unknown')
                            + message('Middle', '1 Jan 2025 10:00:30 +0000') * 101)
            reader = Reader(root / 'index')
            reader.open_path(path)
            reader.worker.wait()
            app.processEvents()
            self.assertEqual(reader.rows[0][2], 'Match late')
            reader.page(100)
            self.assertEqual(reader.rows[2][2], 'Match early')
            self.assertEqual({r[2] for r in reader.rows[-2:]}, {'Missing', 'Invalid'})
            reader.sort_order.setCurrentIndex(1)
            self.assertEqual(reader.offset, 0)
            self.assertEqual(reader.rows[0][2], 'Match early')
            reader.page(100)
            self.assertEqual(reader.rows[2][2], 'Match late')
            self.assertEqual({r[2] for r in reader.rows[-2:]}, {'Missing', 'Invalid'})
            reader.keyword.setText('Match')
            reader.query()
            self.assertEqual([r[2] for r in reader.rows], ['Match early', 'Match late'])
            reader.close()
            reader = Reader(root / 'index')
            self.assertEqual(reader.sort_order.currentData(), 'oldest')
            reader.close()
