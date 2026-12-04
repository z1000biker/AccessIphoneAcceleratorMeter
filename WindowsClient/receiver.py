#!/usr/bin/env python3
"""
iPhone Accelerometer WebSocket Receiver
Receives real-time accelerometer data from iOS app via WebSocket.

Usage:
    python receiver.py --host 0.0.0.0 --port 8080
    python receiver.py --config config.json
"""

import asyncio
import json
import logging
import signal
import sys
import time
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Callable, Optional, Set
import argparse

import websockets
from websockets.server import WebSocketServerProtocol

# ─── Data Models ────────────────────────────────────────────────────────

@dataclass
class AccelerometerData:
    """Single accelerometer reading from iPhone."""
    x: float
    y: float
    z: float
    timestamp: float
    device_id: str
    
    @classmethod
    def from_json(cls, data: dict) -> 'AccelerometerData':
        return cls(
            x=float(data['x']),
            y=float(data['y']),
            z=float(data['z']),
            timestamp=float(data['timestamp']),
            device_id=str(data.get('device_id', 'unknown'))
        )
    
    def magnitude(self) -> float:
        """Vector magnitude in G-force."""
        return (self.x**2 + self.y**2 + self.z**2)**0.5
    
    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ClientInfo:
    """Connected iPhone client info."""
    websocket: WebSocketServerProtocol
    device_id: str
    connected_at: float
    last_data_at: float
    sample_count: int = 0


# ─── Configuration ──────────────────────────────────────────────────────

@dataclass
class ServerConfig:
    host: str = "0.0.0.0"
    port: int = 8080
    max_clients: int = 5
    ping_interval: int = 20
    ping_timeout: int = 10
    log_level: str = "INFO"
    log_file: str = "accelerometer.log"
    expected_rate_hz: float = 60.0
    buffer_size: int = 1000
    client_timeout: float = 5.0
    show_fps: bool = True
    show_raw: bool = True
    precision: int = 4

    @classmethod
    def from_file(cls, path: str) -> 'ServerConfig':
        with open(path) as f:
            data = json.load(f)
        # Flatten nested config
        flat = {}
        for section, values in data.items():
            if isinstance(values, dict):
                flat.update(values)
            else:
                flat[section] = values
        return cls(**{k: v for k, v in flat.items() if k in cls.__annotations__})


# ─── Main Server ────────────────────────────────────────────────────────

