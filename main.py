# python
import importlib.util
import pickle
import os
import time
from datetime import datetime
from lzh_ui import Ui_Form
from PyQt5 import QtGui, QtWidgets, QtCore
from PyQt5.QtCore import QTimer
from PyQt5.QtGui import QImage, QPixmap
from Communication_thread import ComThread, PressureSignal
import serial
import serial.tools.list_ports
from PyQt5.QtWidgets import QMessageBox
import sys
from pic_thread import PicThread, PicWidget, DataEmitter
from contextlib import suppress

class Main_ui(QtWidgets.QWidget, Ui_Form):
    def __init__(self):
        super(Main_ui, self).__init__()
        self.com_thread = None
        self.pic_thread = None
        self.plot_emitter = None
        self.plot_widget = None
        self.log_file = None
        self.init_ui()

    def init_ui(self):
        self.setupUi(self)

        self.message_out_table = {}
        self.ser = serial.Serial()
        self.timer_send = QTimer(self)
        self.timer_send.timeout.connect(self.data_send)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.data_receive)

        self.pushButton_close.clicked.connect(self.close_the_gripper)
        self.pushButton_open.clicked.connect(self.open_the_gripper)
        self.pushButton_release.clicked.connect(self.release_the_gripper)
        self.pushButton_hold.clicked.connect(self.hold_the_gripper)

        self.pushButton_4.clicked.connect(self.start_loop)

        self.s1__box_1.clicked.connect(self.port_check)
        self.s1__box_2.currentTextChanged.connect(self.port_imf)
        self.open_button.clicked.connect(self.port_open)
        self.close_button.clicked.connect(self.port_close)

    def port_check(self):
        self.Com_Dict = {}
        port_list = list(serial.tools.list_ports.comports())
        self.s1__box_2.clear()
        for port in port_list:
            self.Com_Dict["%s" % port[0]] = "%s" % port[1]
            self.s1__box_2.addItem(port[0])
        if len(self.Com_Dict) == 0:
            self.state_label.setText(" 无串口")

    def port_imf(self):
        imf_s = self.s1__box_2.currentText()
        if imf_s != "":
            try:
                self.state_label.setText(self.Com_Dict[self.s1__box_2.currentText()])
            except:
                pass

    def port_open(self):
        self.ser.port = self.s1__box_2.currentText()
        self.ser.baudrate = int(self.s1__box_3.currentText())
        self.ser.bytesize = int(self.s1__box_4.currentText())
        self.ser.stopbits = int(self.s1__box_6.currentText())
        self.ser.parity = self.s1__box_5.currentText()
        try:
            self.ser.open()
        except:
            QMessageBox.critical(self, "Port Error", "此串口不能被打开！")
            return None

        # 创建并连接串口数据的信号（来自 Communication_thread）
        self.emitter = PressureSignal()
        self.emitter.pressure_ready.connect(self.on_pressure_received)

        # 启动串口通信线程
        self.com_thread = ComThread(self.ser, self.emitter)
        self.com_thread.start()
        self.timer.start(2)

        # 创建绘图相关（如果尚未创建）
        if self.plot_widget is None:
            self.plot_emitter = DataEmitter()
            self.plot_widget = PicWidget()
            self.plot_widget.show()
            self.plot_emitter.data_signal.connect(self.plot_widget.update_plot)

        # 启动绘图线程并传入 emitter（若已存在先停止旧线程）
        if self.pic_thread is not None:
            with suppress(Exception):
                self.pic_thread.stop()
        self.pic_thread = PicThread(self.plot_emitter, interval=0.2)
        self.pic_thread.start()

        if self.ser.isOpen():
            self.open_button.setEnabled(False)
            self.close_button.setEnabled(True)
            self.formGroupBox.setTitle("Port(On)")

        # 创建日志文件
        now = datetime.now()
        filename = now.strftime("Gripper_Log_%Y%m%d_%H%M%S.csv")
        self.log_file = open(filename, 'w', buffering=1)  # 行缓冲
        self.log_file.write("Timestamp,Pressure\n")

    def port_close(self):
        self.timer.stop()
        self.timer_send.stop()
        try:
            self.ser.close()
        except:
            pass
        self.open_button.setEnabled(True)
        self.close_button.setEnabled(False)
        self.formGroupBox.setTitle("Port(Off)")
        # 停止线程
        if self.com_thread is not None:
            with suppress(Exception):
                self.com_thread.running = False
                self.com_thread.join(timeout=0.5)
        if self.pic_thread is not None:
            with suppress(Exception):
                self.pic_thread.stop()
                self.pic_thread.join(timeout=0.5)
        # 关闭日志文件
        if self.log_file:
            with suppress(Exception):
                self.log_file.close()
                self.log_file = None

    def data_send(self):
        if self.ser.isOpen():
            input_s = self.s3__send_text.toPlainText()
            if input_s != "":
                if self.hex_send.isChecked():
                    input_s = input_s.strip()
                    send_list = []
                    while input_s != '':
                        try:
                            num = int(input_s[0:2], 16)
                        except ValueError:
                            QMessageBox.critical(self, 'wrong data', '请输入十六进制数据，以空格分开!')
                            return None
                        input_s = input_s[2:].strip()
                        send_list.append(num)
                    input_s = bytes(send_list)
                else:
                    input_s = (input_s + '\r\n').encode('utf-8')
                num = self.ser.write(input_s)
                # 更新发送计数
                try:
                    self.data_num_sended += num
                except AttributeError:
                    self.data_num_sended = num
                self.lineEdit_2.setText(str(self.data_num_sended))
        else:
            pass

    def data_receive(self):
        # 保留为未来扩展
        pass

    def close_the_gripper(self):
        if self.com_thread:
            self.com_thread.task_transmitting_flag = 0
            self.com_thread.running = True

    def open_the_gripper(self):
        if self.com_thread:
            self.com_thread.task_transmitting_flag = 1
            self.com_thread.running = True

    def release_the_gripper(self):
        if self.com_thread:
            self.com_thread.task_transmitting_flag = 2
            self.com_thread.running = True

    def hold_the_gripper(self):
        if self.com_thread:
            self.com_thread.task_transmitting_flag = 3
            self.com_thread.running = True

    def start_loop(self):
        interval1_ = self.textEdit_t1.toPlainText()
        interval2_ = self.textEdit_t2.toPlainText()
        interval3_ = self.textEdit_t3.toPlainText()
        total_loop_time = self.textEdit.toPlainText()
        try:
            self.com_thread.interval1 = float(interval1_)
            self.com_thread.interval2 = float(interval2_)
            self.com_thread.interval3 = float(interval3_)
            self.com_thread.total_loop_time = int(total_loop_time)
        except:
            QMessageBox.critical(self, 'wrong data', '请输入正确的时间参数!')
            return None

        self.com_thread.task_transmitting_flag = 4
        self.com_thread.running = True

    def stop_loop(self):
        if self.com_thread:
            self.com_thread.task_transmitting_flag = 5
            self.com_thread.running = True

    def on_pressure_received(self, value: float):
        now_time = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(now_time, "接受到了气压数据", value)
        try:
            self.lcdNumber.display(value)
        except Exception:
            print("Pressure:", value)
        # 写入 CSV
        if self.log_file:
            try:
                self.log_file.write(f"{now_time},{value}\n")
            except Exception:
                pass
        # 仅追加数值到绘图线程（避免字符串时间造成绘图失败）
        if self.pic_thread is not None:
            try:
                self.pic_thread.append_point(float(value))
            except Exception:
                # 退回兼容写法（尽量不要用）
                with suppress(Exception):
                    with getattr(self.pic_thread, "_lock", None) or dummy_noop_lock():
                        self.pic_thread.datalist.append(float(value))

    def closeEvent(self, event):
        # 确保所有后台线程停止并关闭日志
        try:
            if self.com_thread is not None:
                self.com_thread.running = False
                with suppress(Exception):
                    self.com_thread.join(timeout=0.5)
        except Exception:
            pass
        try:
            if self.pic_thread is not None:
                self.pic_thread.stop()
                with suppress(Exception):
                    self.pic_thread.join(timeout=0.5)
        except Exception:
            pass
        if self.log_file:
            with suppress(Exception):
                self.log_file.close()
                self.log_file = None
        event.accept()

# helper no-op lock context for fallback
class dummy_noop_lock:
    def __enter__(self): return None
    def __exit__(self, exc_type, exc, tb): return False

if __name__ == '__main__':
    app = QtWidgets.QApplication(sys.argv)
    myshow = Main_ui()
    myshow.show()
    sys.exit(app.exec_())
