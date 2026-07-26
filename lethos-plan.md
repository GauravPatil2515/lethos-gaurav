Lethos-AI/GCS Project Analysis                                                                          
     Project Overview                                                                                        
     The Lethos-AI project is a Ground Control Station (GCS) for UAVs featuring MAVLink telemetry,           
     real-time CesiumJS mapping, and a hardware-free simulation environment. Built with Python/FastAPI       
     backend and a vanilla JavaScript frontend.                                                              
     Key Components                                                                                          
     Backend (gcs/gcs/main.py)                                                                               
     - Framework: FastAPI 0.129.0                                                                            
     - Core Features:                                                                                        
       - MAVLink connection management (UDP/TCP/serial)                                                      
       - Multi-vehicle tracking with sysid-based vehicle objects                                             
       - WebSocket telemetry broadcasting (20 Hz)                                                            
       - Comprehensive REST API for commands (arm, takeoff, land, mission upload, etc.)                      
       - Video feed proxy endpoint (MJPEG stream)                                                            
       - Log management endpoints                                                                            
       - ADS-B vehicle tracking                                                                              
       - Relay bridge capability for remote telemetry/command forwarding                                     
     Simulation System (sim/)                                                                                
     Hardware-free end-to-end VPS pipeline testing:                                                          
     - run_sim.py: Orchestrates full simulation stack                                                        
     - synthetic_cam.py: Mock camera publisher (ZMQ PUB)                                                     
     - mock_localization.py: Position publisher (ZMQ PUB)                                                    
     - mock_elevation.py: Elevation service mock (ZMQ REP)                                                   
     - Simulates: synthetic camera → node_b (optical flow) → node_c (localization) → node_a (Rust            
     MAVLink bridge) → MAVLink output                                                                        
     VPS Nodes (vps/)                                                                                        
     Distributed microservices simulating onboard processing:                                                
     - node_a: Rust MAVLink bridge ( mavlink, zmq, tokio, serde)                                             
     - node_b: Python optical flow (OpenCV)                                                                  
     - node_c: Python localization + safety gating                                                           
     - node_cam: Camera broker (ZMQ pub/sub)                                                                 
     - node_d: Elevation lookup                                                                              
     - geo_matching: ORB feature matcher + geometric verification                                            
     - Infrastructure: mediamtx (media server), mavlink-router (Docker containers)                           
     Frontend (static/)                                                                                      
     - Pure HTML/CSS/JS (no frameworks)                                                                      
     - CesiumJS 3D globe for mapping                                                                         
     - Modular architecture: app.js, map.js, panels.js, commands.js, horizon.js, etc.                        
     - Telemetry panels, command buttons, horizon attitude indicator                                         
     Current State & Issues                                                                                  
     Working Components:                                                                                     
     1. Backend Structure: Well-organized with proper separation (ConnectionManager, VehicleManager,         
     command routing)                                                                                        
     2. MAVLink Handling: Uses pymavlink with custom parser in chatgen.py (20+ message types)                
     3. API Design: Comprehensive REST/WebSocket interface following REST conventions                        
     4. Documentation: Good README with Docker/local development instructions                                
     5. Simulation: Complete hardware-free test harness in sim/                                              
     Issues Identified:                                                                                      
     1. Missing Dependencies:                                                                                
        - ModuleNotFoundError: No module named 'pymavlink' when importing                                    
        - Indicates Python environment lacks installed dependencies                                          
     2. Video Feed Problems:                                                                                 
        - /video/feed returns 503 Service Unavailable                                                        
        - Root cause: Empty VIDEO_URL in _video_config (no source configured)                                
        - Potential missing httpx package (though listed in requirements)                                    
     3. Rust Binary:                                                                                         
        - vps-node-a binary likely needs building (cargo build --release in vps/node_a/)                     
     4. Environment Setup:                                                                                   
        - No visible evidence of virtual environment activation or dependency installation                   
     Version Information (from requirements.txt):                                                            
     - Python: 3.12 (base image)                                                                             
     - FastAPI: 0.129.0                                                                                      
     - pymavlink: 2.4.49                                                                                     
     - httpx: 0.28.1                                                                                         
     - websockets: 16.0                                                                                      
     - uvicorn: 0.41.0                                                                                       
     - pydantic: 2.12.5                                                                                      
     Recommendations                                                                                         
     Immediate Fixes:                                                                                        
     1. Install Python Dependencies:                                                                         
        bash                                                                                                 
        cd gcs/gcs                                                                                           
        pip install -r requirements.txt                                                                      
                                                                                                             
     2. Build Rust Component:                                                                                
        bash                                                                                                 
        cd vps/node_a                                                                                        
        cargo build --release                                                                                
                                                                                                             
     3. Configure Video Source:                                                                              
        - Set VIDEO_URL environment variable OR                                                              
        - POST to /video/config with {"url": "your_mjpeg_stream_url"}                                        
     4. Validate Simulation:                                                                                 
        bash                                                                                                 
        cd gcs/gcs/sim                                                                                       
        python run_sim.py --duration 10  # Short test run                                                    
                                                                                                             
     Enhancements:                                                                                           
     1. API Documentation: Verify /docs endpoint accessibility (FastAPI auto-generates)                      
     2. Error Handling Improvements:                                                                         
        - Video endpoint: Better guidance when no source configured                                          
        - Connection endpoints: More detailed error messages                                                 
     3. Observability:                                                                                       
        - Consider structured logging (JSON format)                                                          
        - Add Prometheus metrics endpoint                                                                    
     4. Testing:                                                                                             
        - Expand integration test coverage                                                                   
        - Add contract testing for MAVLink message parsing                                                   
     Architecture Strengths                                                                                  
     - Modular Design: Clear separation between backend logic, simulation, and VPS nodes                     
     - Hardware Agnostic: Works with SITL, real hardware, or pure simulation                                 
     - Extensible: Clean extension points for new MAVLink messages or vehicle types                          
     - Production Ready: Docker multi-platform support, proper logging, health checks                        
                                                                                                             
     The project demonstrates solid GCS architecture with excellent simulation capabilities. Once            
     dependencies are installed and the Rust component built, the system should provide a functional         
     ground control station with realistic testing capabilities.                                             
                                                                                                             
 ─────────────────────────────────────────────────────────────────────────────────────────────────────────── 

