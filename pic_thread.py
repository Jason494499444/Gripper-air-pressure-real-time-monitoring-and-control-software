# python
import time
import random
import threading
from threading import Thread, Event, Lock
from typing import Any, List

import numpy as np
from PyQt5.QtCore import QObject, pyqtSignal, QTimer
from PyQt5.QtWidgets import QApplication, QWidget, QVBoxLayout, QPushButton
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure


class DataEmitter(QObject):
    data_signal = pyqtSignal(object)


class PicWidget(QWidget):
    def __init__(self, parent=None, title: str = "Plot Window"):
        super().__init__(parent)
        self.setWindowTitle(title)
        self._setup_ui()

    def _setup_ui(self):
        self.canvas = FigureCanvas(Figure(figsize=(6, 4)))
        self.ax = self.canvas.figure.add_subplot(111)
        layout = QVBoxLayout(self)
        layout.addWidget(self.canvas)
        self.resize(640, 480)


    def update_plot(self, data: Any):
        try:
            arr = np.asarray(data, dtype=float)
            self.ax.clear()
            # 支持 [(x,y), ...] 或 [y0, y1, ...] 两种格式
            if arr.ndim == 2 and arr.shape[1] == 2:
                x = arr[:, 0]
                y = arr[:, 1]
                self.ax.plot(x, y, '-o', markersize=3, linewidth=1)
            else:
                y = arr.ravel()
                self.ax.plot(y, '-o', markersize=3, linewidth=1)
            # 轴标签（含单位）
            self.ax.set_xlabel("Time (s)")
            self.ax.set_ylabel("Pressure (kPa)")
            self.canvas.draw_idle()
        except Exception as e:
            print("update_plot error:", e)


class PicThread(Thread):
    """
    后台线程：定期把当前 datalist 的副本通过 emitter 发出（如果提供 emitter）。
    emitter 可为 DataEmitter（含 data_signal）或自定义的 PressureSignal（含 pressure_ready）。
    如果不提供 emitter，线程只维护 datalist，主线程可直接 append 数据并让 GUI 用定时器/信号绘图。
    """
    def __init__(self, emitter: QObject = None, interval: float = 0.1):
        super().__init__(daemon=True)
        self.emitter = emitter
        self.interval = max(0.001, float(interval))
        self.datalist: List[Any] = []
        self._stop_event = Event()
        self._lock = Lock()

    def run(self):
        while not self._stop_event.is_set():
            with self._lock:
                if self.datalist and self.emitter is not None:
                    try:
                        data_copy = list(self.datalist)
                        # 兼容不同信号名
                        if hasattr(self.emitter, "data_signal"):
                            self.emitter.data_signal.emit(data_copy)
                        elif hasattr(self.emitter, "pressure_ready"):
                            self.emitter.pressure_ready.emit(data_copy)
                        else:
                            # 如果 emitter 存在但没有已知信号，尝试调用通用 emit
                            try:
                                self.emitter.emit(data_copy)
                            except Exception:
                                pass
                    except Exception as e:
                        print("emit error:", e)
            time.sleep(self.interval)

    def stop(self):
        self._stop_event.set()

    def set_data(self, data: List[Any]):
        with self._lock:
            self.datalist = list(data)

    def append_point(self, point: Any):
        with self._lock:
            self.datalist.append(point)


if __name__ == "__main__":
    # 简单示例：主线程创建窗口并启动线程定期发送随机数据
    app = QApplication([])

    emitter = DataEmitter()
    widget = PicWidget()
    widget.show()

    thread = PicThread(emitter, interval=0.2)
    emitter.data_signal.connect(widget.update_plot)
    thread.start()

    # 使用 QTimer 周期性地向线程添加数据（模拟数据采集）
    def feed_data():
        with thread._lock:
            if len(thread.datalist) > 100:
                thread.datalist.pop(0)
            thread.datalist.append(random.random() * 10)

    timer = QTimer()
    timer.timeout.connect(feed_data)
    timer.start(150)

    stop_btn = QPushButton("Stop Thread", widget)
    stop_btn.clicked.connect(thread.stop)
    widget.layout().addWidget(stop_btn)

    def on_about_to_quit():
        thread.stop()
        thread.join(timeout=1.0)

    app.aboutToQuit.connect(on_about_to_quit)
    app.exec_()