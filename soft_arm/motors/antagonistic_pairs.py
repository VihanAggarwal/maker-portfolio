import socket
import json
import time
import math

print("=== ANTAGONISTIC PAIR CONTROL (4 PAIRS / 8 TENDONS) ===")

SOCKET_PATH = "/home/pi/printer_data/comms/klippy.sock"

# 4 antagonistic pairs — adjust tendon names to match your Klipper config
PAIR_MAP = {
    1: ("tendon1", "tendon2"),   # e.g. left/right bend, segment 1
    2: ("tendon3", "tendon4"),   # e.g. up/down bend, segment 1
    3: ("tendon5", "tendon6"),   # e.g. left/right bend, segment 2
    4: ("tendon7", "tendon8"),   # e.g. up/down bend, segment 2
}

# ---------- SOCKET ----------
def send_script(script_text):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(SOCKET_PATH)
    message = {
        "id": 1,
        "method": "gcode/script",
        "params": {"script": script_text}
    }
    s.send((json.dumps(message) + "\x03").encode())
    s.close()

# ---------- ENABLE / DISABLE ----------
def enable_all():
    lines = []
    for t1, t2 in PAIR_MAP.values():
        lines.append(f"MANUAL_STEPPER STEPPER={t1} ENABLE=1")
        lines.append(f"MANUAL_STEPPER STEPPER={t2} ENABLE=1")
    send_script("\n".join(lines))
    print("All 8 steppers enabled.")

def disable_all():
    lines = []
    for t1, t2 in PAIR_MAP.values():
        lines.append(f"MANUAL_STEPPER STEPPER={t1} ENABLE=0")
        lines.append(f"MANUAL_STEPPER STEPPER={t2} ENABLE=0")
    send_script("\n".join(lines))
    print("All 8 steppers disabled.")

# ---------- CORE MOVE ----------
def move_pair(pair_number, position, speed=20, sync=True):
    """
    Antagonistic move: one tendon pulls, its partner releases equally.
    position > 0: t1 pulls, t2 releases
    position < 0: t2 pulls, t1 releases
    """
    if pair_number not in PAIR_MAP:
        print(f"Unknown pair: {pair_number}")
        return
    t1, t2 = PAIR_MAP[pair_number]
    sync_flag = 1 if sync else 0
    script = (
        f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={t1} MOVE={position} SPEED={speed} SYNC=0\n"
        f"MANUAL_STEPPER STEPPER={t2} MOVE={-position} SPEED={speed} SYNC={sync_flag}"
    )
    send_script(script)
    print(f"Pair {pair_number}: {t1}={+position}, {t2}={-position} @ speed={speed}")

def home_pair(pair_number, speed=10):
    """Return a pair to neutral (zero) position."""
    if pair_number not in PAIR_MAP:
        return
    t1, t2 = PAIR_MAP[pair_number]
    script = (
        f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0 MOVE=0 SPEED={speed}\n"
        f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0 MOVE=0 SPEED={speed}"
    )
    send_script(script)
    print(f"Pair {pair_number}: homed.")

def home_all(speed=10):
    for pair in PAIR_MAP:
        home_pair(pair, speed)
    print("All pairs homed.")

# ---------- COORDINATED MOVES ----------
def move_segment(seg, x_pos, y_pos, speed=20):
    """
    Move one continuum segment in 2D.
    seg=1 -> pairs 1 & 2 (tendons 1-4)
    seg=2 -> pairs 3 & 4 (tendons 5-8)
    """
    if seg == 1:
        x_pair, y_pair = 1, 2
    elif seg == 2:
        x_pair, y_pair = 3, 4
    else:
        print(f"Unknown segment: {seg}")
        return
    tx1, tx2 = PAIR_MAP[x_pair]
    ty1, ty2 = PAIR_MAP[y_pair]
    script = (
        f"MANUAL_STEPPER STEPPER={tx1} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={tx2} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={ty1} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={ty2} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={tx1} MOVE={x_pos} SPEED={speed} SYNC=0\n"
        f"MANUAL_STEPPER STEPPER={tx2} MOVE={-x_pos} SPEED={speed} SYNC=0\n"
        f"MANUAL_STEPPER STEPPER={ty1} MOVE={y_pos} SPEED={speed} SYNC=0\n"
        f"MANUAL_STEPPER STEPPER={ty2} MOVE={-y_pos} SPEED={speed} SYNC=1"
    )
    send_script(script)

