//! Node A — MAVLink Vision Bridge (Rust)
//!
//! Subscribes to Node B (velocity), Node C (position), and Node D (elevation) over ZMQ,
//! formats VISION_POSITION_ESTIMATE MAVLink messages, and sends them
//! to mavlink-router via UDP.
//!
//! ArduPilot's EKF3 handles the actual sensor fusion — this node is
//! intentionally a thin bridge, not a custom EKF.

use anyhow::{Context, Result};
use log::{debug, error, info, warn};
use mavlink::ardupilotmega::{MavMessage, VISION_POSITION_ESTIMATE_DATA};
use mavlink::MavHeader;
use serde::Deserialize;
use std::io::Cursor;
use std::net::UdpSocket;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use std::{env, thread};

// ---------------------------------------------------------------------------
// ZMQ message payloads (MessagePack-decoded)
// ---------------------------------------------------------------------------

#[derive(Debug, Deserialize, Clone, Default)]
struct VelocityMsg {
    vx: f64,
    vy: f64,
    confidence: f64,
    ts: u64,
}

#[derive(Debug, Deserialize, Clone, Default)]
struct PositionMsg {
    lat: f64,
    lon: f64,
    confidence: f64,
    #[serde(default)]
    inliers: i64,
    #[serde(default)]
    inlier_ratio: f64,
    #[serde(default)]
    reproj_error: f64,
    ts: u64,
}

#[derive(Debug, Deserialize, Clone, Default)]
struct ElevationMsg {
    agl_m: f64,
    ts: u64,
}

// ---------------------------------------------------------------------------
// Shared state between ZMQ subscriber threads and the publisher loop
// ---------------------------------------------------------------------------

#[derive(Debug, Default)]
struct VpsState {
    velocity: Option<(VelocityMsg, Instant)>,
    position: Option<(PositionMsg, Instant)>,
    elevation: Option<(ElevationMsg, Instant)>,
}

// ---------------------------------------------------------------------------
// Coordinate conversion (geodetic → local NED meters)
// ---------------------------------------------------------------------------

fn geodetic_to_ned(lat: f64, lon: f64, home_lat: f64, home_lon: f64) -> (f64, f64) {
    const R_EARTH: f64 = 6_371_000.0; // meters
    let home_lat_rad = home_lat.to_radians();

    let dn = (lat - home_lat).to_radians() * R_EARTH; // North
    let de = (lon - home_lon).to_radians() * R_EARTH * home_lat_rad.cos(); // East
    (dn, de)
}

// ---------------------------------------------------------------------------
// Build a MAVLink v2 VISION_POSITION_ESTIMATE packet with correct CRC
// Uses the `mavlink` crate to compute CRC-16/MCRF4XX + extra_crc byte.
// ---------------------------------------------------------------------------

fn build_vision_position_estimate(
    x: f32, y: f32, z: f32,
    vx: f32, vy: f32,
    usec: u64,
    seq: u8,
) -> Result<Vec<u8>> {
    let header = MavHeader {
        system_id: 1,
        component_id: 197, // MAV_COMP_ID_VISUAL_INERTIAL_ODOMETRY
        sequence: seq,
    };

    // mavlink crate v0.13 exposes only the core 7 fields of VISION_POSITION_ESTIMATE.
    // Covariance and reset_counter are MAVLink v2 extension fields not included in this
    // crate version — ArduPilot treats missing extension fields as NaN (unknown).
    // 
    // yaw: Use NaN when velocity is near zero (undefined heading). EKF3 will ignore NaN.
    let yaw = if vx.abs() < 0.01 && vy.abs() < 0.01 {
        f32::NAN
    } else {
        vx.atan2(vy)
    };

    let msg = MavMessage::VISION_POSITION_ESTIMATE(VISION_POSITION_ESTIMATE_DATA {
        usec,
        x,
        y,
        z,
        roll: 0.0,
        pitch: 0.0,
        yaw,
    });

    let mut buf = Cursor::new(Vec::with_capacity(64));
    mavlink::write_v2_msg(&mut buf, header, &msg)
        .context("Failed to serialize VISION_POSITION_ESTIMATE")?;
    Ok(buf.into_inner())
}

