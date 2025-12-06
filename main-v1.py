# -*- coding: utf-8 -*-
import os
import sys
import csv
import mimetypes
import logging
from dataclasses import dataclass, field
from typing import List, Optional, Dict, Tuple
from logging.handlers import RotatingFileHandler
from xml.etree.ElementTree import Element, SubElement, ElementTree

from PyQt5 import QtCore, QtGui, QtWidgets

APP_NAME = "درخت فولدر ماژولار - XML/CSV"
LOG_FILENAME = "folder_tree_modular.log"
VAZIR_FONT_FILE = "Vazirmatn-Bold.ttf"

# -----------------------------
# لاگ‌نویسی
# -----------------------------
logger = logging.getLogger("folder_tree_modular")
logger.setLevel(logging.INFO)
file_handler = RotatingFileHandler(LOG_FILENAME, maxBytes=1_000_000, backupCount=3, encoding="utf-8")
file_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
logger.addHandler(file_handler)
stream_handler = logging.StreamHandler()
stream_handler.setFormatter(logging.Formatter("%(levelname)s | %(message)s"))
logger.addHandler(stream_handler)

# -----------------------------
# مدل داده
# -----------------------------
@dataclass
class TreeNode:
    name: str
    path: str
    type: str  # "dir" | "file"
    size: Optional[int] = None
    mime: Optional[str] = None
    children: List["TreeNode"] = field(default_factory=list)
    selected: bool = True  # برای خروجی انتخابی

# -----------------------------
# رجیستری MIME
# -----------------------------
class MimeRegistry:
    def __init__(self):
        # MIME -> (color_hex, icon_name)
        self.rules: Dict[str, Tuple[str, str]] = {
            "text/plain": ("#1565C0", "text"),
            "text/html": ("#2E7D32", "html"),
            "application/json": ("#6A1B9A", "json"),
            "application/xml": ("#00838F", "xml"),
            "application/pdf": ("#C62828", "pdf"),
            "image/jpeg": ("#EF6C00", "image"),
            "image/png": ("#EF6C00", "image"),
            "image/gif": ("#EF6C00", "image"),
            "audio/mpeg": ("#3949AB", "audio"),
            "video/mp4": ("#5E35B1", "video"),
            "application/zip": ("#455A64", "archive"),
        }
        self.default_color = "#616161"
        self.default_icon = "file"

    def resolve(self, node: TreeNode) -> Tuple[str, str]:
        if node.type == "dir":
            return ("#424242", "folder")
        mime = node.mime or ""
        # تطبیق دقیق
        if mime in self.rules:
            return self.rules[mime]
        # تطبیق خانواده (مثل image/*)
        base = mime.split("/")[0] if "/" in mime else ""
        for k, v in self.rules.items():
            if k.endswith("/*") and k.startswith(base):
                return v
        return (self.default_color, self.default_icon)

# -----------------------------
# پیمایش فولدر
# -----------------------------
class DirectoryWalker:
    def __init__(self):
        mimetypes.init()

    def guess_mime(self, path: str) -> str:
        mime, _ = mimetypes.guess_type(path)
        return mime or "application/octet-stream"

    def build_tree(self, root_path: str) -> TreeNode:
        root = TreeNode(
            name=os.path.basename(root_path) or root_path,
            path=os.path.abspath(root_path),
            type="dir"
        )
        for dirpath, dirnames, filenames in os.walk(root_path):
            dirnames.sort()
            filenames.sort()

            # پیدا کردن گره والد بر اساس مسیر
            parent = self._find_node_by_path(root, os.path.abspath(dirpath))
            if parent is None:
                logger.warning(f"والد یافت نشد: {dirpath}")
                continue

            for d in dirnames:
                full = os.path.join(dirpath, d)
                parent.children.append(TreeNode(
                    name=d,
                    path=os.path.abspath(full),
                    type="dir"
                ))
            for f in filenames:
                full = os.path.join(dirpath, f)
                try:
                    size = os.path.getsize(full)
                except Exception:
                    size = 0
                parent.children.append(TreeNode(
                    name=f,
                    path=os.path.abspath(full),
                    type="file",
                    size=size,
                    mime=self.guess_mime(full)
                ))
        return root

    def _find_node_by_path(self, node: TreeNode, target_path: str) -> Optional[TreeNode]:
        if node.path == target_path:
            return node
        for ch in node.children:
            if ch.type == "dir":
                found = self._find_node_by_path(ch, target_path)
                if found:
                    return found
        return None