class AccelerometerServer:
    """
    WebSocket server for receiving iPhone accelerometer data.
    
    Usage:
        server = AccelerometerServer(port=8080)
        
        @server.on_data
        def handle_data(data: AccelerometerData):
            print(f"X={data.x:.3f} Y={data.y:.3f} Z={data.z:.3f}")
        
        server.run()
    """
    
    def __init__(self, config: Optional[ServerConfig] = None, **kwargs):
        self.config = config or ServerConfig(**kwargs)
        self.clients: dict[str, ClientInfo] = {}
        self.data_callbacks: list[Callable[[AccelerometerData, ClientInfo], None]] = []
        self.connection_callbacks: list[Callable[[ClientInfo], None]] = []
        self.disconnection_callbacks: list[Callable[[ClientInfo], None]] = []
        self.running = False
        self.server: Optional[websockets.WebSocketServer] = None
        self._stats_task: Optional[asyncio.Task] = None
        self._cleanup_task: Optional[asyncio.Task] = None
        
        # Setup logging
        self._setup_logging()
        self.logger = logging.getLogger(__name__)
    
    def _setup_logging(self):
        logging.basicConfig(
            level=getattr(logging, self.config.log_level),
            format=self.config.log_file and "%(asctime)s | %(levelname)-8s | %(message)s" or "%(message)s",
            datefmt="%H:%M:%S",
            handlers=[
                logging.StreamHandler(sys.stdout),
                *([logging.FileHandler(self.config.log_file)] if self.config.log_file else [])
            ]
        )
    
    # ─── Callback Registration ─────────────────────────────────────────
    
    def on_data(self, callback: Callable[[AccelerometerData, ClientInfo], None]):
        """Register callback for incoming accelerometer data."""
        self.data_callbacks.append(callback)
        return callback
    
    def on_connect(self, callback: Callable[[ClientInfo], None]):
        """Register callback for new client connection."""
        self.connection_callbacks.append(callback)
        return callback
    
    def on_disconnect(self, callback: Callable[[ClientInfo], None]):
        """Register callback for client disconnection."""
        self.disconnection_callbacks.append(callback)
        return callback
    
    # ─── Core Handlers ─────────────────────────────────────────────────
    
    async def handle_client(self, websocket: WebSocketServerProtocol):
        """Handle a single iPhone client connection."""
        client_id = f"{websocket.remote_address[0]}:{websocket.remote_address[1]}"
        client_info = ClientInfo(
            websocket=websocket,
            device_id="unknown",
            connected_at=time.time(),
            last_data_at=time.time()
        )
        
        self.clients[client_id] = client_info
        self.logger.info(f"📱 Client connected: {client_id}")
        
        # Fire connection callbacks
        for cb in self.connection_callbacks:
            try:
                cb(client_info)
            except Exception as e:
                self.logger.error(f"Connection callback error: {e}")
        
        try:
            async for message in websocket:
                await self._process_message(message, client_info)
        except websockets.exceptions.ConnectionClosed:
            pass
        except Exception as e:
            self.logger.error(f"Client {client_id} error: {e}")
        finally:
            await self._disconnect_client(client_id)
    
    async def _process_message(self, message: str | bytes, client_info: ClientInfo):
        """Parse and handle incoming WebSocket message."""
        try:
            if isinstance(message, bytes):
                message = message.decode('utf-8')
            
            data_dict = json.loads(message)
            accel_data = AccelerometerData.from_json(data_dict)
            
            # Update client info
            client_info.device_id = accel_data.device_id
            client_info.last_data_at = time.time()
            client_info.sample_count += 1
            
            # Fire data callbacks
            for cb in self.data_callbacks:
                try:
                    cb(accel_data, client_info)
                except Exception as e:
                    self.logger.error(f"Data callback error: {e}")
                    
        except json.JSONDecodeError:
            self.logger.warning(f"Invalid JSON from {client_info.device_id}")
        except KeyError as e:
            self.logger.warning(f"Missing field in data: {e}")
        except Exception as e:
            self.logger.error(f"Message processing error: {e}")
    
    async def _disconnect_client(self, client_id: str):
        """Clean up client connection."""
        client_info = self.clients.pop(client_id, None)
        if client_info:
            self.logger.info(f"📱 Client disconnected: {client_id} (device: {client_info.device_id}, samples: {client_info.sample_count})")
            for cb in self.disconnection_callbacks:
                try:
                    cb(client_info)
                except Exception as e:
                    self.logger.error(f"Disconnect callback error: {e}")
    
    # ─── Background Tasks ──────────────────────────────────────────────
    
    async def _stats_loop(self):
        """Periodic statistics logging."""
        last_time = time.time()
        last_samples = {cid: c.sample_count for cid, c in self.clients.items()}
        
        while self.running:
            await asyncio.sleep(2.0)
            now = time.time()
            dt = now - last_time
            
            for client_id, client in self.clients.items():
                samples = client.sample_count - last_samples.get(client_id, 0)
                rate = samples / dt if dt > 0 else 0
                
                if self.config.show_fps:
                    mag = "N/A"
                    # We'd need last data for magnitude - simplified here
                    self.logger.info(
                        f"📊 {client.device_id[:8]} | "
                        f"Rate: {rate:.1f} Hz | "
                        f"Total: {client.sample_count} | "
                        f"Connected: {now - client.connected_at:.0f}s"
                    )
            
            last_time = now
            last_samples = {cid: c.sample_count for cid, c in self.clients.items()}
    
    async def _cleanup_loop(self):
        """Remove stale clients."""
        while self.running:
            await asyncio.sleep(5.0)
            now = time.time()
            stale = [
                cid for cid, c in self.clients.items()
                if now - c.last_data_at > self.config.client_timeout
            ]
            for cid in stale:
                self.logger.warning(f"⚠️ Client timeout: {cid}")
                await self._disconnect_client(cid)
    
    # ─── Public API ────────────────────────────────────────────────────
    
    def run(self):
        """Start the server (blocking)."""
        self.running = True
        
        # Setup signal handlers
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        def signal_handler():
            self.logger.info("🛑 Shutdown signal received")
            self.running = False
        
        for sig in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(sig, signal_handler)
            except NotImplementedError:
                pass  # Windows
        
        async def main():
            self.logger.info(f"🚀 Server starting on ws://{self.config.host}:{self.config.port}")
            
            self.server = await websockets.serve(
                self.handle_client,
                self.config.host,
                self.config.port,
                ping_interval=self.config.ping_interval,
                ping_timeout=self.config.ping_timeout,
                max_size=2**16,
            )
            
            self._stats_task = asyncio.create_task(self._stats_loop())
            self._cleanup_task = asyncio.create_task(self._cleanup_loop())
            
            self.logger.info("✅ Server ready. Waiting for iPhone connections...")
            
            # Wait for shutdown
            while self.running:
                await asyncio.sleep(0.5)
            
            # Cleanup
            self.logger.info("🧹 Shutting down...")
            self.server.close()
            await self.server.wait_closed()
            
            for task in [self._stats_task, self._cleanup_task]:
                if task:
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
        
        try:
            loop.run_until_complete(main())
        finally:
            loop.close()
            self.logger.info("👋 Server stopped")
    
    async def broadcast(self, message: dict):
        """Send message to all connected clients."""
        if not self.clients:
            return
        data = json.dumps(message)
        await asyncio.gather(*[
            c.websocket.send(data) 
            for c in self.clients.values()
        ], return_exceptions=True)


