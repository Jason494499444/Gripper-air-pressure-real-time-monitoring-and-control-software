# Gripper Air Pressure Real-Time Monitoring and Control Software

> 夹爪气压实时监控与控制软件

A PyQt5-based desktop application for real-time monitoring and control of pneumatic grippers via serial communication (Modbus RTU protocol).

## Features

- **Real-time Pressure Monitoring** — Live pressure data displayed on LCD panel and plotted in real-time
- **Gripper Control** — Send commands via serial port:
  - Close (正压 / Positive Pressure)
  - Open (负压 / Negative Pressure)
  - Release (释放)
  - Hold (停止)
- **Loop Test Mode** — Configurable cyclic operation with adjustable timing intervals (t1, t2, t3) and loop count
- **Real-time Plotting** — Pressure trend visualization using matplotlib
- **Data Logging** — Automatic CSV logging of pressure data with timestamps
- **Serial Configuration** — Flexible serial port settings (baud rate, data bits, parity, stop bits, slave ID)

## System Architecture

```
┌─────────────────────────────────────────┐
│              GripperScope GUI            │
│  ┌──────────┐  ┌──────────────────────┐ │
│  │ Serial    │  │  Pressure Display    │ │
│  │ Settings  │  │  (LCD + Plot)        │ │
│  ├──────────┤  ├──────────────────────┤ │
│  │ Control   │  │  Loop Configuration  │ │
│  │ Buttons   │  │  (t1, t2, t3, N)    │ │
│  └──────────┘  └──────────────────────┘ │
├─────────────────────────────────────────┤
│  Communication_thread.py                │
│  (Modbus RTU over Serial)               │
├─────────────────────────────────────────┤
│  pic_thread.py                          │
│  (Real-time Plotting Backend)           │
└─────────────────────────────────────────┘
```

## Requirements

- Python 3.7+
- PyQt5
- pyserial
- numpy
- matplotlib

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/Gripper-air-pressure-real-time-monitoring-and-control-software.git
cd Gripper-air-pressure-real-time-monitoring-and-control-software

# Install dependencies
pip install -r requirements.txt
```

## Usage

```bash
python main.py
```

1. Click **Detect** to scan available serial ports
2. Select the target serial port and configure parameters
3. Click **Port open** to connect
4. Use the control buttons to operate the gripper:
   - **正压 (Close)** — Apply positive pressure to close gripper
   - **负压 (Open)** — Apply negative pressure to open gripper
   - **释放 (Release)** — Release the gripper
   - **停止 (Hold)** — Stop/Hold the gripper
5. For loop testing, set t1, t2, t3 intervals and loop count, then click **启动 (Start)**

## Communication Protocol

The software communicates with the gripper using **Modbus RTU** over RS-232/RS-485 serial interface:

| Command    | Hex Payload                  |
|------------|------------------------------|
| Close      | `01 0F 00 00 00 02 01 00 DE 97` |
| Open       | `01 0F 00 00 00 02 01 03 9E 96` |
| Release    | `01 0F 00 00 00 02 01 01 1F 57` |
| Hold       | `01 0F 00 00 00 02 01 02 5F 56` |
| Read Press | `02 03 00 00 00 02 C4 38`        |

Pressure data is returned as 4-byte big-endian float (kPa).

## Project Structure

```
Gripper-air-pressure-real-time-monitoring-and-control-software/
├── main.py                    # Main application entry point
├── lzh_ui.py                  # Auto-generated UI layout
├── lzh_ui.ui                  # Qt Designer UI file
├── Communication_thread.py    # Serial communication & Modbus protocol
├── pic_thread.py              # Real-time plotting backend
├── 1.ico                      # Application icon
├── requirements.txt           # Python dependencies
├── LICENSE                    # MIT License
└── README.md
```

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
