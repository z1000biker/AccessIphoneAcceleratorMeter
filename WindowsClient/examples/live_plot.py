#!/usr/bin/env python3
"""
Real-time accelerometer data visualization using Matplotlib.
Shows live updating plots for X, Y, Z axes and magnitude.
"""

import asyncio
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import matplotlib
matplotlib.use('TkAgg')  # or 'Qt5Agg'
import matplotlib.pyplot as plt
import matplotlib.animation as animation
import numpy as np

from receiver import AccelerometerServer, AccelerometerData, ClientInfo, ServerConfig


# ─── Configuration ──────────────────────────────────────────────────────

MAX_POINTS = 300  # ~5 seconds at 60 Hz
UPDATE_INTERVAL_MS = 50  # GUI update rate


# ─── Data Buffers ───────────────────────────────────────────────────────

class DataBuffer:
    def __init__(self, maxlen: int = MAX_POINTS):
        self.maxlen = maxlen
        self.timestamps = deque(maxlen=maxlen)
        self.x = deque(maxlen=maxlen)
        self.y = deque(maxlen=maxlen)
        self.z = deque(maxlen=maxlen)
        self.mag = deque(maxlen=maxlen)
        self.start_time = None
    
    def add(self, data: AccelerometerData):
        if self.start_time is None:
            self.start_time = data.timestamp
        t = data.timestamp - self.start_time
        self.timestamps.append(t)
        self.x.append(data.x)
        self.y.append(data.y)
        self.z.append(data.z)
        self.mag.append(data.magnitude())
    
    def get_arrays(self):
        return (
            np.array(self.timestamps),
            np.array(self.x),
            np.array(self.y),
            np.array(self.z),
            np.array(self.mag)
        )


buffers: dict[str, DataBuffer] = {}


# ─── Plot Setup ─────────────────────────────────────────────────────────

fig, axes = plt.subplots(4, 1, figsize=(10, 10), sharex=True)
fig.suptitle('iPhone Accelerometer - Live Stream', fontsize=14, fontweight='bold')
plt.subplots_adjust(hspace=0.3, top=0.93, bottom=0.08, right=0.95)

colors = {'x': '#e74c3c', 'y': '#2ecc71', 'z': '#3498db', 'mag': '#9b59b6'}
labels = {'x': 'X (Left/Right)', 'y': 'Y (Forward/Back)', 'z': 'Z (Up/Down)', 'mag': 'Magnitude'}

lines = {}
for i, (key, ax) in enumerate(zip(['x', 'y', 'z', 'mag'], axes)):
    line, = ax.plot([], [], color=colors[key], linewidth=0.8, label=labels[key])
    lines[key] = line
    ax.set_ylabel('G-force', fontsize=10)
    ax.legend(loc='upper right', fontsize=9)
    ax.grid(True, alpha=0.3)
    ax.set_ylim(-1.5, 1.5) if key != 'mag' else ax.set_ylim(0, 2)

axes[-1].set_xlabel('Time (seconds)', fontsize=10)


# ─── Animation Update ───────────────────────────────────────────────────

def update_plot(frame):
    for device_id, buffer in buffers.items():
        t, x, y, z, mag = buffer.get_arrays()
        if len(t) < 2:
            continue
        
        lines['x'].set_data(t, x)
        lines['y'].set_data(t, y)
        lines['z'].set_data(t, z)
        lines['mag'].set_data(t, mag)
        
        # Auto-scale X axis
        for ax in axes:
            ax.set_xlim(max(0, t[-1] - 5), t[-1] + 0.5)
        
        # Auto-scale Y axis (with padding)
        for key, ax in zip(['x', 'y', 'z', 'mag'], axes):
            data = {'x': x, 'y': y, 'z': z, 'mag': mag}[key]
            if len(data) > 0:
                margin = (data.max() - data.min()) * 0.1 + 0.1
                ax.set_ylim(data.min() - margin, data.max() + margin)
    
    return list(lines.values())


# ─── Server Callbacks ───────────────────────────────────────────────────

def on_data(data: AccelerometerData, client: ClientInfo):
    if client.device_id not in buffers:
        buffers[client.device_id] = DataBuffer()
    buffers[client.device_id].add(data)


def on_connect(client: ClientInfo):
    print(f"📱 Plot: New device connected: {client.device_id}")


def on_disconnect(client: ClientInfo):
    print(f"📱 Plot: Device disconnected: {client.device_id}")
    if client.device_id in buffers:
        del buffers[client.device_id]


# ─── Main ───────────────────────────────────────────────────────────────

async def run_server():
    config = ServerConfig(port=8080, log_level="WARNING", log_file="")
    server = AccelerometerServer(config)
    server.on_data(on_data)
    server.on_connect(on_connect)
    server.on_disconnect(on_disconnect)
    
    # Run server in background
    server_task = asyncio.create_task(asyncio.to_thread(server.run))
    
    # Start matplotlib animation
    ani = animation.FuncAnimation(fig, update_plot, interval=UPDATE_INTERVAL_MS, blit=True, cache_frame_data=False)
    
    try:
        plt.show()
    finally:
        server.running = False
        await server_task


if __name__ == "__main__":
    print("📈 Starting live plot... Close window to stop.")
    asyncio.run(run_server())