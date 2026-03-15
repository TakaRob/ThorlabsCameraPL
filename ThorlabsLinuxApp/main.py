import os
import sys
import time
import numpy as np
import cv2
from datetime import datetime

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
SDK_LIB_PATH = os.path.join(SCRIPT_DIR, "sdk")
CAPTURES_DIR = os.path.join(SCRIPT_DIR, "captures")

os.environ["LD_LIBRARY_PATH"] = SDK_LIB_PATH + ":" + os.environ.get("LD_LIBRARY_PATH", "")
os.makedirs(CAPTURES_DIR, exist_ok=True)

from thorlabs_tsi_sdk.tl_camera import TLCameraSDK
from thorlabs_tsi_sdk.tl_camera_enums import SENSOR_TYPE
from thorlabs_tsi_sdk.tl_mono_to_color_processor import MonoToColorProcessorSDK
from thorlabs_tsi_sdk.tl_mono_to_color_enums import COLOR_SPACE
from thorlabs_tsi_sdk.tl_color_enums import FORMAT

from PyQt5 import QtWidgets, QtCore, QtGui


# ---------------------------------------------------------------------------
# Camera acquisition thread
# ---------------------------------------------------------------------------
class CameraThread(QtCore.QThread):
    frame_ready = QtCore.pyqtSignal(np.ndarray)

    def __init__(self, camera, mono_to_color_processor, image_width, image_height, is_color):
        super().__init__()
        self._camera = camera
        self._processor = mono_to_color_processor
        self._width = image_width
        self._height = image_height
        self._is_color = is_color
        self._running = True

    def run(self):
        while self._running:
            frame = self._camera.get_pending_frame_or_null()
            if frame is not None:
                if self._is_color:
                    color_data = self._processor.transform_to_24(
                        frame.image_buffer, self._width, self._height
                    )
                    image = color_data.reshape(self._height, self._width, 3)
                else:
                    bit_shift = self._camera.bit_depth - 8
                    image = (frame.image_buffer >> bit_shift).astype(np.uint8)
                self.frame_ready.emit(image)
            else:
                time.sleep(0.005)

    def stop(self):
        self._running = False
        self.wait()