// ---------------------------------------------------------------------------
// Main
// ---------------------------------------------------------------------------

fn main() -> Result<()> {
    env_logger::init();

    let node_b_addr = env::var("NODE_B_ADDR").unwrap_or_else(|_| "tcp://127.0.0.1:5556".into());
    let node_c_addr = env::var("NODE_C_ADDR").unwrap_or_else(|_| "tcp://127.0.0.1:5557".into());
    let node_d_addr = env::var("NODE_D_ADDR").unwrap_or_else(|_| "tcp://127.0.0.1:5558".into());
    let mav_out_addr = env::var("MAVLINK_OUT_ADDR").unwrap_or_else(|_| "127.0.0.1:14551".into());
    let publish_hz: f64 = env::var("PUBLISH_HZ")
        .unwrap_or_else(|_| "30".into())
        .parse()
        .unwrap_or(30.0);
    let home_lat: f64 = env::var("HOME_LAT").unwrap_or_else(|_| "0.0".into()).parse().unwrap_or(0.0);
    let home_lon: f64 = env::var("HOME_LON").unwrap_or_else(|_| "0.0".into()).parse().unwrap_or(0.0);
    let stale_timeout = Duration::from_millis(
        env::var("STALE_MS").unwrap_or_else(|_| "500".into()).parse().unwrap_or(500),
    );
    let dr_max_time_s: f64 = env::var("DR_MAX_TIME_S")
        .unwrap_or_else(|_| "10".into())
        .parse()
        .unwrap_or(10.0);
    let dr_max_dist_m: f64 = env::var("DR_MAX_DIST_M")
        .unwrap_or_else(|_| "30".into())
        .parse()
        .unwrap_or(30.0);

    info!("Node A starting");
    info!("  Node B addr: {}", node_b_addr);
    info!("  Node C addr: {}", node_c_addr);
    info!("  Node D addr: {}", node_d_addr);
    info!("  MAVLink out: {}", mav_out_addr);
    info!("  Publish Hz:  {}", publish_hz);
    info!("  Home:        ({}, {})", home_lat, home_lon);
    info!("  DR limits:   {:.1}s, {:.1}m", dr_max_time_s, dr_max_dist_m);

    let state = Arc::new(Mutex::new(VpsState::default()));

    // --- ZMQ subscriber thread: Node B (velocity) ---
    let state_b = Arc::clone(&state);
    let addr_b = node_b_addr.clone();
    thread::spawn(move || {
        let ctx = zmq::Context::new();
        let sub = ctx.socket(zmq::SUB).expect("ZMQ SUB socket");
        sub.set_subscribe(b"vel").expect("subscribe vel topic");
        sub.connect(&addr_b).expect("connect Node B");
        info!("Subscribed to Node B velocity at {}", addr_b);

        loop {
            match sub.recv_multipart(0) {
                Ok(parts) if parts.len() >= 2 => {
                    debug!("Received multipart with {} parts, topic: {:?}", parts.len(), parts[0]);
                    match rmp_serde::from_slice::<VelocityMsg>(&parts[1]) {
                        Ok(msg) => {
                            debug!("vel: vx={:.3} vy={:.3} conf={:.2}", msg.vx, msg.vy, msg.confidence);
                            let mut s = state_b.lock().unwrap();
                            s.velocity = Some((msg, Instant::now()));
                        }
                        Err(e) => warn!("Failed to decode velocity msg: {}", e),
                    }
                }
                Ok(_) => warn!("Unexpected multipart from Node B"),
                Err(e) => {
                    error!("ZMQ recv error (Node B): {}", e);
                    thread::sleep(Duration::from_secs(1));
                }
            }
        }
    });

    // --- ZMQ subscriber thread: Node C (position) ---
    let state_c = Arc::clone(&state);
    let addr_c = node_c_addr.clone();
    thread::spawn(move || {
        let ctx = zmq::Context::new();
        let sub = ctx.socket(zmq::SUB).expect("ZMQ SUB socket");
        sub.set_subscribe(b"pos").expect("subscribe pos topic");
        sub.connect(&addr_c).expect("connect Node C");
        info!("Subscribed to Node C position at {}", addr_c);

        loop {
            match sub.recv_multipart(0) {
                Ok(parts) if parts.len() >= 2 => {
                    debug!("Received multipart with {} parts", parts.len());
                    match rmp_serde::from_slice::<PositionMsg>(&parts[1]) {
                        Ok(msg) => {
                            debug!("pos: lat={:.6} lon={:.6} conf={:.2}", msg.lat, msg.lon, msg.confidence);
                            let mut s = state_c.lock().unwrap();
                            s.position = Some((msg, Instant::now()));
                        }
                        Err(e) => warn!("Failed to decode position msg: {}", e),
                    }
                }
                Ok(_) => warn!("Unexpected multipart from Node C"),
                Err(e) => {
                    error!("ZMQ recv error (Node C): {}", e);
                    thread::sleep(Duration::from_secs(1));
                }
            }
        }
    });

    // --- ZMQ subscriber thread: Node D (elevation/AGL) ---
    let state_d = Arc::clone(&state);
    let addr_d = node_d_addr.clone();
    thread::spawn(move || {
        let ctx = zmq::Context::new();
        let sub = ctx.socket(zmq::SUB).expect("ZMQ SUB socket");
        sub.set_subscribe(b"elev").expect("subscribe elev topic");
        sub.connect(&addr_d).expect("connect Node D");
        info!("Subscribed to Node D elevation at {}", addr_d);

        loop {
            match sub.recv_multipart(0) {
                Ok(parts) if parts.len() >= 2 => {
                    debug!("Received multipart with {} parts", parts.len());
                    match rmp_serde::from_slice::<ElevationMsg>(&parts[1]) {
                        Ok(msg) => {
                            debug!("elev: agl_m={:.2}", msg.agl_m);
                            let mut s = state_d.lock().unwrap();
                            s.elevation = Some((msg, Instant::now()));
                        }
                        Err(e) => warn!("Failed to decode elevation msg: {}", e),
                    }
                }
                Ok(_) => warn!("Unexpected multipart from Node D"),
                Err(e) => {
                    error!("ZMQ recv error (Node D): {}", e);
                    thread::sleep(Duration::from_secs(1));
                }
            }
        }
    });

    // --- MAVLink UDP sender loop ---
    let udp = UdpSocket::bind("0.0.0.0:0").context("bind UDP socket")?;
    let interval = Duration::from_secs_f64(1.0 / publish_hz);
    let mut sent_count: u64 = 0;
    let mut skip_count: u64 = 0;
    let mut seq: u8 = 0;
    let mut last_xy: Option<(f64, f64)> = None;
    let mut dr_active = false;
    let mut dr_start = Instant::now();
    let mut dr_last = Instant::now();
    let mut dr_distance_m: f64 = 0.0;
    let mut last_mode = String::from("NO_POSITION");

    info!("MAVLink publish loop started ({:.0} Hz)", publish_hz);

    loop {
        let loop_start = Instant::now();

        let (vel, pos, elev) = {
            let s = state.lock().unwrap();
            (s.velocity.clone(), s.position.clone(), s.elevation.clone())
        };

        // Check freshness
        let vel_fresh = vel
            .as_ref()
            .map_or(false, |(_, t)| t.elapsed() < stale_timeout);
        let pos_fresh = pos
            .as_ref()
            .map_or(false, |(_, t)| t.elapsed() < stale_timeout);
        let elev_fresh = elev
            .as_ref()
            .map_or(false, |(_, t)| t.elapsed() < stale_timeout);

        let (vx, vy) = if let Some((ref v, _)) = vel {
            if vel_fresh { (v.vx, v.vy) } else { (0.0, 0.0) }
        } else {
            (0.0, 0.0)
        };

        let mut mode = String::from("NO_POSITION");
        let mut maybe_xy: Option<(f64, f64)> = None;
        let mut z_ned: f32 = 0.0;

        if pos_fresh {
            if let Some((ref p, _)) = pos {
                let (x, y) = geodetic_to_ned(p.lat, p.lon, home_lat, home_lon);
                maybe_xy = Some((x, y));
                last_xy = Some((x, y));
                dr_active = false;
                dr_distance_m = 0.0;
                mode = String::from("VPS_ACTIVE");

                // Use elevation data if available, otherwise use baro (z=0 for NED means home altitude)
                if elev_fresh {
                    if let Some((ref e, _)) = elev {
                        // AGL altitude -> NED z (negative down)
                        z_ned = -(e.agl_m as f32);
                    }
                }

                if sent_count % 120 == 0 {
                    info!(
                        "VPS fix: conf={:.3} inliers={} ratio={:.3} reproj={:.2}",
                        p.confidence,
                        p.inliers,
                        p.inlier_ratio,
                        p.reproj_error
                    );
                }
            }
        } else if vel_fresh {
            if let Some((mut x, mut y)) = last_xy {
                let now = Instant::now();
                if !dr_active {
                    dr_active = true;
                    dr_start = now;
                    dr_last = now;
                    dr_distance_m = 0.0;
                }

                let dt = now.duration_since(dr_last).as_secs_f64();
                dr_last = now;

                if dt > 0.0 && dt <= 1.0 {
                    let dx = vx * dt;
                    let dy = vy * dt;
                    x += dx;
                    y += dy;
                    dr_distance_m += (dx * dx + dy * dy).sqrt();
                    let dr_elapsed = now.duration_since(dr_start).as_secs_f64();

                    if dr_elapsed <= dr_max_time_s && dr_distance_m <= dr_max_dist_m {
                        maybe_xy = Some((x, y));
                        last_xy = Some((x, y));
                        mode = String::from("DR_ONLY");

                        // Use last known elevation for DR mode
                        if elev_fresh {
                            if let Some((ref e, _)) = elev {
                                z_ned = -(e.agl_m as f32);
                            }
                        }
                    } else {
                        dr_active = false;
                        last_xy = None;
                        mode = String::from("NO_POSITION");
                    }
                }
            }
        }

        if let Some((x, y)) = maybe_xy {

            let usec = SystemTime::now()
                .duration_since(UNIX_EPOCH)
                .unwrap_or_default()
                .as_micros() as u64;

            match build_vision_position_estimate(
                x as f32, y as f32, z_ned,
                vx as f32, vy as f32,
                usec,
                seq,
            ) {
                Ok(packet) => {
                    if let Err(e) = udp.send_to(&packet, &mav_out_addr) {
                        warn!("UDP send error: {}", e);
                    }
                    seq = seq.wrapping_add(1);
                    sent_count += 1;
                }
                Err(e) => {
                    warn!("Failed to build MAVLink packet: {}", e);
                }
            }
            if sent_count % 300 == 0 {
                info!(
                    "Sent {} VISION msgs (skipped {}) | mode={} pos_fresh={} vel_fresh={} elev_fresh={}",
                    sent_count, skip_count, mode, pos_fresh, vel_fresh, elev_fresh
                );
            }

            if mode != last_mode {
                info!("Mode transition: {} -> {}", last_mode, mode);
                last_mode = mode;
            }
        } else {
            skip_count += 1;
            if skip_count % 300 == 0 {
                warn!(
                    "No valid source — skipping VISION msg (vps stale > {:?} or DR invalid). Sent={} Skipped={}",
                    stale_timeout,
                    sent_count,
                    skip_count
                );
            }

            if last_mode != "NO_POSITION" {
                info!("Mode transition: {} -> NO_POSITION", last_mode);
                last_mode = String::from("NO_POSITION");
            }
        }

        let elapsed = loop_start.elapsed();
        if elapsed < interval {
            thread::sleep(interval - elapsed);
        }
    }
}