# -----------------------------
# خروجی‌ها
# -----------------------------
class ExporterXML:
    def build_xml(self, root: TreeNode) -> ElementTree:
        root_el = Element("folder", {"name": root.name, "path": root.path})
        self._add_children(root_el, root)
        return ElementTree(root_el)

    def _add_children(self, parent_el, node: TreeNode):
        for ch in node.children:
            if not ch.selected:
                continue
            if ch.type == "dir":
                el = SubElement(parent_el, "folder", {"name": ch.name, "path": ch.path})
                self._add_children(el, ch)
            else:
                attrs = {
                    "name": ch.name,
                    "path": ch.path,
                    "size": str(ch.size or 0),
                    "mime": ch.mime or ""
                }
                SubElement(parent_el, "file", attrs)

class ExporterCSV:
    def write_csv(self, root: TreeNode, csv_path: str):
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["نوع", "نام", "مسیر", "اندازه (بایت)", "MIME"])
            self._write_node(w, root)

    def _write_node(self, w, node: TreeNode):
        if node.selected:
            if node.type == "file":
                w.writerow(["فایل", node.name, node.path, node.size or 0, node.mime or ""])
            else:
                w.writerow(["پوشه", node.name, node.path, "", ""])
        for ch in node.children:
            self._write_node(w, ch)

# -----------------------------
# هندلر لاگ برای UI
# -----------------------------
class LogTextHandler(logging.Handler):
    def __init__(self, widget):
        super().__init__()
        self.widget = widget

    def emit(self, record):
        msg = self.format(record)
        QtCore.QMetaObject.invokeMethod(
            self.widget, "append", QtCore.Qt.QueuedConnection, QtCore.Q_ARG(str, msg)
        )

# -----------------------------
# UI: مدل و نمای درخت
# -----------------------------
class TreeModel(QtGui.QStandardItemModel):
    def __init__(self, registry: MimeRegistry):
        super().__init__()
        self.registry = registry
        self.setHorizontalHeaderLabels(["نام", "نوع", "اندازه", "MIME", "انتخاب"])

    def populate(self, root: TreeNode):
        self.removeRows(0, self.rowCount())
        root_item = self.invisibleRootItem()
        self._add_recursive(root_item, root)

    def _add_recursive(self, parent_item: QtGui.QStandardItem, node: TreeNode):
        color_hex, icon_name = self.registry.resolve(node)

        name_item = QtGui.QStandardItem(node.name)
        type_item = QtGui.QStandardItem("پوشه" if node.type == "dir" else "فایل")
        size_item = QtGui.QStandardItem("" if node.type == "dir" else self._human(node.size or 0))
        mime_item = QtGui.QStandardItem("" if node.type == "dir" else (node.mime or ""))

        check_item = QtGui.QStandardItem("")
        check_item.setCheckable(True)
        check_item.setCheckState(QtCore.Qt.Checked if node.selected else QtCore.Qt.Unchecked)

        # رنگ
        brush = QtGui.QBrush(QtGui.QColor(color_hex))
        for it in (name_item, type_item, size_item, mime_item):
            it.setForeground(brush)

        # آیکون‌ها (آیکون‌های پیش‌فرض سیستم/Qt)
        icon = self._icon_for(icon_name, node.type)
        name_item.setIcon(icon)

        # راست‌چین
        for it in (name_item, type_item, size_item, mime_item):
            it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)

        parent_item.appendRow([name_item, type_item, size_item, mime_item, check_item])

        # نگه‌داری مرجع داده روی آیتم
        name_item.setData(node, QtCore.Qt.UserRole + 1)
        check_item.setData(node, QtCore.Qt.UserRole + 1)

        for ch in node.children:
            self._add_recursive(name_item, ch)

    def _human(self, b: int) -> str:
        for unit in ["B", "KB", "MB", "GB", "TB"]:
            if b < 1024.0:
                return f"{b:.1f} {unit}"
            b /= 1024.0
        return f"{b:.1f} PB"

    def _icon_for(self, icon_name: str, node_type: str) -> QtGui.QIcon:
        style = QtWidgets.QApplication.style()  # ✅ گرفتن style از QApplication
        if node_type == "dir":
            return style.standardIcon(QtWidgets.QStyle.SP_DirIcon)
        mapping = {
            "text": QtWidgets.QStyle.SP_FileIcon,
            "html": QtWidgets.QStyle.SP_FileIcon,
            "json": QtWidgets.QStyle.SP_FileIcon,
            "xml": QtWidgets.QStyle.SP_FileIcon,
            "pdf": QtWidgets.QStyle.SP_DriveDVDIcon,
            "image": QtWidgets.QStyle.SP_FileIcon,
            "audio": QtWidgets.QStyle.SP_MediaPlay,
            "video": QtWidgets.QStyle.SP_MediaVolume,
            "archive": QtWidgets.QStyle.SP_TrashIcon,
            "file": QtWidgets.QStyle.SP_FileIcon,
        }
        return style.standardIcon(mapping.get(icon_name, QtWidgets.QStyle.SP_FileIcon))

