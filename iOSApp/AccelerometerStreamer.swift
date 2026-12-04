import Foundation
import CoreMotion
import Network

// MARK: - Accelerometer Data Model
struct AccelerometerData: Codable {
    let x: Double
    let y: Double
    let z: Double
    let timestamp: TimeInterval
    let deviceId: String
    
    enum CodingKeys: String, CodingKey {
        case x, y, z, timestamp
        case deviceId = "device_id"
    }
}

// MARK: - WebSocket Manager
class WebSocketManager: ObservableObject {
    private var webSocketTask: URLSessionWebSocketTask?
    private let urlSession = URLSession(configuration: .default)
    private let serverURL: URL
    private let deviceId = UIDevice.current.identifierForVendor?.uuidString ?? "unknown"
    private var reconnectTimer: Timer?
    private let reconnectInterval: TimeInterval = 5.0
    private var isConnecting = false
    
    @Published var connectionState: ConnectionState = .disconnected
    @Published var lastError: String?
    
    enum ConnectionState {
        case disconnected
        case connecting
        case connected
        case failed(Error)
    }
    
    init(serverURL: String) {
        guard let url = URL(string: serverURL) else {
            fatalError("Invalid server URL: \(serverURL)")
        }
        self.serverURL = url
    }
    
    func connect() {
        guard !isConnecting else { return }
        isConnecting = true
        connectionState = .connecting
        
        webSocketTask = urlSession.webSocketTask(with: serverURL)
        webSocketTask?.resume()
        receiveMessage()
        
        // Check connection after a short delay
        DispatchQueue.main.asyncAfter(deadline: .now() + 2.0) { [weak self] in
            self?.isConnecting = false
            if self?.webSocketTask?.state == .running {
                self?.connectionState = .connected
                print("✅ WebSocket connected to \(self?.serverURL.absoluteString ?? "")")
            } else {
                self?.connectionState = .failed(NSError(domain: "WebSocket", code: -1, userInfo: [NSLocalizedDescriptionKey: "Connection failed"]))
                self?.scheduleReconnect()
            }
        }
    }
    
    func disconnect() {
        reconnectTimer?.invalidate()
        reconnectTimer = nil
        webSocketTask?.cancel(with: .goingAway, reason: nil)
        webSocketTask = nil
        connectionState = .disconnected
        print("🔌 WebSocket disconnected")
    }
    
    private func scheduleReconnect() {
        reconnectTimer?.invalidate()
        reconnectTimer = Timer.scheduledTimer(withTimeInterval: reconnectInterval, repeats: false) { [weak self] _ in
            self?.connect()
        }
    }
    
    private func receiveMessage() {
        webSocketTask?.receive { [weak self] result in
            switch result {
            case .success(let message):
                // Handle incoming messages if needed (e.g., commands from server)
                self?.handleMessage(message)
                self?.receiveMessage()
            case .failure(let error):
                print("❌ WebSocket receive error: \(error)")
                self?.connectionState = .failed(error)
                self?.scheduleReconnect()
            }
        }
    }
    
    private func handleMessage(_ message: URLSessionWebSocketTask.Message) {
        switch message {
        case .string(let text):
            print("📨 Received: \(text)")
            // Handle commands from server if needed
        case .data(let data):
            print("📨 Received data: \(data.count) bytes")
        @unknown default:
            break
        }
    }
    
    func sendAccelerometerData(_ data: AccelerometerData) {
        guard webSocketTask?.state == .running else { return }
        
        do {
            let jsonData = try JSONEncoder().encode(data)
            let jsonString = String(data: jsonData, encoding: .utf8) ?? ""
            let message = URLSessionWebSocketTask.Message.string(jsonString)
            
            webSocketTask?.send(message) { error in
                if let error = error {
                    print("❌ Send error: \(error)")
                }
            }
        } catch {
            print("❌ Encoding error: \(error)")
        }
    }
}

// MARK: - Motion Manager
class MotionManager: ObservableObject {
    private let motionManager = CMMotionManager()
    private let updateInterval: TimeInterval = 1.0 / 60.0 // 60 Hz
    private weak var webSocketManager: WebSocketManager?
    
    @Published var currentAcceleration: CMAcceleration?
    @Published var isUpdating = false
    
    init(webSocketManager: WebSocketManager) {
        self.webSocketManager = webSocketManager
    }
    
    func startUpdates() {
        guard motionManager.isAccelerometerAvailable else {
            print("❌ Accelerometer not available")
            return
        }
        
        motionManager.accelerometerUpdateInterval = updateInterval
        motionManager.startAccelerometerUpdates(to: .main) { [weak self] data, error in
            guard let self = self, let data = data else {
                if let error = error {
                    print("❌ Accelerometer error: \(error)")
                }
                return
            }
            
            self.currentAcceleration = data.acceleration
            
            let accelData = AccelerometerData(
                x: data.acceleration.x,
                y: data.acceleration.y,
                z: data.acceleration.z,
                timestamp: data.timestamp,
                deviceId: UIDevice.current.identifierForVendor?.uuidString ?? "unknown"
            )
            
            self.webSocketManager?.sendAccelerometerData(accelData)
        }
        
        isUpdating = true
        print("🚀 Accelerometer updates started at \(1.0/updateInterval) Hz")
    }
    
