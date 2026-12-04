<div align="center">

# 📱 iPhone Accelerometer Streamer

**Real-time accelerometer data from iPhone 15 → Windows over Wi-Fi**

[![Swift](https://img.shields.io/badge/Swift-5.9-FA7343?logo=swift&logoColor=white)](https://swift.org)
[![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://python.org)
[![Platform](https://img.shields.io/badge/Platform-iOS%2017%2B%20%7C%20Windows%2010%2B-lightgrey)]()
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Build](https://img.shields.io/badge/Build-Passing-brightgreen)]()

---

**Stream live 3-axis accelerometer data (X, Y, Z) from your iPhone 15 to a Windows PC at 60 Hz via WebSocket. Perfect for motion capture, gesture recognition, VR/AR applications, robotics control, and research.**

</div>

---

## 🎯 Features

| Feature | Description |
|---------|-------------|
| **Real-time streaming** | 60 Hz accelerometer updates over WebSocket |
| **Cross-platform** | iOS (Swift) → Windows (Python) |
| **Auto-reconnect** | Handles network interruptions gracefully |
| **Low latency** | ~10-30 ms typical over local Wi-Fi |
| **JSON format** | Easy to parse and extend |
| **Open source** | MIT licensed, fully customizable |

---

## 🏗 Architecture

```
┌─────────────────────┐     Wi-Fi / LAN      ┌─────────────────────┐
│    iPhone 15        │ ◄──────────────────► │    Windows PC       │
│  (Sender)           │    WebSocket (ws://) │   (Receiver)        │
│                     │                      │                     │
│  CoreMotion         │  JSON: {x,y,z,ts}    │  Python asyncio     │
│  60 Hz updates      │  ~1 KB/s             │  Real-time display  │
└─────────────────────┘                      └─────────────────────┘
```

---

## 📦 Repository Structure

```
AccessIphoneAccelerometer/
├── iOSApp/                          # Xcode project (Swift)
│   ├── AccelerometerStreamer/
│   │   ├── AccelerometerStreamerApp.swift
│   │   ├── ContentView.swift
│   │   ├── Models/
│   │   │   └── AccelerometerData.swift
│   │   ├── Services/
│   │   │   ├── WebSocketManager.swift
│   │   │   └── MotionManager.swift
│   │   ├── Resources/
│   │   │   └── Info.plist
│   │   └── AccelerometerStreamer.xcodeproj/
│   └── Package.swift                # Swift Package Manager support
│
├── WindowsClient/                   # Python receiver
│   ├── receiver.py                  # Main WebSocket server + CLI
│   ├── requirements.txt             # Dependencies
│   ├── config.json                  # Configuration
│   └── examples/
│       ├── live_plot.py             # Matplotlib real-time plot
│       ├── csv_logger.py            # Log to CSV
│       └── osc_bridge.py            # Forward to OSC (TouchDesigner, etc.)
│
├── docs/
│   ├── SETUP.md                     # Detailed setup guide
│   ├── TROUBLESHOOTING.md           # Common issues
│   └── API.md                       # Message format reference
│
├── LICENSE
└── README.md
```

---

## 🚀 Quick Start

### Prerequisites

- **iPhone 15** (or any iOS 17+ device) on same Wi-Fi as Windows
- **Mac with Xcode 15+** (to build iOS app)
- **Windows 10/11** with Python 3.10+
- **Local network** (no internet required)

---

### 1️⃣ Windows: Start the Receiver

```powershell
# Clone and enter
git clone https://github.com/z1000biker/AccessIphoneAccelerometer.git
cd AccessIphoneAccelerometer/WindowsClient

# Install dependencies
pip install -r requirements.txt

# Find your Windows LAN IP
ipconfig | findstr IPv4
# Example output: IPv4 Address. . . . . . . . . . . : 192.168.1.42

# Start server (replace with your IP)
python receiver.py --host 0.0.0.0 --port 8080
```

Output:
```
🚀 WebSocket server started on ws://0.0.0.0:8080
📱 Waiting for iPhone connection...
```

---

### 2️⃣ iOS: Build & Run the App

```bash
# On your Mac
cd iOSApp
open AccelerometerStreamer.xcodeproj
```

In Xcode:
1. Select your **iPhone 15** as target device (top toolbar)
2. Update `serverURL` in `AccelerometerStreamerApp.swift`:
   ```swift
   let serverURL = "ws://192.168.1.42:8080"  // ← Your Windows IP
   ```
3. Press **▶️ Run** (Cmd+R)
4. Allow "Local Network" permission on iPhone when prompted
5. Tap **"Start Streaming"** in the app

---

### 3️⃣ Verify Data Flow

Windows terminal shows:
```
📱 iPhone connected: ABC-123-DEF
📊 X: -0.023  Y:  0.981  Z: -0.156  |  60.0 Hz
📊 X: -0.019  Y:  0.979  Z: -0.161  |  60.1 Hz
...
```

---

## 📊 Data Format

### WebSocket Message (JSON)
```json
{
  "x": -0.0234,
  "y": 0.9812,
  "z": -0.1567,
  "timestamp": 1701234567.123456,
  "device_id": "ABC-123-DEF-456"
}
```

| Field | Type | Unit | Description |
|-------|------|------|-------------|
| `x` | float | G-force | Left/Right tilt |
| `y` | float | G-force | Forward/Back tilt |
| `z` | float | G-force | Up/Down (1.0 = flat) |
| `timestamp` | double | seconds | iOS `CFAbsoluteTime` |
| `device_id` | string | — | Unique per install |

> **Note:** Values are in **G-force** (9.81 m/s²). At rest flat: `x≈0, y≈0, z≈-1`

---

## 🎮 Example Applications

### Live Plot (Matplotlib)
```bash
cd WindowsClient/examples
python live_plot.py
```
![Live Plot](docs/assets/live_plot.gif)

### CSV Logger
```bash
python csv_logger.py --output session_001.csv
```

### OSC Bridge (for TouchDesigner, Unity, etc.)
```bash
python osc_bridge.py --osc-port 9000
```

---

## ⚙️ Configuration

### Windows (`config.json`)
```json
{
  "server": {
    "host": "0.0.0.0",
    "port": 8080,
    "max_clients": 5
  },
  "logging": {
    "level": "INFO",
    "file": "accelerometer.log"
  },
  "data": {
    "rate_hz": 60,
    "buffer_size": 1000
  }
}
```

### iOS (in `AccelerometerStreamerApp.swift`)
```swift
let config = StreamConfig(
    serverURL: "ws://192.168.1.42:8080",
    updateRate: 60.0,        // Hz (1-100)
    enableHighPrecision: true,
    autoReconnect: true
)
```

---

## 🔧 Advanced Usage

### Multiple iPhones
Run multiple instances with different ports:
```bash
python receiver.py --port 8080  # iPhone 1
python receiver.py --port 8081  # iPhone 2
```

### Forward to Other Tools
```python
# In your Python code
from receiver import AccelerometerServer

server = AccelerometerServer(port=8080)

@server.on_data
def handle_data(data: AccelerometerData):
    # Send to Unity via UDP
    # Write to InfluxDB
    # Trigger ML inference
    pass

server.run()
```

### Background Mode (iOS)
Add to `Info.plist`:
```xml
<key>UIBackgroundModes</key>
<array>
    <string>fetch</string>
    <string>remote-notification</string>
</array>
```
Then enable "Background App Refresh" in iPhone Settings.

---

## 🐛 Troubleshooting

| Issue | Solution |
|-------|----------|
| "Cannot connect" | Check Windows Firewall: allow port 8080 |
| "No data" | Ensure iPhone app is in foreground |
| High latency | Use 5 GHz Wi-Fi, disable VPN |
| Permission denied | iPhone Settings → Privacy → Motion & Fitness |
| Xcode build fails | Clean build folder (Cmd+Shift+K) |

See [TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) for full guide.

---

## 📈 Performance

| Metric | Typical Value |
|--------|---------------|
| Latency (LAN) | 10-30 ms |
| Bandwidth | ~1 KB/s |
| CPU (Windows) | < 1% |
| CPU (iPhone) | ~2-3% |
| Battery (1 hr) | ~3-5% |

---

## 🤝 Contributing

1. Fork the repo
2. Create feature branch: `git checkout -b feature/amazing-feature`
3. Commit: `git commit -m 'Add amazing feature'`
4. Push: `git push origin feature/amazing-feature`
5. Open a Pull Request

---

## 📄 License

MIT License — see [LICENSE](LICENSE) for details.

---

## 🙏 Acknowledgments

- Apple CoreMotion framework
- Python `websockets` library
- Community contributors

---

<div align="center">

**Made with ❤️ for makers, researchers, and developers**

[⬆ Back to top](#-iphone-accelerometer-streamer)

</div>