# ---------------------------------------------------------------------------
# Zoomable image widget with mouse-wheel zoom and click-drag pan
# ---------------------------------------------------------------------------
class ZoomableImageWidget(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._pixmap = None
        self._zoom = 1.0
        self._min_zoom = 0.1
        self._max_zoom = 10.0
        self._pan_offset = QtCore.QPointF(0, 0)
        self._drag_start = None
        self._drag_offset_start = None
        self.setMouseTracking(True)
        self.setStyleSheet("background-color: #1e1e1e; border-radius: 4px;")
        self.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)

    zoom_changed = QtCore.pyqtSignal(float)

    def set_image(self, pixmap):
        self._pixmap = pixmap
        self.update()

    def set_zoom(self, value):
        self._zoom = max(self._min_zoom, min(value, self._max_zoom))
        self._clamp_pan()
        self.zoom_changed.emit(self._zoom)
        self.update()

    def get_zoom(self):
        return self._zoom

    def reset_view(self):
        self._zoom = 1.0
        self._pan_offset = QtCore.QPointF(0, 0)
        self.zoom_changed.emit(self._zoom)
        self.update()

    def _fit_scale(self):
        if self._pixmap is None:
            return 1.0
        pw, ph = self._pixmap.width(), self._pixmap.height()
        if pw == 0 or ph == 0:
            return 1.0
        return min(self.width() / pw, self.height() / ph)

    def _clamp_pan(self):
        if self._pixmap is None:
            return
        fit = self._fit_scale()
        scale = fit * self._zoom
        img_w = self._pixmap.width() * scale
        img_h = self._pixmap.height() * scale

        max_dx = max(0, (img_w - self.width()) / 2)
        max_dy = max(0, (img_h - self.height()) / 2)
        self._pan_offset.setX(max(-max_dx, min(self._pan_offset.x(), max_dx)))
        self._pan_offset.setY(max(-max_dy, min(self._pan_offset.y(), max_dy)))

    def paintEvent(self, event):
        if self._pixmap is None:
            return
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)

        fit = self._fit_scale()
        scale = fit * self._zoom
        img_w = self._pixmap.width() * scale
        img_h = self._pixmap.height() * scale

        x = (self.width() - img_w) / 2 + self._pan_offset.x()
        y = (self.height() - img_h) / 2 + self._pan_offset.y()

        target = QtCore.QRectF(x, y, img_w, img_h)
        source = QtCore.QRectF(0, 0, self._pixmap.width(), self._pixmap.height())
        painter.drawPixmap(target, self._pixmap, source)
        painter.end()

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        factor = 1.15 if delta > 0 else 1 / 1.15
        self.set_zoom(self._zoom * factor)

    def mousePressEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton and self._zoom > 1.0:
            self._drag_start = event.pos()
            self._drag_offset_start = QtCore.QPointF(self._pan_offset)
            self.setCursor(QtCore.Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._drag_start is not None:
            delta = event.pos() - self._drag_start
            self._pan_offset = self._drag_offset_start + QtCore.QPointF(delta)
            self._clamp_pan()
            self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == QtCore.Qt.LeftButton:
            self._drag_start = None
            self.setCursor(QtCore.Qt.ArrowCursor)

    def mouseDoubleClickEvent(self, event):
        self.reset_view()


# ---------------------------------------------------------------------------
# File browser thumbnail item
# ---------------------------------------------------------------------------
class ThumbnailItem(QtWidgets.QListWidgetItem):
    def __init__(self, filepath):
        super().__init__()
        self.filepath = filepath
        name = os.path.basename(filepath)
        self.setText(name)
        self.setToolTip(filepath)
        if filepath.lower().endswith((".png", ".jpg", ".bmp", ".tiff")):
            icon = QtGui.QIcon(filepath)
            self.setIcon(icon)
        else:
            self.setIcon(self.style_video_icon())

    @staticmethod
    def style_video_icon():
        pix = QtGui.QPixmap(120, 90)
        pix.fill(QtGui.QColor(50, 50, 50))
        painter = QtGui.QPainter(pix)
        painter.setPen(QtGui.QColor(200, 60, 60))
        painter.setFont(QtGui.QFont("sans-serif", 20, QtGui.QFont.Bold))
        painter.drawText(pix.rect(), QtCore.Qt.AlignCenter, "▶")
        painter.end()
        return QtGui.QIcon(pix)


# ---------------------------------------------------------------------------
# Main window
# ---------------------------------------------------------------------------
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, camera, sdk, mono_to_color_sdk, mono_to_color_processor,
                 image_width, image_height, is_color):
        super().__init__()
        self._camera = camera
        self._sdk = sdk
        self._mono_to_color_sdk = mono_to_color_sdk
        self._mono_to_color_processor = mono_to_color_processor
        self._width = image_width
        self._height = image_height
        self._is_color = is_color
        self._current_frame = None

        self._recording = False
        self._video_writer = None
        self._record_start = None
        self._record_frame_count = 0

        self.setWindowTitle("Thorlabs CS165CU — Live View")
        self.setMinimumSize(1200, 750)

        central = QtWidgets.QWidget()
        self.setCentralWidget(central)
        main_layout = QtWidgets.QHBoxLayout(central)
        main_layout.setSpacing(8)

        # --- Left panel: live view + controls ---
        left_panel = QtWidgets.QVBoxLayout()
        main_layout.addLayout(left_panel, stretch=3)

        self._image_widget = ZoomableImageWidget()
        self._image_widget.zoom_changed.connect(self._on_zoom_changed_from_widget)
        left_panel.addWidget(self._image_widget, stretch=1)

        # Row 1: filename + capture + record
        row1 = QtWidgets.QHBoxLayout()
        left_panel.addLayout(row1)

        row1.addWidget(QtWidgets.QLabel("Filename:"))
        self._filename_edit = QtWidgets.QLineEdit()
        self._filename_edit.setPlaceholderText("e.g. capture1  (leave blank for timestamp)")
        self._filename_edit.setFixedWidth(280)
        row1.addWidget(self._filename_edit)

        row1.addSpacing(10)

        self._capture_btn = QtWidgets.QPushButton("  Capture  ")
        self._capture_btn.setStyleSheet(
            "QPushButton { background-color: #2d7d46; color: white; padding: 6px 18px;"
            " font-weight: bold; border-radius: 4px; }"
            "QPushButton:hover { background-color: #3a9d58; }"
        )
        self._capture_btn.clicked.connect(self._on_capture)
        row1.addWidget(self._capture_btn)

        row1.addSpacing(10)

        self._record_btn = QtWidgets.QPushButton("  Record  ")
        self._record_btn.setStyleSheet(
            "QPushButton { background-color: #8b2222; color: white; padding: 6px 18px;"
            " font-weight: bold; border-radius: 4px; }"
            "QPushButton:hover { background-color: #a83232; }"
        )
        self._record_btn.clicked.connect(self._on_record_toggle)
        row1.addWidget(self._record_btn)

        self._record_indicator = QtWidgets.QLabel("")
        self._record_indicator.setStyleSheet("color: #cc3333; font-weight: bold;")
        row1.addWidget(self._record_indicator)

        row1.addStretch()

        # Row 2: exposure + zoom + status
        row2 = QtWidgets.QHBoxLayout()
        left_panel.addLayout(row2)

        row2.addWidget(QtWidgets.QLabel("Exposure (ms):"))
        self._exposure_spin = QtWidgets.QDoubleSpinBox()
        self._exposure_spin.setRange(0.1, 5000.0)
        self._exposure_spin.setDecimals(1)
        self._exposure_spin.setSingleStep(1.0)
        self._exposure_spin.setValue(camera.exposure_time_us / 1000.0)
        self._exposure_spin.setFixedWidth(100)
        self._exposure_spin.valueChanged.connect(self._on_exposure_changed)
        row2.addWidget(self._exposure_spin)

        row2.addSpacing(20)

        row2.addWidget(QtWidgets.QLabel("Zoom:"))
        self._zoom_slider = QtWidgets.QSlider(QtCore.Qt.Horizontal)
        self._zoom_slider.setRange(10, 1000)
        self._zoom_slider.setValue(100)
        self._zoom_slider.setFixedWidth(160)
        self._zoom_slider.valueChanged.connect(self._on_zoom_slider)
        row2.addWidget(self._zoom_slider)

        self._zoom_label = QtWidgets.QLabel("1.0x")
        self._zoom_label.setFixedWidth(45)
        row2.addWidget(self._zoom_label)

        reset_zoom_btn = QtWidgets.QPushButton("Fit")
        reset_zoom_btn.setFixedWidth(40)
        reset_zoom_btn.clicked.connect(self._image_widget.reset_view)
        row2.addWidget(reset_zoom_btn)

        row2.addStretch()

        self._status_label = QtWidgets.QLabel(f"{image_width}×{image_height}")
        self._status_label.setStyleSheet("color: #888;")
        row2.addWidget(self._status_label)

        # --- Right panel: file browser ---
        right_panel = QtWidgets.QVBoxLayout()
        main_layout.addLayout(right_panel, stretch=1)

        header_row = QtWidgets.QHBoxLayout()
        right_panel.addLayout(header_row)

        header_label = QtWidgets.QLabel("Saved Files")
        header_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        header_row.addWidget(header_label)
        header_row.addStretch()

        open_folder_btn = QtWidgets.QPushButton("Open Folder")
        open_folder_btn.setFixedWidth(100)
        open_folder_btn.clicked.connect(self._open_captures_folder)
        header_row.addWidget(open_folder_btn)

        self._file_list = QtWidgets.QListWidget()
        self._file_list.setIconSize(QtCore.QSize(120, 90))
        self._file_list.setSpacing(4)
        self._file_list.setStyleSheet(
            "QListWidget { background-color: #2b2b2b; border-radius: 4px; }"
            "QListWidget::item { color: #ddd; padding: 4px; }"
            "QListWidget::item:selected { background-color: #3a6ea5; }"
        )
        self._file_list.itemDoubleClicked.connect(self._on_file_double_click)
        right_panel.addWidget(self._file_list)

        self._preview_label = QtWidgets.QLabel("Double-click an image to preview")
        self._preview_label.setAlignment(QtCore.Qt.AlignCenter)
        self._preview_label.setFixedHeight(200)
        self._preview_label.setStyleSheet(
            "background-color: #1e1e1e; color: #888; border-radius: 4px;"
        )
        right_panel.addWidget(self._preview_label)

        # --- Recording timer ---
        self._record_timer = QtCore.QTimer()
        self._record_timer.timeout.connect(self._update_record_indicator)

        # --- Load existing files and start camera thread ---
        self._load_existing_captures()

        self._cam_thread = CameraThread(
            camera, mono_to_color_processor, image_width, image_height, is_color
        )
        self._cam_thread.frame_ready.connect(self._on_frame)
        self._cam_thread.start()

    # -- Frame handling --

    def _on_frame(self, image):
        self._current_frame = image.copy()

        if self._recording and self._video_writer is not None:
            bgr = cv2.cvtColor(image, cv2.COLOR_RGB2BGR) if len(image.shape) == 3 else image
            self._video_writer.write(bgr)
            self._record_frame_count += 1

        h, w = image.shape[:2]
        if len(image.shape) == 3:
            bytes_per_line = 3 * w
            fmt = QtGui.QImage.Format_RGB888
        else:
            bytes_per_line = w
            fmt = QtGui.QImage.Format_Grayscale8

        qimg = QtGui.QImage(image.data, w, h, bytes_per_line, fmt)
        self._image_widget.set_image(QtGui.QPixmap.fromImage(qimg))

    # -- Exposure --

    def _on_exposure_changed(self, value_ms):
        us = int(value_ms * 1000)
        us = max(1, min(us, 5000000))
        self._camera.exposure_time_us = us

    # -- Zoom --

    def _on_zoom_slider(self, value):
        zoom = value / 100.0
        self._image_widget.set_zoom(zoom)

    def _on_zoom_changed_from_widget(self, zoom):
        self._zoom_slider.blockSignals(True)
        self._zoom_slider.setValue(int(zoom * 100))
        self._zoom_slider.blockSignals(False)
        self._zoom_label.setText(f"{zoom:.1f}x")

    # -- Filename helper --

    def _resolve_filename(self, extension):
        name = self._filename_edit.text().strip()
        if not name:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
            name = f"capture_{timestamp}"
        name = name.replace(" ", "_")
        if not name.lower().endswith(extension):
            name += extension
        return name

    # -- Capture --

    def _on_capture(self):
        if self._current_frame is None:
            return

        filename = self._resolve_filename(".png")
        filepath = os.path.join(CAPTURES_DIR, filename)

        if len(self._current_frame.shape) == 3:
            save_img = cv2.cvtColor(self._current_frame, cv2.COLOR_RGB2BGR)
        else:
            save_img = self._current_frame
        cv2.imwrite(filepath, save_img)

        self._add_thumbnail(filepath)
        self._status_label.setText(f"Saved: {filename}")

    # -- Video recording --

    def _on_record_toggle(self):
        if not self._recording:
            self._start_recording()
        else:
            self._stop_recording()

    def _start_recording(self):
        if self._current_frame is None:
            return

        filename = self._resolve_filename(".avi")
        filepath = os.path.join(CAPTURES_DIR, filename)

        h, w = self._current_frame.shape[:2]
        fourcc = cv2.VideoWriter_fourcc(*"MJPG")
        self._video_writer = cv2.VideoWriter(filepath, fourcc, 20.0, (w, h), isColor=(len(self._current_frame.shape) == 3))
        if not self._video_writer.isOpened():
            self._status_label.setText("ERROR: Could not open video writer")
            self._video_writer = None
            return

        self._recording = True
        self._record_filepath = filepath
        self._record_start = time.time()
        self._record_frame_count = 0

        self._record_btn.setText("  Stop  ")
        self._record_btn.setStyleSheet(
            "QPushButton { background-color: #cc3333; color: white; padding: 6px 18px;"
            " font-weight: bold; border-radius: 4px; }"
            "QPushButton:hover { background-color: #e04444; }"
        )
        self._capture_btn.setEnabled(False)
        self._filename_edit.setEnabled(False)
        self._record_timer.start(500)
        self._status_label.setText(f"Recording: {filename}")

    def _stop_recording(self):
        self._recording = False
        self._record_timer.stop()

        if self._video_writer is not None:
            self._video_writer.release()
            self._video_writer = None

        elapsed = time.time() - self._record_start if self._record_start else 0
        filename = os.path.basename(self._record_filepath)

        self._record_btn.setText("  Record  ")
        self._record_btn.setStyleSheet(
            "QPushButton { background-color: #8b2222; color: white; padding: 6px 18px;"
            " font-weight: bold; border-radius: 4px; }"
            "QPushButton:hover { background-color: #a83232; }"
        )
        self._record_indicator.setText("")
        self._capture_btn.setEnabled(True)
        self._filename_edit.setEnabled(True)
        self._status_label.setText(
            f"Saved: {filename} ({elapsed:.1f}s, {self._record_frame_count} frames)"
        )
        self._add_thumbnail(self._record_filepath)

    def _update_record_indicator(self):
        if not self._recording:
            return
        elapsed = time.time() - self._record_start
        mins, secs = divmod(int(elapsed), 60)
        dot = "●" if int(elapsed * 2) % 2 == 0 else " "
        self._record_indicator.setText(f" {dot} REC  {mins:02d}:{secs:02d}")

    # -- File browser --

    def _load_existing_captures(self):
        if not os.path.isdir(CAPTURES_DIR):
            return
        exts = (".png", ".jpg", ".tiff", ".bmp", ".avi", ".mp4")
        files = sorted(
            [f for f in os.listdir(CAPTURES_DIR) if f.lower().endswith(exts)],
            key=lambda f: os.path.getmtime(os.path.join(CAPTURES_DIR, f)),
            reverse=True,
        )
        for fname in files:
            self._add_thumbnail(os.path.join(CAPTURES_DIR, fname))

    def _add_thumbnail(self, filepath):
        item = ThumbnailItem(filepath)
        self._file_list.insertItem(0, item)

    def _on_file_double_click(self, item):
        if not isinstance(item, ThumbnailItem):
            return
        if item.filepath.lower().endswith((".avi", ".mp4")):
            QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(item.filepath))
            return
        pixmap = QtGui.QPixmap(item.filepath)
        if pixmap.isNull():
            return
        scaled = pixmap.scaled(
            self._preview_label.width(), self._preview_label.height(),
            QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation
        )
        self._preview_label.setPixmap(scaled)

    def _open_captures_folder(self):
        QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(CAPTURES_DIR))

    # -- Cleanup --

    def closeEvent(self, event):
        if self._recording:
            self._stop_recording()
        self._cam_thread.stop()
        event.accept()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------