    func stopUpdates() {
        motionManager.stopAccelerometerUpdates()
        isUpdating = false
        print("🛑 Accelerometer updates stopped")
    }
}

// MARK: - Main App Delegate / Entry Point
class AccelerometerStreamerApp: ObservableObject {
    let webSocketManager: WebSocketManager
    let motionManager: MotionManager
    
    init(serverURL: String = "ws://192.168.1.100:8080") {
        self.webSocketManager = WebSocketManager(serverURL: serverURL)
        self.motionManager = MotionManager(webSocketManager: webSocketManager)
    }
    
    func start() {
        webSocketManager.connect()
        
        // Start motion updates when connected
        Timer.scheduledTimer(withTimeInterval: 1.0, repeats: true) { [weak self] timer in
            guard let self = self else { timer.invalidate(); return }
            
            switch self.webSocketManager.connectionState {
            case .connected:
                if !self.motionManager.isUpdating {
                    self.motionManager.startUpdates()
                }
                timer.invalidate()
            case .failed:
                self.motionManager.stopUpdates()
            default:
                break
            }
        }
    }
    
    func stop() {
        motionManager.stopUpdates()
        webSocketManager.disconnect()
    }
}

// MARK: - SwiftUI View (if using SwiftUI)
/*
import SwiftUI

struct ContentView: View {
    @StateObject var app = AccelerometerStreamerApp(serverURL: "ws://YOUR_WINDOWS_IP:8080")
    
    var body: some View {
        VStack(spacing: 20) {
            Image(systemName: "iphone.gen3.radiowaves.left.and.right")
                .font(.system(size: 60))
                .foregroundColor(.blue)
            
            Text("iPhone Accelerometer Streamer")
                .font(.title)
                .bold()
            
            VStack(spacing: 10) {
                ConnectionStatusView(state: app.webSocketManager.connectionState)
                
                if let accel = app.motionManager.currentAcceleration {
                    AccelerationView(acceleration: accel)
                }
            }
            .padding()
            .background(Color(.systemGray6))
            .cornerRadius(16)
            
            Button(action: {
                if app.webSocketManager.connectionState == .connected {
                    app.stop()
                } else {
                    app.start()
                }
            }) {
                Text(app.webSocketManager.connectionState == .connected ? "Stop Streaming" : "Start Streaming")
                    .frame(maxWidth: .infinity)
                    .padding()
                    .background(app.webSocketManager.connectionState == .connected ? Color.red : Color.green)
                    .foregroundColor(.white)
                    .cornerRadius(12)
            }
            .padding(.horizontal)
        }
        .padding()
        .onAppear { app.start() }
        .onDisappear { app.stop() }
    }
}

struct ConnectionStatusView: View {
    let state: WebSocketManager.ConnectionState
    
    var body: some View {
        HStack {
            Circle()
                .fill(statusColor)
                .frame(width: 12, height: 12)
            Text(statusText)
                .foregroundColor(.secondary)
        }
    }
    
    var statusColor: Color {
        switch state {
        case .connected: return .green
        case .connecting: return .orange
        case .disconnected: return .gray
        case .failed: return .red
        }
    }
    
    var statusText: String {
        switch state {
        case .connected: return "Connected - Streaming"
        case .connecting: return "Connecting..."
        case .disconnected: return "Disconnected"
        case .failed(let error): return "Failed: \(error.localizedDescription)"
        }
    }
}

struct AccelerationView: View {
    let acceleration: CMAcceleration
    
    var body: some View {
        VStack(spacing: 8) {
            Text("Acceleration (G-force)")
                .font(.caption)
                .foregroundColor(.secondary)
            
            HStack(spacing: 20) {
                AxisView(label: "X", value: acceleration.x, color: .red)
                AxisView(label: "Y", value: acceleration.y, color: .green)
                AxisView(label: "Z", value: acceleration.z, color: .blue)
            }
        }
    }
}

struct AxisView: View {
    let label: String
    let value: Double
    let color: Color
    
    var body: some View {
        VStack {
            Text(label)
                .font(.caption)
                .foregroundColor(color)
            Text(String(format: "%.3f", value))
                .font(.system(.title3, design: .monospaced))
                .foregroundColor(color)
        }
    }
}
*/

// MARK: - Command Line Tool Entry Point
// For running as a CLI tool on iOS (via Xcode) or for testing

import ArgumentParser

struct AccelerometerStreamerCLI: ParsableCommand {
    static var configuration = CommandConfiguration(
        abstract: "Stream iPhone accelerometer data to a WebSocket server"
    )
    
    @Option(name: .shortAndLong, help: "WebSocket server URL (e.g., ws://192.168.1.100:8080)")
    var server: String = "ws://192.168.1.100:8080"
    
    @Option(name: .shortAndLong, help: "Update rate in Hz (max 100)")
    var rate: Double = 60.0
    
    func run() throws {
        print("📱 iPhone Accelerometer Streamer")
        print("🔗 Server: \(server)")
        print("⚡ Rate: \(rate) Hz")
        print("")
        
        let app = AccelerometerStreamerApp(serverURL: server)
        app.motionManager.motionManager.accelerometerUpdateInterval = 1.0 / min(max(rate, 1), 100)
        
        app.start()
        
        // Keep the program running
        RunLoop.main.run()
    }
}

// Uncomment to run as CLI:
// AccelerometerStreamerCLI.main()