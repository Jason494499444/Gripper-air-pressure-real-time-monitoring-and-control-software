# python
# 文件：Communication_thread.py 中的 ComThread 类（完整实现）
from threading import Thread, Event, RLock
import threading
import time
import struct
import serial
# python
# 文件：Communication_thread.py 中的 PressureSignal 类
from PyQt5.QtCore import QObject, pyqtSignal


class PressureSignal(QObject):
    pressure_ready = pyqtSignal(float)


class ComThread(Thread):
    def __init__(self, serial_port: serial.Serial, signal_emitter: PressureSignal = None):
        super().__init__(daemon=True)
        self.serial_port = serial_port
        self.signal_emitter = signal_emitter

        self.running = False  # 外部触发执行任务时设为 True
        self.task_transmitting_flag = -1  # 任务类型标志

        self.interval1 = 0
        self.interval2 = 0
        self.interval3 = 0
        self.total_loop_time = 0
        self.loop_time = 0
        self.loop_thread = None

        # 消息（按实际协议保持）
        self.message_out_release_byte = bytes.fromhex('010F0000000201011F57')
        self.message_out_hold_byte = bytes.fromhex('010F0000000201025F56')
        self.message_out_close_byte = bytes.fromhex('010F000000020100DE97')  # 正压
        self.message_out_open_byte = bytes.fromhex('010F0000000201039E96')  # 负压
        self.message_pressure_get_byte = bytes.fromhex('020300000002C438')

        self.Message_out_table = {}

        # 控制与资源保护
        self._stop_event = Event()
        self._serial_lock = RLock()  # 使用 RLock 允许重入

        # 设置合理默认超时
        try:
            # 适当增加写超时，防止硬件忙
            if getattr(self.serial_port, 'write_timeout', None) is None:
                self.serial_port.write_timeout = 1.0
            if getattr(self.serial_port, 'timeout', None) is None:
                self.serial_port.timeout = 1.0
        except Exception:
            pass

    def run(self):
        while not self._stop_event.is_set():
            # 如果有外部任务优先处理
            if self.running:
                flag = self.task_transmitting_flag
                try:
                    if flag == 0:
                        self.close_the_gripper()
                    elif flag == 1:
                        self.open_the_gripper()
                    elif flag == 2:
                        self.release_the_gripper()
                    elif flag == 3:
                        self.hold_the_gripper()
                    elif flag == 4:
                        if self.loop_thread is None or not self.loop_thread.is_alive():
                            self.loop_time = 0
                            self.loop_thread = threading.Thread(target=self.loop_task_, daemon=True)
                            self.loop_thread.start()
                    elif flag == 5:
                        self.stop()
                except Exception as e:
                    print("task error:", e)
                finally:
                    self.running = False
                    self.task_transmitting_flag = -1

                time.sleep(0.02)
                continue

            # 周期采样压力
            try:
                # 只有当 loop 任务没在疯狂占用时，才去读压力，或者依靠锁来排队
                pressure = self.get_pressure()
                if pressure is not None and self.signal_emitter is not None:
                    try:
                        self.signal_emitter.pressure_ready.emit(pressure)
                    except Exception:
                        pass
            except Exception:
                pass

            # 采样间隙：如果 loop 任务正在运行，适当增加这个延时，把总线让给控制指令
            time.sleep(0.2)

    def _safe_write(self, data: bytes) -> bool:
        """加锁写串口，并在写之前清空输入缓冲区，防止读到脏数据。"""
        with self._serial_lock:
            try:
                if not getattr(self.serial_port, 'isOpen', lambda: False)():
                    return False

                # 【关键修改1】写之前清空输入缓冲区
                # 这样能保证接下来读到的数据一定是针对这条指令的回复，而不是上一次残留的
                self.serial_port.reset_input_buffer()

                self.serial_port.write(data)
                self.serial_port.flush()
                return True
            except serial.SerialTimeoutException:
                print("Serial write timeout")
                return False
            except Exception as e:
                print("Serial write error:", e)
                return False

    def _read_exact(self, size: int, timeout: float = None) -> bytes:
        """循环读取直到得到指定长度或超时。"""
        buf = bytearray()
        start = time.time()
        # 【关键修改2】默认超时时间增加到 0.8s，给硬件更多反应时间
        if timeout is None:
            timeout = 0.8

        while len(buf) < size:
            # 检查总耗时
            if (time.time() - start) > timeout:
                break

            try:
                with self._serial_lock:
                    avail = getattr(self.serial_port, "in_waiting", 0)
                    if avail > 0:
                        to_read = min(size - len(buf), avail)
                        chunk = self.serial_port.read(to_read)
                        if chunk:
                            buf.extend(chunk)
                    else:
                        # 没数据时短暂 sleep 让出 CPU，不要死循环空转
                        time.sleep(0.01)
            except Exception:
                time.sleep(0.01)

        return bytes(buf)

    def get_pressure(self):
        """发送读取压力命令并解析返回。"""
        with self._serial_lock:
            if not self._safe_write(self.message_pressure_get_byte):
                return None
            # 压力读取通常很快，0.6s 足够
            resp = self._read_exact(9, timeout=0.6)
            self.Message_out_table['pressure_read'] = resp

            if len(resp) < 7:
                # 如果偶尔读不到，不要打印错误，直接返回 None 忽略这次采样
                return None

            try:
                if resp[1] != 0x03 or resp[2] != 4:
                    return None
                payload = resp[3:7]
                pressure_kpa = struct.unpack('>f', payload)[0]
                return pressure_kpa
            except Exception:
                return None

    def close_the_gripper(self):
        with self._serial_lock:
            # 尝试最多重试一次，防止偶尔丢包
            for _ in range(2):
                if self._safe_write(self.message_out_close_byte):
                    # 控制指令可能动作较慢，给 1.0s 超时
                    resp = self._read_exact(8, timeout=1.0)
                    if len(resp) == 8:
                        self.Message_out_table['close'] = resp
                        print("close resp:", resp)
                        return  # 成功则退出
                time.sleep(0.1)  # 失败稍微等一下重试
            print("close resp: timeout or error")

    def open_the_gripper(self):
        with self._serial_lock:
            for _ in range(2):
                if self._safe_write(self.message_out_open_byte):
                    resp = self._read_exact(8, timeout=1.0)
                    if len(resp) == 8:
                        self.Message_out_table['open'] = resp
                        print("open resp:", resp)
                        return
                time.sleep(0.1)
            print("open resp: timeout or error")

    def release_the_gripper(self):
        with self._serial_lock:
            for _ in range(2):
                if self._safe_write(self.message_out_release_byte):
                    resp = self._read_exact(8, timeout=1.0)
                    if len(resp) == 8:
                        self.Message_out_table['release'] = resp
                        print("release resp:", resp)
                        return
                time.sleep(0.1)
            print("release resp: timeout or error")

    def hold_the_gripper(self):
        with self._serial_lock:
            for _ in range(2):
                if self._safe_write(self.message_out_hold_byte):
                    resp = self._read_exact(8, timeout=1.0)
                    if len(resp) == 8:
                        self.Message_out_table['hold'] = resp
                        print("hold resp:", resp)
                        return
                time.sleep(0.1)
            print("hold resp: timeout or error")

    def loop_task_(self):
        """循环任务。"""
        try:
            while self.loop_time < self.total_loop_time and not self._stop_event.is_set():
                self.close_the_gripper()
                if self._stop_event.is_set(): break
                time.sleep(self.interval1)
                if self._stop_event.is_set(): break

                self.open_the_gripper()
                if self._stop_event.is_set(): break
                time.sleep(self.interval2)
                if self._stop_event.is_set(): break

                time.sleep(0.02)

                self.release_the_gripper()
                if self._stop_event.is_set(): break
                time.sleep(self.interval3)

                self.loop_time += 1
        finally:
            self.loop_thread = None

    def stop(self):
        self.running = False
        self.task_transmitting_flag = -1
        self._stop_event.set()
        try:
            if self.loop_thread is not None and self.loop_thread.is_alive():
                self.loop_thread.join(timeout=1.0)
        except Exception:
            pass
        return