def main():
    print("Opening Thorlabs camera SDK...")

    sdk = TLCameraSDK()
    cameras = sdk.discover_available_cameras()
    if not cameras:
        print("ERROR: No Thorlabs cameras detected.")
        print("  - Is the camera plugged into a USB 3.0 port?")
        print("  - Did you run sudo ./setup.sh and re-plug the camera?")
        sys.exit(1)

    serial = cameras[0]
    print(f"Found camera: {serial}")

    cam = sdk.open_camera(serial)
    cam.exposure_time_us = 50000
    cam.frames_per_trigger_zero_for_unlimited = 0
    cam.image_poll_timeout_ms = 0
    cam.arm(2)

    image_width = cam.image_width_pixels
    image_height = cam.image_height_pixels
    is_color = cam.camera_sensor_type == SENSOR_TYPE.BAYER

    mono_to_color_sdk = None
    mono_to_color_processor = None

    if is_color:
        mono_to_color_sdk = MonoToColorProcessorSDK()
        mono_to_color_processor = mono_to_color_sdk.create_mono_to_color_processor(
            cam.camera_sensor_type,
            cam.color_filter_array_phase,
            cam.get_color_correction_matrix(),
            cam.get_default_white_balance_matrix(),
            cam.bit_depth,
        )
        mono_to_color_processor.color_space = COLOR_SPACE.SRGB
        mono_to_color_processor.output_format = FORMAT.RGB_PIXEL

    print(f"Resolution: {image_width}×{image_height}  Color: {is_color}")
    print(f"Files save to: {CAPTURES_DIR}")

    cam.issue_software_trigger()

    app = QtWidgets.QApplication(sys.argv)
    app.setStyle("Fusion")

    palette = QtGui.QPalette()
    palette.setColor(QtGui.QPalette.Window, QtGui.QColor(43, 43, 43))
    palette.setColor(QtGui.QPalette.WindowText, QtGui.QColor(220, 220, 220))
    palette.setColor(QtGui.QPalette.Base, QtGui.QColor(30, 30, 30))
    palette.setColor(QtGui.QPalette.Text, QtGui.QColor(220, 220, 220))
    palette.setColor(QtGui.QPalette.Button, QtGui.QColor(53, 53, 53))
    palette.setColor(QtGui.QPalette.ButtonText, QtGui.QColor(220, 220, 220))
    palette.setColor(QtGui.QPalette.Highlight, QtGui.QColor(58, 110, 165))
    app.setPalette(palette)

    window = MainWindow(cam, sdk, mono_to_color_sdk, mono_to_color_processor,
                        image_width, image_height, is_color)
    window.show()
    exit_code = app.exec_()

    print("Cleaning up...")
    cam.disarm()
    cam.dispose()
    if mono_to_color_processor:
        mono_to_color_processor.dispose()
    if mono_to_color_sdk:
        mono_to_color_sdk.dispose()
    sdk.dispose()
    print("Done.")
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
