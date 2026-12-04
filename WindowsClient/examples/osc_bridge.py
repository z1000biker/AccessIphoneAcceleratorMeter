#!/usr/bin/env python3
"""
Forward accelerometer data via OSC (Open Sound Control).
Compatible with TouchDesigner, Unity (via OSC), Max/MSP, Pure Data, etc.
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from pythonosc import udp_client
from receiver import AccelerometerServer, AccelerometerData, ClientInfo, ServerConfig


# ─── OSC Sender ─────────────────────────────────────────────────────────

class OSCBridge:
    def __init__(self, osc_ip: str, osc_port: int, prefix: str = "/accel"):
        self.client = udp_client.SimpleUDPClient(osc_ip, osc_port)
        self.prefix = prefix.rstrip('/')
        print(f"📡 OSC Bridge: {osc_ip}:{osc_port} (prefix: {self.prefix})")
    
    def send(self, data: AccelerometerData, client: ClientInfo):
        device = client.device_id.replace('-', '_')[:16]
        
        # Individual axes
        self.client.send_message(f"{self.prefix}/{device}/x", data.x)
        self.client.send_message(f"{self.prefix}/{device}/y", data.y)
        self.client.send_message(f"{self.prefix}/{device}/z", data.z)
        
        # Magnitude
        self.client.send_message(f"{self.prefix}/{device}/mag", data.magnitude())
        
        # Combined vector
        self.client.send_message(f"{self.prefix}/{device}/xyz", [data.x, data.y, data.z])
        
        # Timestamp
        self.client.send_message(f"{self.prefix}/{device}/ts", data.timestamp)


# ─── Main ───────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Forward accelerometer to OSC")
    parser.add_argument('--osc-ip', default='127.0.0.1', help='OSC destination IP')
    parser.add_argument('--osc-port', type=int, default=9000, help='OSC destination port')
    parser.add_argument('--prefix', default='/accel', help='OSC address prefix')
    parser.add_argument('--ws-port', type=int, default=8080, help='WebSocket server port')
    parser.add_argument('--ws-host', default='0.0.0.0', help='WebSocket bind address')
    args = parser.parse_args()
    
    bridge = OSCBridge(args.osc_ip, args.osc_port, args.prefix)
    
    config = ServerConfig(host=args.ws_host, port=args.ws_port, log_level="WARNING", log_file="")
    server = AccelerometerServer(config)
    
    def on_data(data: AccelerometerData, client: ClientInfo):
        bridge.send(data, client)
    
    server.on_data(on_data)
    
    print(f"🚀 OSC Bridge starting on ws://{args.ws_host}:{args.ws_port}")
    print(f"📡 Forwarding to {args.osc_ip}:{args.osc_port}")
    print("Press Ctrl+C to stop\n")
    
    try:
        server.run()
    except KeyboardInterrupt:
        print("\n🛑 Stopped")


if __name__ == "__main__":
    main()