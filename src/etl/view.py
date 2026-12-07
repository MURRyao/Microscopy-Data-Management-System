from __future__ import annotations

import io
from datetime import timedelta
from pathlib import Path

from PIL import Image as PILImage
from PyQt5.QtCore import QDate, Qt
from PyQt5.QtGui import QPixmap
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

_PREVIEW_PX = 400


class ETLView(QMainWindow):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._marker_checks: dict[str, QCheckBox] = {}
        self._structure_checks: dict[str, QCheckBox] = {}
        self.setWindowTitle("Microscopy Lakehouse")
        self.setMinimumSize(1060, 720)
        self._build_ui()

    def _build_ui(self):
        tabs = QTabWidget()
        tabs.addTab(self._build_upload_tab(), "Загрузка")
        tabs.addTab(self._build_search_tab(), "Поиск")
        self.setCentralWidget(tabs)

    def _build_upload_tab(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        header = QHBoxLayout()
        header.addWidget(QLabel("ND2/TIFF Lakehouse uploader"))
        refresh = QPushButton("Обновить справочники")
        refresh.clicked.connect(self.controller.refresh_references)
        header.addStretch()
        header.addWidget(refresh)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setChildrenCollapsible(False)
        form_scroll = QScrollArea()
        form_scroll.setWidgetResizable(True)
        form_scroll.setFrameShape(QFrame.NoFrame)
        form_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        form_scroll.setWidget(self._build_upload_form())
        splitter.addWidget(form_scroll)
        splitter.addWidget(self._build_preview())
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)
        splitter.setSizes([640, 420])
        layout.addWidget(splitter, stretch=1)
        upload = QPushButton("Загрузить оригинал")
        upload.setMinimumHeight(42)
        upload.clicked.connect(self.controller.run_etl)
        layout.addWidget(upload)
        return root

    def _build_upload_form(self):
        form = QWidget()
        form.setMinimumWidth(520)
        form.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        layout = QVBoxLayout(form)
        layout.setContentsMargins(0, 0, 8, 0)
        layout.setSpacing(8)

        file_group = QGroupBox("Оригинальный файл")
        file_layout = QHBoxLayout(file_group)
        self._file_edit = QLineEdit()
        self._file_edit.setReadOnly(True)
        choose = QPushButton("Выбрать ND2/TIFF")
        choose.clicked.connect(self._choose_file)
        file_layout.addWidget(self._file_edit)
        file_layout.addWidget(choose)
        layout.addWidget(file_group)

        catalog_group = QGroupBox("Обязательные связи")
        catalog_form = QFormLayout(catalog_group)
        self._experiment_combo = QComboBox()
        self._instrument_combo = QComboBox()
        self._operator_combo = QComboBox()
        catalog_form.addRow("Эксперимент *", self._experiment_combo)
        catalog_form.addRow("Прибор *", self._instrument_combo)
        catalog_form.addRow("Оператор", self._operator_combo)
        layout.addWidget(catalog_group)

        image_group = QGroupBox("Метаданные снимка")
        image_form = QFormLayout(image_group)
        self._resolution_edit = QLineEdit()
        self._resolution_edit.setPlaceholderText("например, 0.25 µm/px")
        self._channels_edit = QLineEdit()
        self._channels_edit.setPlaceholderText("например, 3")
        image_form.addRow("Разрешение", self._resolution_edit)
        image_form.addRow("Каналы", self._channels_edit)
        layout.addWidget(image_group)

        subject_group = QGroupBox("Субъект (заполняется целиком или не заполняется)")
        subject_form = QFormLayout(subject_group)
        self._genetic_line = QLineEdit()
        self._sex_combo = QComboBox()
        self._sex_combo.addItem("Не указано", None)
        self._sex_combo.addItem("male", "male")
        self._sex_combo.addItem("female", "female")
        self._age_edit = QLineEdit()
        subject_form.addRow("Генетическая линия", self._genetic_line)
        subject_form.addRow("Пол", self._sex_combo)
        subject_form.addRow("Возраст, недель", self._age_edit)
        layout.addWidget(subject_group)

        self._markers_group = QGroupBox("IHC-маркеры")
        self._markers_layout = QGridLayout(self._markers_group)
        layout.addWidget(self._markers_group)
        self._structures_group = QGroupBox("Структуры и признаки")
        structures_layout = QVBoxLayout(self._structures_group)

        top_row = QHBoxLayout()
        self._cb_meninges = QCheckBox("Оболочки (meninges)")
        self._cb_brain = QCheckBox("Головной мозг (brain)")
        top_row.addWidget(self._cb_meninges)
        top_row.addWidget(self._cb_brain)
        top_row.addStretch()
        structures_layout.addLayout(top_row)

        meninges_group = QGroupBox("Уточнение оболочек")
        meninges_layout = QHBoxLayout(meninges_group)
        self._cb_sss = QCheckBox("Верхний сагиттальный синус")
        self._cb_confluence = QCheckBox("Слияние синусов")
        self._cb_transverse = QCheckBox("Поперечный синус")
        for checkbox in (self._cb_sss, self._cb_confluence, self._cb_transverse):
            meninges_layout.addWidget(checkbox)
        meninges_layout.addStretch()
        structures_layout.addWidget(meninges_group)

        brain_group = QGroupBox("Уточнение головного мозга")
        brain_layout = QHBoxLayout(brain_group)
        self._cb_cortex = QCheckBox("Кора")
        self._cb_thalamus = QCheckBox("Таламус")
        self._cb_hypothalamus = QCheckBox("Гипоталамус")
        for checkbox in (self._cb_cortex, self._cb_thalamus, self._cb_hypothalamus):
            brain_layout.addWidget(checkbox)
        brain_layout.addStretch()
        structures_layout.addWidget(brain_group)

        phenotype_group = QGroupBox("Признаки")
        phenotype_layout = QHBoxLayout(phenotype_group)
        self._cb_lymphatic_vessels = QCheckBox("Лимфатические сосуды")
        phenotype_layout.addWidget(self._cb_lymphatic_vessels)
        phenotype_layout.addStretch()
        structures_layout.addWidget(phenotype_group)

        self._structures_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)

        self._structure_checks = {
            "meninges": self._cb_meninges,
            "brain": self._cb_brain,
            "superior_sagittal_sinus": self._cb_sss,
            "confluence_of_sinuses": self._cb_confluence,
            "transverse_sinus": self._cb_transverse,
            "cortex": self._cb_cortex,
            "thalamus": self._cb_thalamus,
            "hypothalamus": self._cb_hypothalamus,
            "lymphatic_vessels": self._cb_lymphatic_vessels,
        }
        layout.addWidget(self._structures_group)
        layout.addStretch()
        return form

    def _build_preview(self):
        panel = QWidget()
        panel.setMinimumWidth(340)
        layout = QVBoxLayout(panel)
        layout.addWidget(QLabel("Предпросмотр"), alignment=Qt.AlignCenter)
        self._preview_label = QLabel("Файл не выбран")
        self._preview_label.setAlignment(Qt.AlignCenter)
        self._preview_label.setMinimumSize(320, 320)
        self._preview_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._preview_label.setFrameShape(QFrame.StyledPanel)
        self._preview_label.setWordWrap(True)
        layout.addWidget(self._preview_label, stretch=1)
        self._file_info = QLabel()
        self._file_info.setAlignment(Qt.AlignCenter)
        self._file_info.setWordWrap(True)
        layout.addWidget(self._file_info)
        return panel

    def _build_search_tab(self):
        root = QWidget()
        layout = QVBoxLayout(root)
        filters = QGroupBox("Фильтры")
        grid = QGridLayout(filters)
        self._search_experiment = QComboBox()
        self._search_sex = QComboBox()
        self._search_sex.addItem("Любой", None)
        self._search_sex.addItem("male", "male")
        self._search_sex.addItem("female", "female")
        grid.addWidget(QLabel("Эксперимент"), 0, 0)
        grid.addWidget(self._search_experiment, 0, 1)
        grid.addWidget(QLabel("Пол"), 0, 2)
        grid.addWidget(self._search_sex, 0, 3)

        self._date_from_enabled = QCheckBox("Дата загрузки от")
        self._date_from = QDateEdit(QDate.currentDate())
        self._date_from.setCalendarPopup(True)
        self._date_to_enabled = QCheckBox("до")
        self._date_to = QDateEdit(QDate.currentDate())
        self._date_to.setCalendarPopup(True)
        grid.addWidget(self._date_from_enabled, 1, 0)
        grid.addWidget(self._date_from, 1, 1)
        grid.addWidget(self._date_to_enabled, 1, 2)
        grid.addWidget(self._date_to, 1, 3)

        self._age_from_enabled = QCheckBox("Возраст от")
        self._age_from = QSpinBox()
        self._age_from.setRange(0, 10000)
        self._age_to_enabled = QCheckBox("до")
        self._age_to = QSpinBox()
        self._age_to.setRange(0, 10000)
        grid.addWidget(self._age_from_enabled, 2, 0)
        grid.addWidget(self._age_from, 2, 1)
        grid.addWidget(self._age_to_enabled, 2, 2)
        grid.addWidget(self._age_to, 2, 3)

        self._search_markers_group = QGroupBox("Все выбранные маркеры присутствуют")
        self._search_markers_layout = QHBoxLayout(self._search_markers_group)
        grid.addWidget(self._search_markers_group, 3, 0, 1, 4)
        layout.addWidget(filters)
        button = QPushButton("Найти")
        button.clicked.connect(self.controller.search)
        layout.addWidget(button)

        self._results = QTableWidget(0, 11)
        self._results.setHorizontalHeaderLabels([
            "Файл", "Asset ID", "Эксперимент", "Прибор", "Загружен", "Формат",
            "Размер", "Разрешение", "Каналы", "Статус", "S3 URI",
        ])
        self._results.setEditTriggers(QTableWidget.NoEditTriggers)
        self._results.setWordWrap(False)
        layout.addWidget(self._results, stretch=1)
        return root

    def set_reference_data(self, data):
        self._set_combo(self._experiment_combo, data["experiments"], "experiment_id", "name", "Выберите эксперимент")
        self._set_combo(self._instrument_combo, data["instruments"], "instrument_id", "name", "Выберите прибор")
        self._set_combo(self._operator_combo, data["operators"], "operator_id", "login", "Не указан")
        self._set_combo(self._search_experiment, data["experiments"], "experiment_id", "name", "Все эксперименты")
        self._set_checks(self._markers_layout, self._marker_checks, data["markers"], "marker_code", "display_name")
        self._set_structure_definitions(data["structures"])
        self._search_marker_checks = {}
        self._clear_layout(self._search_markers_layout)
        for row in data["markers"]:
            check = QCheckBox(row["display_name"])
            self._search_marker_checks[row["marker_code"]] = check
            self._search_markers_layout.addWidget(check)
        self._search_markers_layout.addStretch()

    @staticmethod
    def _set_combo(combo, rows, value_key, text_key, placeholder):
        current = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(placeholder, None)
        for row in rows:
            combo.addItem(row[text_key], str(row[value_key]))
        index = combo.findData(current)
        combo.setCurrentIndex(index if index >= 0 else 0)
        combo.blockSignals(False)

    def _set_checks(self, layout, target, rows, key, label):
        previous = {code: checkbox.isChecked() for code, checkbox in target.items()}
        target.clear()
        self._clear_layout(layout)
        for index, row in enumerate(rows):
            check = QCheckBox(row[label])
            check.setChecked(previous.get(row[key], False))
            target[row[key]] = check
            layout.addWidget(check, index // 2, index % 2)

    def _set_structure_definitions(self, rows):
        """Keep the legacy hierarchical layout while using catalog-driven labels."""
        definitions = {row["structure_code"]: row["display_name"] for row in rows}
        for code, checkbox in self._structure_checks.items():
            checkbox.setVisible(code in definitions)
            if code in definitions:
                checkbox.setText(definitions[code])

    @staticmethod
    def _clear_layout(layout):
        while layout.count():
            item = layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _choose_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите оригинал", "", "Microscopy raw (*.nd2 *.ND2 *.tif *.TIF *.tiff *.TIFF)"
        )
        if path:
            self._file_edit.setText(path)
            self._update_preview(path)

    def _update_preview(self, path: str):
        file_path = Path(path)
        size = file_path.stat().st_size
        self._file_info.setText(f"{file_path.name}\n{size / 1024 / 1024:.2f} MiB")
        if file_path.suffix.lower() not in {".tif", ".tiff"}:
            self._preview_label.setPixmap(QPixmap())
            self._preview_label.setText("Предпросмотр ND2 недоступен\nОригинал будет сохранён без преобразования.")
            return
        try:
            image = PILImage.open(path)
            image.seek(0)
            image = image.convert("RGB")
            image.thumbnail((_PREVIEW_PX, _PREVIEW_PX))
            buffer = io.BytesIO()
            image.save(buffer, format="PNG")
            pixmap = QPixmap()
            pixmap.loadFromData(buffer.getvalue())
            self._preview_label.setPixmap(pixmap)
        except Exception as exc:
            self._preview_label.setPixmap(QPixmap())
            self._preview_label.setText(f"Не удалось показать TIFF:\n{exc}")

    def selected_file(self):
        return self._file_edit.text()

    def upload_metadata(self):
        channels = self._channels_edit.text().strip()
        try:
            channel_count = int(channels) if channels else None
        except ValueError as exc:
            raise ValueError("Число каналов должно быть целым.") from exc
        line = self._genetic_line.text().strip()
        sex = self._sex_combo.currentData()
        age = self._age_edit.text().strip()
        subject = None
        if line or sex or age:
            try:
                subject = {"genetic_line": line, "sex": sex, "age_weeks": int(age) if age else None}
            except ValueError as exc:
                raise ValueError("Возраст должен быть целым числом.") from exc
        return {
            "experiment_id": self._experiment_combo.currentData(),
            "instrument_id": self._instrument_combo.currentData(),
            "operator_id": self._operator_combo.currentData(),
            "image_resolution": self._resolution_edit.text().strip() or None,
            "channel_count": channel_count,
            "subject": subject,
            "markers": {key: check.isChecked() for key, check in self._marker_checks.items()},
            "structures": {key: check.isChecked() for key, check in self._structure_checks.items()},
        }

    def search_filters(self):
        date_from = self._date_from.date().toPyDate() if self._date_from_enabled.isChecked() else None
        date_to = self._date_to.date().toPyDate() + timedelta(days=1) if self._date_to_enabled.isChecked() else None
        return {
            "experiment_id": self._search_experiment.currentData(),
            "sex": self._search_sex.currentData(),
            "date_from": date_from,
            "date_to": date_to,
            "age_from": self._age_from.value() if self._age_from_enabled.isChecked() else None,
            "age_to": self._age_to.value() if self._age_to_enabled.isChecked() else None,
            "markers": [key for key, check in self._search_marker_checks.items() if check.isChecked()],
        }

    def set_search_results(self, rows):
        self._results.setRowCount(len(rows))
        for row_index, row in enumerate(rows):
            values = [
                row["original_filename"], str(row["asset_id"]), row["experiment_name"], row["instrument_name"],
                row["uploaded_at"].isoformat(sep=" ", timespec="seconds"), row["file_format"],
                str(row["byte_size"]), row["image_resolution"] or "", str(row["channel_count"] or ""),
                row["lifecycle_status"], row["s3_uri"],
            ]
            for column, value in enumerate(values):
                self._results.setItem(row_index, column, QTableWidgetItem(value))
        self._results.resizeColumnsToContents()

    def show_error(self, message):
        QMessageBox.critical(self, "Ошибка", message)

    def show_success(self, message):
        QMessageBox.information(self, "Успех", message)
