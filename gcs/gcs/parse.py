"""
Standalone MAVLink parser / queue feeder (legacy helper).

NOTE: main.py uses chatgen.py instead.  This module is kept for
standalone / debugging use.  The connection is created lazily inside
send_data() so that importing this module never crashes even when the
target serial device is absent.
"""

from pymavlink import mavutil
import json

# Supported message types — extend as needed
_SUPPORTED_TYPES = {'HEARTBEAT', 'SYS_STATUS', 'GPS_RAW_INT', 'ATTITUDE'}


def parse(message) -> str | None:
    """Return a JSON string for supported message types, or None otherwise."""
    if message is None:
        return None
    msg_type = message.get_type()
    if msg_type == 'BAD_DATA' or msg_type not in _SUPPORTED_TYPES:
        return None
    msg_dict = message.to_dict()
    msg_dict['mavtype'] = getattr(message, 'type', None)
    return json.dumps(msg_dict)


def send_data(q, device: str = '/dev/ttyACM0', baud: int = 57600) -> None:
    """
    Open *device*, wait for a heartbeat, then push parsed JSON frames
    into *q* indefinitely.  Non-fatal receive errors are skipped; fatal
    OS-level errors are re-raised so the caller can reconnect.
    """
    conn = mavutil.mavlink_connection(device, baud=baud)
    conn.wait_heartbeat()
    while True:
        try:
            msg = conn.recv_match(blocking=True, timeout=1.0)
            data = parse(msg)
            if data is not None:
                q.put(data)
        except KeyboardInterrupt:
            raise
        except OSError:
            raise
        except Exception as e:
            print(f"[parse] recv error: {e}")