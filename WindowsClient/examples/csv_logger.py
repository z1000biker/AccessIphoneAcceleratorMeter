#!/usr/bin/env python3
"""
Log accelerometer data to CSV file with timestamps.
"""

import argparse
import csv
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from receiver import AccelerometerServer, AccelerometerData, ClientInfo, ServerConfig


# ─── CSV Writer ─────────────────────────────────────────────────────────

class CSVLogger:
    def __init__(self, filepath: Path):
        self.filepath = filepath
        self.file = None
        self.writer = None
        self.count = 0
    
    def __enter__(self):
        self.file = open(self.filepath, 'w', newline='', encoding='utf-8')
        self.writer = csv.writer(self.file)
        self.writer.writerow([
            'timestamp_iso', 'timestamp_unix', 'device_id',
            'x', 'y', 'z', 'magnitude'
        ])
        print(f"📝 Logging to: {self.filepath}")
        return self
    
    def __exit__(self, *args):
        if self.file:
            self.file.close()
            print(f"✅ Logged {self.count} samples to {self.filepath}")
    
    def log(self, data: AccelerometerData, client: ClientInfo):
        self.writer.writerow([
            datetime.fromtimestamp(data.timestamp).isoformat(),
            f"{data.timestamp:.6f}",
            client.device_id,
            f"{data.x:.6f}",
            f"{data.y:.6f}",
            f"{data.z:.6f}",
            f"{data.magnitude():.6f}"
        ])
        self.count += 1
        if self.count % 1000 == 0:
            self.file.flush()


# ─── Main ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Log iPhone accelerometer to CSV")
    parser.add_argument('-o', '--output', default='accelerometer_log.csv', help='Output CSV file')
    parser.add_argument('--port', type=int, default=8080, help='WebSocket port')
    parser.add_argument('--host', default='0.0.0.0', help='Bind address')
    args = parser.parse_args()
    
    output_path = Path(args.output).resolve()
    
    config = ServerConfig(host=args.host, port=args.port, log_level="WARNING", log_file="")
    server = AccelerometerServer(config)
    
    logger = CSVLogger(output_path)
    
    def on_data(data: AccelerometerData, client: ClientInfo):
        logger.log(data, client)
    
    server.on_data(on_data)
    
    print(f"🚀 CSV Logger starting on ws://{args.host}:{args.port}")
    print(f"📁 Output: {output_path}")
    print("Press Ctrl+C to stop\n")
    
    try:
        with logger:
            server.run()
    except KeyboardInterrupt:
        print("\n🛑 Stopped")


if __name__ == "__main__":
    main()