def move_all(x1, y1, x2, y2, speed=20):
    """
    Move both segments simultaneously.
    seg1: (x1, y1), seg2: (x2, y2)
    """
    lines = []
    pairs_and_positions = [(1, x1), (2, y1), (3, x2), (4, y2)]
    for pair, pos in pairs_and_positions:
        t1, t2 = PAIR_MAP[pair]
        lines.append(f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0")
        lines.append(f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0")
    for i, (pair, pos) in enumerate(pairs_and_positions):
        t1, t2 = PAIR_MAP[pair]
        sync = 1 if i == len(pairs_and_positions) - 1 else 0
        lines.append(f"MANUAL_STEPPER STEPPER={t1} MOVE={pos} SPEED={speed} SYNC=0")
        lines.append(f"MANUAL_STEPPER STEPPER={t2} MOVE={-pos} SPEED={speed} SYNC={sync}")
    send_script("\n".join(lines))

# ---------- MOTION DEMOS ----------
def sweep_all_pairs(amplitude=10, speed=15, delay=0.5):
    """Sweep each pair individually through its range."""
    print("Sweeping all 4 pairs...")
    for pair in PAIR_MAP:
        print(f"  Pair {pair}:")
        move_pair(pair,  amplitude, speed); time.sleep(delay)
        move_pair(pair, -amplitude, speed); time.sleep(delay)
        home_pair(pair, speed);             time.sleep(delay)

def circle_segment(seg=1, radius=8, steps=36, speed=25):
    """Trace a circle with one segment."""
    print(f"Circle on segment {seg}, radius={radius}")
    for i in range(steps + 1):
        angle = (2 * math.pi * i) / steps
        x = round(radius * math.cos(angle), 2)
        y = round(radius * math.sin(angle), 2)
        move_segment(seg, x, y, speed=speed)
        time.sleep(0.05)

def figure8(radius=8, steps=72, speed=25):
    """
    Figure-8: seg1 and seg2 move in opposite phase.
    """
    print("Figure-8 with both segments...")
    for i in range(steps + 1):
        angle = (2 * math.pi * i) / steps
        x1 = round(radius * math.sin(angle), 2)
        y1 = round(radius * math.sin(2 * angle) / 2, 2)
        x2 = round(-radius * math.sin(angle), 2)
        y2 = round(-radius * math.sin(2 * angle) / 2, 2)
        move_all(x1, y1, x2, y2, speed=speed)
        time.sleep(0.05)

def wave_motion(amplitude=10, cycles=2, steps_per_cycle=20, speed=20):
    """
    Traveling wave: seg2 follows seg1 with 90 degree phase lag.
    """
    print("Wave motion along arm...")
    total = cycles * steps_per_cycle
    phase_offset = math.pi / 2
    for i in range(total + 1):
        t = (2 * math.pi * i) / steps_per_cycle
        x1 = round(amplitude * math.sin(t), 2)
        y1 = round(amplitude * math.cos(t), 2)
        x2 = round(amplitude * math.sin(t - phase_offset), 2)
        y2 = round(amplitude * math.cos(t - phase_offset), 2)
        move_all(x1, y1, x2, y2, speed=speed)
        time.sleep(0.05)

# ---------- ML TRACKING HOOK ----------
def ml_track(error_x, error_y, gain=0.15, speed=20):
    """
    Drop-in for your YOLO tracking script.
    Drives both segments toward detected target.
    Seg1 gets full correction, seg2 gets half (follower).
    """
    pos_x = round(error_x * gain, 2)
    pos_y = round(error_y * gain, 2)
    move_all(pos_x, pos_y, pos_x * 0.5, pos_y * 0.5, speed=speed)

# ---------- MAIN ----------
if __name__ == "__main__":
    enable_all()
    time.sleep(0.5)

    print("\n--- Test 1: Sweep all 4 pairs individually ---")
    sweep_all_pairs(amplitude=10, speed=15, delay=0.4)
    time.sleep(1)

    print("\n--- Test 2: Circle on segment 1 (pairs 1+2) ---")
    circle_segment(seg=1, radius=8, steps=36, speed=25)
    home_all()
    time.sleep(1)

    print("\n--- Test 3: Circle on segment 2 (pairs 3+4) ---")
    circle_segment(seg=2, radius=8, steps=36, speed=25)
    home_all()
    time.sleep(1)

    print("\n--- Test 4: Figure-8 with both segments ---")
    figure8(radius=8, steps=72, speed=25)
    home_all()
    time.sleep(1)

    print("\n--- Test 5: Wave motion along arm ---")
    wave_motion(amplitude=10, cycles=2, speed=20)
    home_all()
    time.sleep(1)

    print("\nAll done. Disabling steppers.")
    disable_all()
