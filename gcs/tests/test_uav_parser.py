"""
Unit tests for UAVParser message handlers.
"""

import pytest
from pymavlink import mavutil

from chatgen import UAVParser


class TestUAVParser:
    """Test UAVParser message handling."""

    def setup_method(self):
        self.parser = UAVParser()

    def _make_heartbeat(self, type_id=2, autopilot=3, base_mode=0, custom_mode=0, system_status=4, mavlink_version=3):
        """Create a mock HEARTBEAT message."""
        msg = mavutil.mavlink.MAVLink_heartbeat_message(
            type=type_id,
            autopilot=autopilot,
            base_mode=base_mode,
            custom_mode=custom_mode,
            system_status=system_status,
            mavlink_version=mavlink_version
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_sys_status(self, voltage_battery=12000, current_battery=1000, battery_remaining=80, load=500):
        """Create a mock SYS_STATUS message."""
        msg = mavutil.mavlink.MAVLink_sys_status_message(
            onboard_control_sensors_present=0,
            onboard_control_sensors_enabled=0,
            onboard_control_sensors_health=0,
            load=load,
            voltage_battery=voltage_battery,
            current_battery=current_battery,
            battery_remaining=battery_remaining,
            drop_rate_comm=0,
            errors_comm=0,
            errors_count1=0,
            errors_count2=0,
            errors_count3=0,
            errors_count4=0
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_battery_status(self, voltages=None, current_battery=1000,
                              current_consumed=500, battery_remaining=80, temperature=2500):
        """Create a mock BATTERY_STATUS message."""
        if voltages is None:
            voltages = [12000, 12000, 12000, 12000]
        msg = mavutil.mavlink.MAVLink_battery_status_message(
            id=0,
            battery_function=0,
            type=0,
            temperature=temperature,
            voltages=[v if v != 65535 else 65535 for v in voltages],
            current_battery=current_battery,
            current_consumed=current_consumed,
            energy_consumed=0,
            battery_remaining=battery_remaining
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_gps_raw_int(self, fix_type=3, lat=377749000, lon=-1224194000, alt=10000,
                           eph=100, epv=150, vel=500, cog=36000, satellites_visible=10):
        """Create a mock GPS_RAW_INT message."""
        msg = mavutil.mavlink.MAVLink_gps_raw_int_message(
            time_usec=0,
            fix_type=fix_type,
            lat=lat,
            lon=lon,
            alt=alt,
            eph=eph,
            epv=epv,
            vel=vel,
            cog=cog,
            satellites_visible=satellites_visible
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_global_position_int(self, lat=377749000, lon=-1224194000, alt=10000,
                                   relative_alt=5000, vx=100, vy=200, vz=-50, hdg=36000):
        """Create a mock GLOBAL_POSITION_INT message."""
        msg = mavutil.mavlink.MAVLink_global_position_int_message(
            time_boot_ms=0,
            lat=lat,
            lon=lon,
            alt=alt,
            relative_alt=relative_alt,
            vx=vx,
            vy=vy,
            vz=vz,
            hdg=hdg
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_attitude(self, roll=0.1, pitch=0.2, yaw=0.3, rollspeed=0.01, pitchspeed=0.02, yawspeed=0.03):
        """Create a mock ATTITUDE message."""
        msg = mavutil.mavlink.MAVLink_attitude_message(
            time_boot_ms=0,
            roll=roll,
            pitch=pitch,
            yaw=yaw,
            rollspeed=rollspeed,
            pitchspeed=pitchspeed,
            yawspeed=yawspeed
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_vfr_hud(self, airspeed=15.0, groundspeed=14.5, heading=90, throttle=50, alt=100.0, climb=1.5):
        """Create a mock VFR_HUD message."""
        msg = mavutil.mavlink.MAVLink_vfr_hud_message(
            airspeed=airspeed,
            groundspeed=groundspeed,
            heading=heading,
            throttle=throttle,
            alt=alt,
            climb=climb
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_nav_controller(self, nav_roll=10.0, nav_pitch=5.0, nav_bearing=90,
                              target_bearing=95, wp_dist=100, alt_error=2.0,
                              aspd_error=1.0, xtrack_error=0.5):
        """Create a mock NAV_CONTROLLER_OUTPUT message."""
        msg = mavutil.mavlink.MAVLink_nav_controller_output_message(
            nav_roll=nav_roll,
            nav_pitch=nav_pitch,
            nav_bearing=nav_bearing,
            target_bearing=target_bearing,
            wp_dist=wp_dist,
            alt_error=alt_error,
            aspd_error=aspd_error,
            xtrack_error=xtrack_error
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_mission_current(self, seq=5):
        """Create a mock MISSION_CURRENT message."""
        msg = mavutil.mavlink.MAVLink_mission_current_message(seq=seq)
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_rc_channels(self, channels=[1500]*18, rssi=100, chancount=8):
        """Create a mock RC_CHANNELS message."""
        msg = mavutil.mavlink.MAVLink_rc_channels_message(
            time_boot_ms=0,
            chancount=chancount,
            chan1_raw=channels[0] if len(channels) > 0 else 0,
            chan2_raw=channels[1] if len(channels) > 1 else 0,
            chan3_raw=channels[2] if len(channels) > 2 else 0,
            chan4_raw=channels[3] if len(channels) > 3 else 0,
            chan5_raw=channels[4] if len(channels) > 4 else 0,
            chan6_raw=channels[5] if len(channels) > 5 else 0,
            chan7_raw=channels[6] if len(channels) > 6 else 0,
            chan8_raw=channels[7] if len(channels) > 7 else 0,
            chan9_raw=channels[8] if len(channels) > 8 else 0,
            chan10_raw=channels[9] if len(channels) > 9 else 0,
            chan11_raw=channels[10] if len(channels) > 10 else 0,
            chan12_raw=channels[11] if len(channels) > 11 else 0,
            chan13_raw=channels[12] if len(channels) > 12 else 0,
            chan14_raw=channels[13] if len(channels) > 13 else 0,
            chan15_raw=channels[14] if len(channels) > 14 else 0,
            chan16_raw=channels[15] if len(channels) > 15 else 0,
            chan17_raw=channels[16] if len(channels) > 16 else 0,
            chan18_raw=channels[17] if len(channels) > 17 else 0,
            rssi=rssi
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_servo_output_raw(self, servos=None):
        """Create a mock SERVO_OUTPUT_RAW message."""
        if servos is None:
            servos = [1500] * 8  # This version only supports 8 servos
        msg = mavutil.mavlink.MAVLink_servo_output_raw_message(
            time_usec=0,
            port=0,
            servo1_raw=servos[0] if len(servos) > 0 else 0,
            servo2_raw=servos[1] if len(servos) > 1 else 0,
            servo3_raw=servos[2] if len(servos) > 2 else 0,
            servo4_raw=servos[3] if len(servos) > 3 else 0,
            servo5_raw=servos[4] if len(servos) > 4 else 0,
            servo6_raw=servos[5] if len(servos) > 5 else 0,
            servo7_raw=servos[6] if len(servos) > 6 else 0,
            servo8_raw=servos[7] if len(servos) > 7 else 0
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_home_position(self, lat=377749000, lon=-1224194000, alt=10000):
        """Create a mock HOME_POSITION message."""
        msg = mavutil.mavlink.MAVLink_home_position_message(
            latitude=lat,
            longitude=lon,
            altitude=alt,
            x=0.0, y=0.0, z=0.0,
            q=[1.0, 0.0, 0.0, 0.0],
            approach_x=0.0, approach_y=0.0, approach_z=0.0
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_vibration(self, vibe_x=0.1, vibe_y=0.2, vibe_z=0.3, clipping_0=0, clipping_1=0, clipping_2=0):
        """Create a mock VIBRATION message."""
        msg = mavutil.mavlink.MAVLink_vibration_message(
            time_usec=0,
            vibration_x=vibe_x,
            vibration_y=vibe_y,
            vibration_z=vibe_z,
            clipping_0=clipping_0,
            clipping_1=clipping_1,
            clipping_2=clipping_2
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_ekf_status_report(self, flags=0x10, velocity_variance=0.1, pos_horiz_variance=0.2,
                                 pos_vert_variance=0.3, compass_variance=0.4, terrain_alt_variance=0.5):
        """Create a mock EKF_STATUS_REPORT message."""
        msg = mavutil.mavlink.MAVLink_ekf_status_report_message(
            flags=flags,
            velocity_variance=velocity_variance,
            pos_horiz_variance=pos_horiz_variance,
            pos_vert_variance=pos_vert_variance,
            compass_variance=compass_variance,
            terrain_alt_variance=terrain_alt_variance
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_statustext(self, severity=6, text="Test message"):
        """Create a mock STATUSTEXT message."""
        msg = mavutil.mavlink.MAVLink_statustext_message(
            severity=severity,
            text=text.encode('utf-8') + b'\x00' * (50 - len(text))
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_wind(self, direction=270, speed=5.0, speed_z=0.5):
        """Create a mock WIND message."""
        msg = mavutil.mavlink.MAVLink_wind_message(
            direction=direction,
            speed=speed,
            speed_z=speed_z
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_rangefinder(self, distance=10.0, voltage=3.3):
        """Create a mock RANGEFINDER message."""
        msg = mavutil.mavlink.MAVLink_rangefinder_message(
            distance=distance,
            voltage=voltage
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_local_position_ned(self, x=10.0, y=20.0, z=-5.0, vx=1.0, vy=2.0, vz=-0.5):
        """Create a mock LOCAL_POSITION_NED message."""
        msg = mavutil.mavlink.MAVLink_local_position_ned_message(
            time_boot_ms=0,
            x=x, y=y, z=z,
            vx=vx, vy=vy, vz=vz
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def _make_vision_position_estimate(self, x=10.0, y=20.0, z=-5.0, roll=0.1, pitch=0.2, yaw=0.3, usec=123456789):
        """Create a mock VISION_POSITION_ESTIMATE message."""
        msg = mavutil.mavlink.MAVLink_vision_position_estimate_message(
            usec=usec,
            x=x, y=y, z=z,
            roll=roll, pitch=pitch, yaw=yaw
        )
        msg._srcSystem = 1
        msg._srcComponent = 1
        return msg

    def test_heartbeat_basic(self):
        """Test HEARTBEAT message parsing."""
        msg = self._make_heartbeat()
        result = self.parser.update(msg)
        assert result is True
        state = self.parser.get_state()
        hb = state["heartbeat"]
        assert hb["vehicle_type"] == 2  # MAV_TYPE_QUADROTOR
        assert hb["vehicle_type_name"] == "QUADROTOR"
        assert hb["autopilot"] == "ARDUPILOTMEGA"
        assert hb["armed"] is False  # base_mode=0 means not armed
        assert hb["system_status"] == "ACTIVE"

    def test_heartbeat_armed(self):
        """Test HEARTBEAT with armed flag."""
        # MAV_MODE_FLAG_SAFETY_ARMED = 128
        msg = self._make_heartbeat(base_mode=128)
        self.parser.update(msg)
        state = self.parser.get_state()
        assert state["heartbeat"]["armed"] is True

    def test_sys_status_voltage_current(self):
        """Test SYS_STATUS voltage and current conversion."""
        # 12000 mV = 12.0 V, 1000 cA = 10.0 A
        msg = self._make_sys_status(voltage_battery=12000, current_battery=1000, battery_remaining=80)
        self.parser.update(msg)
        state = self.parser.get_state()
        batt = state["battery"]
        assert batt["voltage_v"] == 12.0
        assert batt["current_a"] == 10.0
        assert batt["remaining_pct"] == 80

    def test_battery_status_cell_voltages(self):
        """Test BATTERY_STATUS cell voltage parsing."""
        # 12000 mV = 12.0 V per cell
        msg = self._make_battery_status(voltages=[12000, 12000, 12000, 12000])
        self.parser.update(msg)
        state = self.parser.get_state()
        batt = state["battery"]
        assert len(batt["cell_voltages_v"]) == 4
        assert all(abs(v - 12.0) < 0.001 for v in batt["cell_voltages_v"])

    def test_battery_status_temperature(self):
        """Test BATTERY_STATUS temperature conversion."""
        # 2500 cdegC = 25.00 degC
        msg = self._make_battery_status(temperature=2500)
        self.parser.update(msg)
        state = self.parser.get_state()
        batt = state["battery"]
        assert batt["temperature_c"] == 25.0

    def test_gps_raw_int_fix_types(self):
        """Test GPS_RAW_INT fix type parsing."""
        # Test no GPS
        msg = self._make_gps_raw_int(fix_type=0)
        self.parser.update(msg)
        state = self.parser.get_state()
        assert state["gps"]["fix_type"] == "NO_GPS"

        # Test 3D fix
        msg = self._make_gps_raw_int(fix_type=3)
        self.parser.update(msg)
        state = self.parser.get_state()
        assert state["gps"]["fix_type"] == "3D_FIX"

        # Test RTK float
        msg = self._make_gps_raw_int(fix_type=5)
        self.parser.update(msg)
        state = self.parser.get_state()
        assert state["gps"]["fix_type"] == "RTK_FLOAT"

    def test_gps_raw_int_position_conversion(self):
        """Test GPS_RAW_INT position conversion (degE7 to deg)."""
        msg = self._make_gps_raw_int(lat=377749000, lon=-1224194000, alt=10000)
        self.parser.update(msg)
        state = self.parser.get_state()
        gps = state["gps"]
        assert abs(gps["lat_deg"] - 37.7749) < 0.0001
        assert abs(gps["lon_deg"] - (-122.4194)) < 0.0001
        assert abs(gps["alt_msl_m"] - 10.0) < 0.001

    def test_global_position_int(self):
        """Test GLOBAL_POSITION_INT parsing."""
        msg = self._make_global_position_int(lat=377749000, lon=-1224194000,
                                              alt=10000, relative_alt=5000,
                                              vx=100, vy=200, vz=-50, hdg=36000)
        self.parser.update(msg)
        state = self.parser.get_state()
        pos = state["position"]
        assert abs(pos["lat_deg"] - 37.7749) < 0.0001
        assert abs(pos["lon_deg"] - (-122.4194)) < 0.0001
        assert abs(pos["alt_msl_m"] - 10.0) < 0.001
        assert abs(pos["alt_rel_m"] - 5.0) < 0.001
        assert abs(pos["vx_mps"] - 1.0) < 0.001
        assert abs(pos["vy_mps"] - 2.0) < 0.001
        assert abs(pos["vz_mps"] - (-0.5)) < 0.001
        assert pos["speed_mps"] == pytest.approx(2.236, rel=0.01)  # sqrt(1^2 + 2^2)
        assert pos["heading_deg"] == 360.0

    def test_attitude_conversion(self):
        """Test ATTITUDE radian to degree conversion."""
        # 0.1 rad = ~5.73 deg
        msg = self._make_attitude(roll=0.1, pitch=0.2, yaw=0.3)
        self.parser.update(msg)
        state = self.parser.get_state()
        att = state["attitude"]
        assert abs(att["roll_deg"] - 5.73) < 0.01
        assert abs(att["pitch_deg"] - 11.46) < 0.01
        assert abs(att["yaw_deg"] - 17.19) < 0.01

    def test_vfr_hud(self):
        """Test VFR_HUD parsing."""
        msg = self._make_vfr_hud(airspeed=15.0, groundspeed=14.5, heading=90, throttle=50, alt=100.0, climb=1.5)
        self.parser.update(msg)
        state = self.parser.get_state()
        vfr = state["vfr_hud"]
        assert vfr["airspeed_mps"] == 15.0
        assert vfr["groundspeed_mps"] == 14.5
        assert vfr["heading_deg"] == 90
        assert vfr["throttle_pct"] == 50
        assert vfr["alt_m"] == 100.0
        assert vfr["climb_mps"] == 1.5

    def test_nav_controller_output(self):
        """Test NAV_CONTROLLER_OUTPUT parsing."""
        msg = self._make_nav_controller(nav_roll=10.0, nav_pitch=5.0, nav_bearing=90,
                                         target_bearing=95, wp_dist=100, alt_error=2.0,
                                         aspd_error=1.0, xtrack_error=0.5)
        self.parser.update(msg)
        state = self.parser.get_state()
        nav = state["navigation"]
        assert nav["nav_roll_deg"] == 10.0
        assert nav["nav_pitch_deg"] == 5.0
        assert nav["nav_bearing_deg"] == 90
        assert nav["target_bearing_deg"] == 95
        assert nav["wp_dist_m"] == 100
        assert nav["alt_error_m"] == 2.0
        assert nav["aspd_error_mps"] == 1.0
        assert nav["xtrack_error_m"] == 0.5

    def test_mission_current(self):
        """Test MISSION_CURRENT parsing."""
        msg = self._make_mission_current(seq=5)
        self.parser.update(msg)
        state = self.parser.get_state()
        assert state["mission"]["current_seq"] == 5

    def test_rc_channels(self):
        """Test RC_CHANNELS parsing."""
        channels = [1500, 1500, 1500, 1500, 1500, 1500, 1500, 1500, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0]
        msg = self._make_rc_channels(channels=channels, rssi=100, chancount=8)
        self.parser.update(msg)
        state = self.parser.get_state()
        rc = state["rc_channels"]
        assert rc["rssi"] == 100
        assert rc["chancount"] == 8
        assert rc["channels"]["ch1"] == 1500
        assert rc["channels"]["ch8"] == 1500
        assert rc["channels"]["ch9"] == 0

    def test_servo_output_raw(self):
        """Test SERVO_OUTPUT_RAW parsing."""
        servos = [1500] * 8  # Message only supports 8 servos
        msg = self._make_servo_output_raw(servos)
        self.parser.update(msg)
        state = self.parser.get_state()
        servos_out = state["servo_outputs"]["outputs"]
        # Handler reads 16 servos; first 8 from message, rest are None
        assert len(servos_out) == 16
        assert all(v == 1500 for k, v in servos_out.items() if k.startswith("servo") and int(k[5:]) <= 8)

    def test_home_position(self):
        """Test HOME_POSITION parsing."""
        msg = self._make_home_position(lat=377749000, lon=-1224194000, alt=10000)
        self.parser.update(msg)
        state = self.parser.get_state()
        home = state["home"]
        assert abs(home["lat_deg"] - 37.7749) < 0.0001
        assert abs(home["lon_deg"] - (-122.4194)) < 0.0001
        assert abs(home["alt_m"] - 10.0) < 0.001

    def test_vibration(self):
        """Test VIBRATION parsing."""
        msg = self._make_vibration(vibe_x=0.1, vibe_y=0.2, vibe_z=0.3)
        self.parser.update(msg)
        state = self.parser.get_state()
        vibe = state["vibration"]
        assert vibe["vibe_x"] == 0.1
        assert vibe["vibe_y"] == 0.2
        assert vibe["vibe_z"] == 0.3

    def test_ekf_status_report(self):
        """Test EKF_STATUS_REPORT parsing."""
        # flags = 0x10 = bit 4 set = EKF_POS_ABS
        msg = self._make_ekf_status_report(flags=0x10)
        self.parser.update(msg)
        state = self.parser.get_state()
        ekf = state["ekf"]
        assert ekf["flags"] == 0x10
        assert ekf["velocity_variance"] == 0.1
        assert state["vps"]["ekf_fusing"] is True

    def test_ekf_status_report_not_fusing(self):
        """Test EKF_STATUS_REPORT when not fusing."""
        # flags = 0x00 = no bits set
        msg = self._make_ekf_status_report(flags=0x00)
        self.parser.update(msg)
        state = self.parser.get_state()
        assert state["vps"]["ekf_fusing"] is False

    def test_statustext(self):
        """Test STATUSTEXT parsing."""
        msg = self._make_statustext(severity=6, text="Test message")
        self.parser.update(msg)
        state = self.parser.get_state()
        st = state["statustext"]
        assert st["latest"]["severity"] == "INFO"
        assert st["latest"]["text"] == "Test message"
        assert len(st["log"]) == 1

    def test_wind(self):
        """Test WIND parsing."""
        msg = self._make_wind(direction=270, speed=5.0, speed_z=0.5)
        self.parser.update(msg)
        state = self.parser.get_state()
        wind = state["wind"]
        assert wind["direction_deg"] == 270
        assert wind["speed_mps"] == 5.0
        assert wind["speed_z_mps"] == 0.5

    def test_rangefinder(self):
        """Test RANGEFINDER parsing."""
        msg = self._make_rangefinder(distance=10.0, voltage=3.3)
        self.parser.update(msg)
        state = self.parser.get_state()
        rf = state["rangefinder"]
        assert rf["distance_m"] == 10.0
        assert rf["voltage_v"] == 3.3

    def test_local_position_ned(self):
        """Test LOCAL_POSITION_NED parsing."""
        msg = self._make_local_position_ned(x=10.0, y=20.0, z=-5.0, vx=1.0, vy=2.0, vz=-0.5)
        self.parser.update(msg)
        state = self.parser.get_state()
        lp = state["local_position"]
        assert lp["x_m"] == 10.0
        assert lp["y_m"] == 20.0
        assert lp["z_m"] == -5.0
        assert lp["vx_mps"] == 1.0
        assert lp["vy_mps"] == 2.0
        assert lp["vz_mps"] == -0.5

    def test_vision_position_estimate(self):
        """Test VISION_POSITION_ESTIMATE parsing."""
        msg = self._make_vision_position_estimate(x=10.0, y=20.0, z=-5.0,
                                                   roll=0.1, pitch=0.2, yaw=0.3)
        self.parser.update(msg)
        state = self.parser.get_state()
        vps = state["vps"]
        assert vps["x_m"] == 10.0
        assert vps["y_m"] == 20.0
        assert vps["z_m"] == -5.0
        assert vps["roll_rad"] == 0.1
        assert vps["pitch_rad"] == 0.2
        assert vps["yaw_rad"] == 0.3
        assert vps["usec"] == 123456789
        assert "last_seen_s" in vps

    def test_unknown_message_type(self):
        """Test that unknown message types return False."""
        # Create a message type that's not in _HANDLERS
        msg = mavutil.mavlink.MAVLink_ping_message(time_usec=0, seq=0, target_system=0, target_component=0)
        msg._srcSystem = 1
        msg._srcComponent = 1
        result = self.parser.update(msg)
        assert result is False

    def test_timestamp_updated(self):
        """Test that timestamp is updated on each message."""
        import time
        before = time.time()
        msg = self._make_heartbeat()
        self.parser.update(msg)
        after = time.time()
        state = self.parser.get_state()
        assert state["timestamp"] is not None
        assert before <= state["timestamp"] <= after

    def test_get_state_returns_copy(self):
        """Test that get_state returns a copy, not the internal dict."""
        msg = self._make_heartbeat()
        self.parser.update(msg)
        state1 = self.parser.get_state()
        state2 = self.parser.get_state()
        assert state1 is not state2
        assert state1 == state2


if __name__ == "__main__":
    pytest.main([__file__, "-v"])