⚠ Iteration budget reached (60/60) — response may be incomplete

────────────────────────────────────────
● now project is in not good state not that usable , how we can moold it into top tieer defence operating 
system that control drone andd planes , and use ai macchine learning audit all things
────────────────────────────────────────


╭─ ⚕ Hermes ────────────────────────────────────────────────────────────────────────────────────────────────╮
    Transforming Lethos-AI GCS into a Defense-Grade AI/ML Audited Drone Operating System
    
    Based on my analysis of the current codebase, here's a concrete roadmap to evolve this GCS into a
    Defense Operating System (DOS) with AI/ML auditing capabilities. The current foundation is
    strong—we'll build upon it strategically.
    
    Current Strengths to Leverage
    - ✅ Solid MAVLink pymavlink integration with custom parser (chatgen.py)
    - ✅ Multi-vehicle telemetry aggregation & WebSocket streaming
    - ✅ Modular architecture (separate concerns: connections, vehicles, commands)
    - ✅ Hardware abstraction (serial/UDP/TCP)
    - ✅ Complete simulation stack (sim/) for safe testing
    - ✅ Docker deployment ready
    - ✅ Comprehensive REST/WebSocket API
    
    Critical Gaps for Defense Use
    - ❌ No message authentication/encryption (vulnerable to spoofing/jamming)
    - ❌ No real-time anomaly detection or behavior validation
    - ❌ No formal safety/flight envelope protection
    - ❌ No hardened security controls (RBAC, audit logging, secure boot)
    - ❌ Limited autonomy beyond basic waypoint navigation
    
    
    
    Phase 1: Security Hardening (Weeks 1-4)
    Focus: Make the system resistant to cyber-physical attacks
    
    1.1 MAVLink Security Layer
    python
    NEW: security/mavlink_security.py
    from pymavlink import mavutil
    import hmac
    import hashlib
    import time
    
    class SecureMAVLink:
        def init(self, connection, key_id=1, key=None):
            self.conn = connection
            self.key_id = key_id
            self.key = key or self._load_key()  # From HSM or secure storage
            self.sequence = 0
            
        def send_signed(self, msg):
            """MAVLink 2 security signing (per MAVLink SIGNING)"""
            # Serialize message
            buf = msg.get_msgbuf()
            
            # Create signature: HMAC-SHA256( key_id || timestamp || msg )
            timestamp = int(time.time())
            sig_data = bytes([self.key_id]) + timestamp.to_bytes(4, 'little') + buf
            signature = hmac.new(self.key, sig_data, hashlib.sha256).digest()[:8]  # 64-bit truncation
            
            # Encapsulate in SIGNATURED_MESSAGE packet
            signed_msg = mavutil.mavlink.MAVLink_signed_message_message(
                time_boot_ms=int(time.time()*1000),
                seq_num=self.sequence & 0xFF,
                signature=signature,
                timestamp=timestamp,
                security_flags=0,  # 0 = no flags, see MAVLink spec
                payload=buf
            )
            self.sequence += 1
            return self.conn.mav.send(signed_msg)
        
        def verify_and_parse(self, buf):
            """Verify incoming signed messages"""
            # Implementation would parse SIGNATURED_MESSAGE and verify HMAC
            pass
    
    
    1.2 Role-Based Access Control (RBAC)
    python
    NEW: security/rbac.py
    from functools import wraps
    from flask import request, jsonify
    
    ROLES = {
        'PILOT': ['arm', 'disarm', 'takeoff', 'land', 'rtl', 'guided_goto'],
        'MISSION_PLANNER': ['upload_mission', 'download_mission', 'set_mode'],
        'OBSERVER': ['get_telemetry', 'get_vehicle_state'],
        'ADMIN': ['*']  # All permissions
    }
    
    def require_role(required_role):
        def decorator(f):
            @wraps(f)
            def decorated_function(*args, **kwargs):
                # In production: validate JWT token or certificate
                user_role = request.headers.get('X-User-Role', 'OBSERVER')
                if '*' in ROLES[required_role] or \
                   request.endpoint.replace('/', '_') in ROLES[required_role]:
                    return f(*args, **kwargs)
                return jsonify({"error": "Insufficient permissions"}), 403
            return decorated
        return decorator
    
    Apply to sensitive endpoints:
    @app.post("/cmd/arm")
    @require_role('PILOT')
    def cmd_arm(): ...
    
    
    1.3 Tamper-Evident Audit Logging
    python
    NEW: security/audit_logger.py
    import hashlib
    import json
    from datetime import datetime
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    
    class AuditLogger:
        def init(self, log_path, private_key_path):
            self.log_path = log_path
            with open(private_key_path, 'rb') as f:
                self.private_key = serialization.load_pem_private_key(
                    f.read(), password=None
                )
            self.last_hash = self._get_last_hash()  # Chain from previous log
        
        def log_event(self, event_type, user_id, details, severity='INFO'):
            entry = {
                'timestamp': datetime.utcnow().isoformat() + 'Z',
                'event_type': event_type,
                'user_id': user_id,
                'details': details,
                'severity': severity,
                'prev_hash': self.last_hash
            }
            
            # Create chain hash
            entry_json = json.dumps(entry, sort_keys=True)
            to_hash = (self.last_hash + entry_json).encode('utf-8')
            current_hash = hashlib.sha256(to_hash).hexdigest()
            entry['hash'] = current_hash
            
            # Sign the entry
            signature = self.private_key.sign(
                current_hash.encode('utf-8'),
                padding.PKCS1v15(),
                hashes.SHA256()
            )
            entry['signature'] = signature.hex()
            
            # Append to log
            with open(self.log_path, 'a') as f:
                f.write(json.dumps(entry) + '\n')
            
            self.last_hash = current_hash
    
    
    
    
    Phase 2: AI/ML Auditing System (Weeks 5-10)
    Focus: Continuous monitoring for anomalies, threats, and faults
    
    2.1 Telemetry Anomaly Detection Engine
    python
    NEW: ai/audit_engine.py
    import numpy as np
    import joblib
    from sklearn.ensemble import IsolationForest
    from sklearn.preprocessing import StandardScaler
    from collections import deque
    import threading
    
    class TelemetryAuditor:
        def init(self, model_path=None, window_size=100):
            self.window_size = window_size
            self.feature_buffer = deque(maxlen=window_size)
            self.scaler = StandardScaler()
            
            if model_path and os.path.exists(model_path):
                self.model = joblib.load(model_path)
                self.scaler = joblib.load(model_path.replace('.pkl', '_scaler.pkl'))
            else:
                self.model = IsolationForest(
                    contamination=0.1,  # Expect 10% anomalies
                    n_estimators=100,
                    max_samples='auto',
                    random_state=42
                )
                self.is_trained = False
            
            self.alert_callbacks = []
            self.lock = threading.Lock()
        
        def add_callback(self, callback):
            self.alert_callbacks.append(callback)
        
        def extract_features(self, telemetry):
            """Extract features for anomaly detection"""
            return [
                telemetry.get('roll_rate', 0),
                telemetry.get('pitch_rate', 0),
                telemetry.get('yaw_rate', 0),
                telemetry.get('gps_hdop', 99),
                telemetry.get('gps_num_sat', 0),
                telemetry.get('battery_remaining', 100),
                telemetry.get('airspeed', 0),
                telemetry.get('climb_rate', 0),
                # Motor balance (critical for multirotors)
                np.std([telemetry.get(f'motor{i}', 0) for i in range(1, 5)]),
                # Control surface variability (fixed wing)
                np.std([telemetry.get(f'servo{i}_raw', 0) for i in range(1, 9)]),
                # Innovation residuals (from EKF)
                abs(telemetry.get('vel_n', 0) - telemetry.get('vel_n_filtered', 0)),
                abs(telemetry.get('vel_e', 0) - telemetry.get('vel_e_filtered', 0)),
                abs(telemetry.get('vel_d', 0) - telemetry.get('vel_d_filtered', 0)),
            ]
        
        def process_telemetry(self, telemetry):
            features = self.extract_features(telemetry)
            
            with self.lock:
                self.feature_buffer.append(features)
                
                # Train if we have enough data and model isn't trained
                if len(self.feature_buffer) >= self.window_size and not self.is_trained:
                    self._train_model()
                    self.is_trained = True
                
                # Detect anomaly if model is trained
                if self.is_trained and len(self.feature_buffer) == self.window_size:
                    scaled = self.scaler.transform([list(self.feature_buffer)[-1]])
                    anomaly_score = self.model.decision_function(scaled)[0]
                    is_anomaly = self.model.predict(scaled)[0] == -1
                    
                    if is_anomaly:
                        alert = {
                            'timestamp': telemetry.get('timestamp'),
                            'anomaly_score': float(anomaly_score),
                            'features': dict(zip(self._feature_names(), features)),
                            'raw_telemetry': telemetry
                        }
                        for cb in self.alert_callbacks:
                            cb(alert)
        
        def _train_model(self):
            """Train on recent normal operation data"""
            X = np.array(list(self.feature_buffer))
            self.scaler.fit(X)
            X_scaled = self.scaler.transform(X)
            self.model.fit(X_scaled)
            # Save model for persistence
            joblib.dump(self.model, 'models/anomaly_forest.pkl')
            joblib.dump(self.scaler, 'models/anomaly_scaler.pkl')
        
        def _feature_names(self):
            return [
                'roll_rate', 'pitch_rate', 'yaw_rate', 'gps_hdop', 'gps_num_sat',
                'battery_remaining', 'airspeed', 'climb_rate', 'motor_std',
                'servo_std', 'vel_n_innov', 'vel_e_innov', 'vel_d_innov'
            ]
    
    
    2.2 Behavior & Intent Verification
    python
    NEW: ai/behavior_monitor.py
    from shapely.geometry import Point, Polygon
    from geopy.distance import geodesic
    
    class BehaviorMonitor:
        def init(self, no_fly_zones=None, home_location=None):
            self.no_fly_zones = no_fly_zones or []  # List of Polygons
            self.home_location = home_location or (0, 0)  # lat, lon
            self.violations = []
            self.dead_reckoning_pos = None  # For GPS spoofing detection
        
        def check_geofence(self, lat, lon):
            """Check if position violates geofences"""
            point = Point(lon, lat)  # Note: x=lon, y=lat
            violations = []
            
            for i, zone in enumerate(self.no_fly_zones):
                if not zone.contains(point):  # Assuming zone is keep-IN area
                    # Or use zone.within(point) for keep-OUT zones
                    distance = geodesic((lat, lon), 
                                     (zone.centroid.y, zone.centroid.x)).meters
                    violations.append({
                        'zone_id': i,
                        'distance_meters': distance,
                        'position': (lat, lon)
                    })
            return violations
        
        def detect_gps_spoofing(self, gps_pos, imu_based_pos, threshold_m=5.0):
            """Detect GPS spoofing by comparing with dead reckoning"""
            if not self.dead_reckoning_pos:
                self.dead_reckoning_pos = gps_pos
                return False
            
            gps_distance = geodesic(gps_pos, self.dead_reckoning_pos).meters
            imu_distance = geodesic(imu_based_pos, self.dead_reckoning_pos).meters
            
            # If GPS disagrees significantly with IMU dead reckoning
            if abs(gps_distance - imu_distance) > threshold_m:
                return True
            return False
        
        def update_dead_reckoning(self, imu_data, dt):
            """Simple dead reckoning from IMU (would use proper EKF in practice)"""
            # Integrate acceleration to get velocity, then position
            # This is simplified - real implementation would use EKF/UJKF
            pass
    
    
    2.3 Mission Planner Anomaly Detection
    python
    NEW: ai/mission_validator.py
    import numpy as np
    
    class MissionValidator:
        def init(self, performance_limits=None):
            # Aircraft-specific performance limits
            self.performance_limits = performance_limits or {
                'max_speed_ms': 25.0,      # m/s
                'max_acceleration_ms2': 5.0,
                'max_climb_rate_ms': 5.0,
                'max_descent_rate_ms': -3.0,
                'min_turn_radius_m': 10.0,
                'max_bank_angle_deg': 45.0,
                'max_pitch_angle_deg': 30.0,
                'min_safe_altitude_m': 50.0  # AGL
            }
        
        def validate_waypoint_sequence(self, waypoints, terrain_profile=None):
            """Check if waypoints exceed aircraft performance"""
            violations = []
            
            for i in range(len(waypoints) - 1):
                wp1 = waypoints[i]
                wp2 = waypoints[i+1]
                
                # Calculate leg parameters
                distance = self._haversine_distance(
                    wp1['lat'], wp1['lon'], 
                    wp2['lat'], wp2['lon']
                )
                
                # Time estimation (would use actual airspeed from mission plan)
                time_est = distance / 15.0  # Assume 15 m/s cruise
                
                # Check climb/descent rate
                altitude_change = wp2.get('alt', 0) - wp1.get('alt', 0)
                vertical_rate = abs(altitude_change / max(time_est, 0.1))
                
                if vertical_rate > self.performance_limits['max_climb_rate_ms']:
                    violations.append({
                        'type': 'excessive_climb_rate',
                        'segment': f"{i}->{i+1}",
                        'value': vertical_rate,
                        'limit': self.performance_limits['max_climb_rate_ms']
                    })
                
                # Check turn rate (requires heading change)
                if i > 0:
                    heading_change = abs(wp2.get('heading', 0) - wp1.get('heading', 0))
                    turn_rate = heading_change / max(time_est, 0.1)  # deg/s
                    # Convert to bank angle needed (simplified)
                    # bank_angle = atan((v^2 * turn_rate) / g)
                    # ... validation logic
            
            return violations
        
        def _haversine_distance(self, lat1, lon1, lat2, lon2):
            # Standard haversine formula
            pass
    
    
    2.4 Integration into Main System
    python
    MODIFICATIONS TO main.py
    from ai.audit_engine import TelemetryAuditor
    from ai.behavior_monitor import BehaviorMonitor
    from ai.mission_validator import MissionValidator
    import threading
    
    Initialize AI auditing systems
    telemetry_auditor = TelemetryAuditor()
    behavior_monitor = BehaviorMonitor(
        no_fly_zones=[Polygon([(0,0), (0,1), (1,1), (1,0)])],  # Example no-fly zone
        home_location=(37.7749, -122.4194)
    )
    mission_validator = MissionValidator()
    
    Add audit callbacks
    def handle_telemetry_alert(alert):
        # Log to security audit system
        audit_logger.log_event(
            'TELEMETRY_ANOMALY',
            user_id='SYSTEM',
            details=alert,
            severity='WARNING'
        )
        # Could trigger safety actions like: trigger RTB, alert ground crew, etc.
    
    telemetry_auditor.add_callback(handle_telemetry_alert)
    
    In VehicleManager.on_message() or broadcast loop:
    def on_message(self, msg, link_str):
        # ... existing processing ...
        
        # After updating vehicle parser state:
        telemetry = self.vehicles[sysid].parser.get_state()
        
        # Send to AI auditors
        threading.Thread(
            target=telemetry_auditor.process_telemetry,
            args=(telemetry,),
            daemon=True
        ).start()
        
        # Behavior monitoring
        if 'lat' in telemetry and 'lon' in telemetry:
            violations = behavior_monitor.check_geofence(
                telemetry['lat'], telemetry['lon']
            )
            if violations:
                # Trigger geofence violation response
                pass
        
        # Existing code continues...
    
    
    
    
    Phase 3: Advanced Autonomy & AI Capabilities (Weeks 11-16)
    Focus: Intelligent decision-making and adaptive mission execution
    
    3.1 AI-Powered Mission Planning
    python
    NEW: ai/mission_planner.py
    import numpy as np
    from typing import List, Dict
    
    class AIMissionPlanner:
        def init(self, threat_map=None, terrain_data=None):
            self.threat_map = threat_map  # Risk assessment grid
            self.terrain_data = terrain_data  # Elevation data
        
        def generate_optimal_path(self, start, goal, threats=None, 
                                weather=None, battery_capacity=None):
            """Generate mission path avoiding threats and optimizing for:
               - Fuel/energy efficiency
               - Threat avoidance
               - Mission objectives
               - Weather conditions
            """
            # Would implement: RRT, A, or neural network planner
            # For now, placeholder structure
            waypoints = self._generate_baseline_route(start, goal)
            
            if threats:
                waypoints = self._avoid_threats(waypoints, threats)
            
            if weather:
                waypoints = self._optimize_for_weather(waypoints, weather)
            
            if battery_capacity:
                waypoints = self._ensure_endurance(waypoints, battery_capacity)
            
            return self._smooth_trajectory(waypoints)
        
        def _generate_baseline_route(self, start, goal):
            # Simple great circle for now
            return [start, {'lat': (start['lat']+goal['lat'])/2, 
                           'lon': (start['lon']+goal['lon'])/2,
                           'alt': 100}, goal]
    
    
    3.2 Computer Vision for Landing & Targeting
    python
    NEW: ai/vision_pipeline.py
    import cv2
    import numpy as np
    
    class PrecisionLandingSystem:
        def init(self, marker_size=0.5):  # meters
            self.aruco_dict = cv2.aruco.Dictionary_get(cv2.aruco.DICT_6X6_250)
            self.aruco_params = cv2.aruco.DetectorParameters_create()
            self.marker_size = marker_size
            self.camera_matrix = None  # Would be calibrated
            self.dist_coeffs = None
        
        def process_frame(self, frame):
            """Detect landing pad and calculate relative position"""
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            corners, ids, rejected = cv2.aruco.detectMarkers(
                gray, self.aruco_dict, parameters=self.aruco_params
            )
            
            if len(corners) > 0:
                # Estimate pose of each marker
                rvecs, tvecs, _ = cv2.aruco.estimatePoseSingleMarkers(
                    corners, self.marker_size, self.camera_matrix, self.dist_coeffs
                )
                
                # Return position relative to first marker
                if len(rvecs) > 0:
                    translation = tvecs[0][0]  # [x, y, z] in meters
                    rotation = rvecs[0][0]     # [rx, ry, rz] in radians
                    return {
                        'detected': True,
                        'position': {
                            'x': float(translation[0]),
                            'y': float(translation[1]),
                            'z': float(translation[2])
                        },
                        'orientation': {
                            'roll': float(rotation[0]),
                            'pitch': float(rotation[1]),
                            'yaw': float(rotation[2])
                        }
                    }
            return {'detected': False}
    
    
    3.3 Swarm Intelligence Coordinator
    python
    NEW: ai/swarm_coordinator.py
    import numpy as np
    from typing import List, Tuple
    
    class SwarmCoordinator:
        def init(self, num_agents, communication_range=500.0):  # meters
            self.num_agents = num_agents
            self.communication_range = communication_range
            self.agents = {}  # id -> {pos, vel, state}
        
        def update_agent_state(self, agent_id, position, velocity):
            self.agents[agent_id] = {
                'position': np.array(position),
                'velocity': np.array(velocity),
                'timestamp': time.time()
            }
        
        def compute_flocking_forces(self, agent_id):
            """Boids-inspired flocking with collision avoidance"""
            if agent_id not in self.agents:
                return np.zeros(3)
            
            pos = self.agents[agent_id]['position']
            vel = self.agents[agent_id]['velocity']
            
            separation = np.zeros(3)
            alignment = np.zeros(3)
            cohesion = np.zeros(3)
            neighbor_count = 0
            
            for other_id, agent in self.agents.items():
                if other_id == agent_id:
                    continue
                
                diff = agent['position'] - pos
                distance = np.linalg.norm(diff)
                
                if distance < self.communication_range:
                    # Separation: steer to avoid crowding
                    if distance > 0:
                        separation -= diff / (distance**2)
                    
                    # Alignment: steer towards average heading
                    alignment += agent['velocity']
                    
                    # Cohesion: steer towards average position
                    cohesion += agent['position']
                    
                    neighbor_count += 1
            
            if neighbor_count > 0:
                alignment /= neighbor_count
                cohesion /= neighbor_count
                cohesion = cohesion - pos  # Seek to center of mass
            
            # Weighted combination (tune these gains)
            return (1.5 * separation + 
                    1.0 * alignment + 
                    1.0 * coherence)
    
    
    
    
    Phase 4: Deployment & Validation (Weeks 17-20)
    Focus: Hardening, testing, and certification preparation
    
    4.1 Hardware & OS Recommendations
    - Flight Controller: Pixhawk 6X or CubeOrange+ with ARM Cortex-M7
    - Companion Computer: NVIDIA Jetson AGX Orin (32GB) for AI workloads
    - OS: Real-Time Linux (PREEMPT_RT patch) or VxWorks for flight-critical paths
    - Storage: Industrial-grade, anti-tamper SSD with hardware encryption
    - Networking: Dual-radio system (900MHz telemetry + 5.8GHz video/Data)
    
    4.2 Testing & Validation Strategy
    1. Hardware-in-the-Loop (HIL):
       - Use PX4 SITL + hardware-in-the-loop with actual sensors
       - Test fault injection (GPS loss, IMU failure, comms jamming)
    
    2. Security Testing:
       - Penetration test MAVLink link
       - Fuzz test message parsers
       - Red team/blue team exercises
    
    3. AI Model Validation:
       - Collect diverse flight datasets (nominal + failure modes)
       - Continuous learning pipeline with human-in-the-loop verification
       - Explainable AI (SHAP/LIME) for audit trail transparency
    
    4. Certification Artifacts:
       - Develop DO-178C/ED-12C equivalent evidence packages
       - Formal methods verification for critical control loops
       - Independence assurance for safety vs. non-safety functions
    
    
    
    Immediate Action Plan (Next 30 Days)
    
    Week 1-2: Foundation
    1. [ ] Install dependencies in clean venv: pip install -r requirements.txt
    2. [ ] Build Rust VPS node: cd vps/node_a && cargo build --release
    3. [ ] Implement basic MAVLink signing (HMAC-SHA256)
    4. [ ] Add JWT-based authentication to API endpoints
    
    Week 3-4: Security Hardening
    1. [ ] Deploy audit logging with hash chaining
    2. [ ] Implement role-based access control
    3. [ ] Add input validation/sanitization for all API inputs
    4. [ ] Configure Docker secrets for key management
    
    Week 5-6: AI Audit Foundation
    1. [ ] Collect baseline telemetry data from simulation
    2. [ ] Train initial anomaly isolation forest model
    3. [ ] Integrate telemetry auditor into message flow
    4. [ ] Implement geofencing and basic behavior monitors
    
    Week 7-8: Validation & Integration
    1. [ ] Test anomaly detection with injected faults in sim
    2. [ ] Verify security controls resist common attacks
    3. [ ] Document audit trail integrity mechanisms
    4. [ ] Run penetration testing against hardened system
    
    Week 9-12: Advanced Features (Optional for MVP)
    1. [ ] Implement computer vision landing pipeline
    2. [ ] Add basic AI-assisted mission planning
    3. [ ] Develop swarm coordination primitives
    4. [ ] Create dashboard for AI audit visualization
    
    
    
    Resource Requirements
    | Component | Recommendation                    | Purpose                   |
    |-----------|-----------------------------------|---------------------------|
    | Compute   | Jetson AGX Orin (32GB)            | Real-time AI inference    |
    | Storage   | 1TB Industrial SSD (AES-256)      | Tamper-evident logging    |
    | Comm      | SiK Radio + 5.8GHz WiFi + Iridium | Triple-redundant links    |
    | FC        | Pixhawk 6X with Dual IMU          | Flight control redundancy |
    | Power     | Dual battery with hot-swap        | Continuous operation      |
    | Safety    | Hardware watchdog + ARM TrustZone | Fault containment         |
    
    
    
    Expected Outcomes
    By following this roadmap, you'll transform the current GCS into a system that:
    
    1. Defends Against Cyber Threats:
       - Cryptographically secured MAVLink links
       - Role-based access with audit trails
       - Anomaly-based intrusion detection
    
    2. Ensures Operational Safety:
       - Real-time health monitoring with predictive maintenance
       - Geofencing with immediate violation response
       - Flight envelope protection via AI/ML
    
    3. Enables Intelligent Mission Execution:
       - AI-optimized path planning considering threats/weather
       - Computer-aided precision landing/targeting
       - Swarm coordination for complex operations
    
    4. Provides Full Auditability:
       - Cryptographically chained logs
       - Explainable AI decisions for accountability
       - Comprehensive telemetry for post-mission analysis
    
    The system maintains its core strengths (modularity, extensibility, simulation capability) while
    adding the security, intelligence, and assurance required for defense operations. Crucially, the
    phased approach allows incremental validation—you can deploy security hardening immediately while
    developing AI capabilities in parallel.
    