# -----------------------------
# پنجره اصلی
# -----------------------------
class FolderTreeApp(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(1000, 650)
        self.setLayoutDirection(QtCore.Qt.RightToLeft)
        self._apply_vazir_font()

        self.registry = MimeRegistry()
        self.walker = DirectoryWalker()
        self.export_xml = ExporterXML()
        self.export_csv = ExporterCSV()

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        main = QtWidgets.QVBoxLayout(central)

        # نوار بالا
        top = QtWidgets.QHBoxLayout()
        self.path_edit = QtWidgets.QLineEdit()
        self.path_edit.setPlaceholderText("فولدر را وارد/دراپ کنید...")
        self.path_edit.setAlignment(QtCore.Qt.AlignRight)
        btn_browse = QtWidgets.QPushButton("انتخاب فولدر")
        btn_build = QtWidgets.QPushButton("ساخت درخت")
        btn_xml = QtWidgets.QPushButton("خروجی XML")
        btn_csv = QtWidgets.QPushButton("خروجی CSV")
        btn_filter = QtWidgets.QPushButton("فیلتر MIME...")

        btn_browse.clicked.connect(self._browse)
        btn_build.clicked.connect(self._build)
        btn_xml.clicked.connect(self._export_xml)
        btn_csv.clicked.connect(self._export_csv)
        btn_filter.clicked.connect(self._filter_dialog)

        top.addWidget(self.path_edit, 1)
        top.addWidget(btn_browse)
        top.addWidget(btn_build)
        top.addWidget(btn_xml)
        top.addWidget(btn_csv)
        top.addWidget(btn_filter)
        main.addLayout(top)

        # درخت
        self.tree = QtWidgets.QTreeView()
        self.tree.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.tree.setAlternatingRowColors(True)
        self.tree.setAcceptDrops(True)
        self.tree.setDragDropMode(QtWidgets.QAbstractItemView.DropOnly)
        self.tree.viewport().setAcceptDrops(True)
        self.model = TreeModel(self.registry)
        self.tree.setModel(self.model)
        self.tree.setHeaderHidden(False)
        self.tree.setLayoutDirection(QtCore.Qt.RightToLeft)
        main.addWidget(self.tree, 1)

        # وضعیت و لاگ
        status = QtWidgets.QHBoxLayout()
        self.status_label = QtWidgets.QLabel("آماده")
        self.status_label.setAlignment(QtCore.Qt.AlignRight)
        status.addWidget(self.status_label)
        main.addLayout(status)

        self.log_text = QtWidgets.QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setLayoutDirection(QtCore.Qt.RightToLeft)
        main.addWidget(QtWidgets.QLabel("لاگ برنامه:"))
        main.addWidget(self.log_text)

        # اتصال لاگ به UI
        ui_handler = LogTextHandler(self.log_text)
        ui_handler.setLevel(logging.INFO)
        ui_handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
        logger.addHandler(ui_handler)

        # درگ‌ودراپ پنجره
        self.setAcceptDrops(True)

        # رویداد تغییر چک‌باکس‌ها
        self.model.itemChanged.connect(self._on_item_changed)

        self.current_root: Optional[TreeNode] = None

    # فونت وزیرمتن
    def _apply_vazir_font(self):
        try:
            if os.path.exists(VAZIR_FONT_FILE):
                fid = QtGui.QFontDatabase.addApplicationFont(VAZIR_FONT_FILE)
                if fid != -1:
                    fams = QtGui.QFontDatabase.applicationFontFamilies(fid)
                    if fams:
                        f = QtGui.QFont(fams[0])
                        f.setBold(True)
                        self.setFont(f)
                        logger.info(f"فونت وزیرمتن اعمال شد: {fams[0]}")
                        return
            f = QtGui.QFont()
            f.setBold(True)
            self.setFont(f)
            logger.info("فونت سیستم (بولد) اعمال شد؛ Vazirmatn-Bold.ttf یافت نشد.")
        except Exception as e:
            logger.warning(f"خطا در اعمال فونت: {e}")

    # انتخاب فولدر
    def _browse(self):
        d = QtWidgets.QFileDialog.getExistingDirectory(self, "انتخاب فولدر", os.path.expanduser("~"))
        if d:
            self.path_edit.setText(d)
            self._build()

    # ساخت درخت
    def _build(self):
        p = self.path_edit.text().strip()
        if not p or not os.path.isdir(p):
            self.status_label.setText("مسیر معتبر نیست.")
            logger.error("مسیر معتبر نیست.")
            return
        self.status_label.setText("در حال ساخت...")
        QtWidgets.QApplication.setOverrideCursor(QtCore.Qt.WaitCursor)
        try:
            self.current_root = self.walker.build_tree(p)
            self.model.populate(self.current_root)
            self.tree.expandAll()
            self.tree.resizeColumnToContents(0)
            self.status_label.setText("درخت ساخته شد.")
            logger.info(f"درخت ساخته شد: {p}")
        except Exception as e:
            self.status_label.setText("خطا در ساخت درخت.")
            logger.exception(f"خطا: {e}")
        finally:
            QtWidgets.QApplication.restoreOverrideCursor()

    # تغییر چک‌باکس
    def _on_item_changed(self, item: QtGui.QStandardItem):
        node = item.data(QtCore.Qt.UserRole + 1)
        if not isinstance(node, TreeNode):
            return
        if item.isCheckable():
            node.selected = (item.checkState() == QtCore.Qt.Checked)

    # خروجی XML
    def _export_xml(self):
        if not self.current_root:
            self.status_label.setText("ابتدا درخت را بسازید.")
            return
        name = f"{self.current_root.name}_tree.xml"
        out, _ = QtWidgets.QFileDialog.getSaveFileName(self, "ذخیره XML", name, "XML Files (*.xml)")
        if out:
            try:
                tree = self.export_xml.build_xml(self.current_root)
                tree.write(out, encoding="utf-8", xml_declaration=True)
                self.status_label.setText("XML ذخیره شد.")
                logger.info(f"XML ذخیره شد: {out}")
            except Exception as e:
                self.status_label.setText("خطا در ذخیره XML.")
                logger.exception(f"XML error: {e}")

    # خروجی CSV
    def _export_csv(self):
        if not self.current_root:
            self.status_label.setText("ابتدا درخت را بسازید.")
            return
        name = f"{self.current_root.name}_tree.csv"
        out, _ = QtWidgets.QFileDialog.getSaveFileName(self, "ذخیره CSV", name, "CSV Files (*.csv)")
        if out:
            try:
                ExporterCSV().write_csv(self.current_root, out)
                self.status_label.setText("CSV ذخیره شد.")
                logger.info(f"CSV ذخیره شد: {out}")
            except Exception as e:
                self.status_label.setText("خطا در ذخیره CSV.")
                logger.exception(f"CSV error: {e}")

    # فیلتر MIME ساده
    def _filter_dialog(self):
        if not self.current_root:
            return
        text, ok = QtWidgets.QInputDialog.getText(self, "فیلتر MIME", "مثال: image/png یا image/* یا *.png")
        if not ok or not text.strip():
            return
        patt = text.strip().lower()

        def match(node: TreeNode) -> bool:
            if node.type == "dir":
                return True
            if patt.startswith("*."):
                return node.name.lower().endswith(patt[1:])
            if patt.endswith("/*"):
                base = patt.split("/")[0]
                return (node.mime or "").startswith(base + "/")
            return (node.mime or "").lower() == patt

        def apply(node: TreeNode):
            node.selected = match(node)
            for ch in node.children:
                apply(ch)

        apply(self.current_root)
        self.model.populate(self.current_root)
        self.tree.expandAll()
        self.status_label.setText(f"فیلتر اعمال شد: {patt}")

    # درگ‌ودراپ
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e: QtGui.QDropEvent):
        urls = e.mimeData().urls()
        if urls:
            p = urls[0].toLocalFile()
            if os.path.isdir(p):
                self.path_edit.setText(p)
                self._build()
            else:
                logger.warning("فقط فولدر قابل دراپ است.")
        e.acceptProposedAction()

# -----------------------------
# اجرا
# -----------------------------
def main():
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    os.environ.setdefault("QT_SCALE_FACTOR", "1")
    app = QtWidgets.QApplication(sys.argv)
    win = FolderTreeApp()
    win.show()
    logger.info("برنامه اجرا شد.")
    sys.exit(app.exec_())

if __name__ == "__main__":
    main()