# ─── Built-in Callbacks ────────────────────────────────────────────────

def default_data_callback(data: AccelerometerData, client: ClientInfo):
    """Default console output for accelerometer data."""
    mag = data.magnitude()
    print(
        f"📊 {client.device_id[:12]:12} | "
        f"X: {data.x:>+7.4f}  "
        f"Y: {data.y:>+7.4f}  "
        f"Z: {data.z:>+7.4f}  "
        f"|  Mag: {mag:.4f}G"
    )


def default_connect_callback(client: ClientInfo):
    print(f"✅ iPhone connected: {client.device_id} ({client.websocket.remote_address[0]})")


def default_disconnect_callback(client: ClientInfo):
    print(f"❌ iPhone disconnected: {client.device_id}")


# ─── CLI Entry Point ───────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="iPhone Accelerometer WebSocket Receiver",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python receiver.py                          # Default: 0.0.0.0:8080
  python receiver.py --port 8081              # Custom port
  python receiver.py --config config.json     # Load from config file
  python receiver.py --host 192.168.1.50      # Bind to specific IP
        """
    )
    parser.add_argument('--host', default='0.0.0.0', help='Bind address')
    parser.add_argument('--port', type=int, default=8080, help='Port number')
    parser.add_argument('--config', help='Path to config.json')
    parser.add_argument('--log-level', default='INFO', choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'])
    parser.add_argument('--no-log-file', action='store_true', help='Disable file logging')
    parser.add_argument('--quiet', action='store_true', help='Suppress console output')
    
    args = parser.parse_args()
    
    # Load config
    if args.config:
        config = ServerConfig.from_file(args.config)
        config.host = args.host
        config.port = args.port
        config.log_level = args.log_level
        if args.no_log_file:
            config.log_file = ""
    else:
        config = ServerConfig(
            host=args.host,
            port=args.port,
            log_level=args.log_level,
            log_file="" if args.no_log_file else "accelerometer.log"
        )
    
    if args.quiet:
        config.log_file = ""
        logging.getLogger().handlers = [logging.NullHandler()]
    
    # Create and run server
    server = AccelerometerServer(config)
    server.on_data(default_data_callback)
    server.on_connect(default_connect_callback)
    server.on_disconnect(default_disconnect_callback)
    
    try:
        server.run()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()