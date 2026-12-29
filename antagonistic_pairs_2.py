import socket
import json
import time
import math
import random
import csv
import os
import numpy as np
from datetime import datetime
from scipy.linalg import pinv

# =============================================================
# IMPORT EVERYTHING FROM camera_stream.py
# =============================================================
from camera_stream import (
    model,
    picam2,
    latest_data,
    generate_frames,
    take_picture,
    calculate_degrees,
    calculate_pixel_distance,
    CENTER_X,
    CENTER_Y,
    WIDTH,
    HEIGHT,
    FOV_X,
    FOV_Y,
    app,
)

print("=== ANTAGONISTIC PAIR CONTROL (4 PAIRS / 8 TENDONS) ===")

# =============================================================
# KLIPPER SOCKET
# =============================================================

SOCKET_PATH = "/home/pi/printer_data/comms/klippy.sock"

# 4 antagonistic pairs — update names to match your printer.cfg
PAIR_MAP = {
    1: ("tendon1", "tendon2"),   # Segment 1 X (left/right)
    2: ("tendon3", "tendon4"),   # Segment 1 Y (up/down)
    3: ("tendon5", "tendon6"),   # Segment 2 X (left/right)
    4: ("tendon7", "tendon8"),   # Segment 2 Y (up/down)
}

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

# =============================================================
# ENABLE / DISABLE
# =============================================================

def enable_all():
    lines = [f"MANUAL_STEPPER STEPPER={t} ENABLE=1"
             for t1, t2 in PAIR_MAP.values() for t in (t1, t2)]
    send_script("\n".join(lines))
    print("All 8 steppers enabled.")

def disable_all():
    lines = [f"MANUAL_STEPPER STEPPER={t} ENABLE=0"
             for t1, t2 in PAIR_MAP.values() for t in (t1, t2)]
    send_script("\n".join(lines))
    print("All 8 steppers disabled.")

# =============================================================
# CORE MOVE PRIMITIVES
# =============================================================

def move_pair(pair_number, position, speed=20, sync=True):
    """
    Antagonistic move on one pair.
    position > 0: t1 pulls, t2 releases.
    position < 0: t2 pulls, t1 releases.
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

def home_pair(pair_number, speed=10):
    """Return a single pair to neutral."""
    if pair_number not in PAIR_MAP:
        return
    t1, t2 = PAIR_MAP[pair_number]
    script = (
        f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0 MOVE=0 SPEED={speed}\n"
        f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0 MOVE=0 SPEED={speed}"
    )
    send_script(script)

def home_all(speed=10):
    for pair in PAIR_MAP:
        home_pair(pair, speed)

def move_segment(seg, x_pos, y_pos, speed=20):
    """Move one 2D segment (pair X + pair Y simultaneously)."""
    x_pair = 1 if seg == 1 else 3
    y_pair = 2 if seg == 1 else 4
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
    """Move all 4 pairs (both segments) in one command."""
    lines = []
    pairs_pos = [(1, x1), (2, y1), (3, x2), (4, y2)]
    for pair, _ in pairs_pos:
        t1, t2 = PAIR_MAP[pair]
        lines += [f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0",
                  f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0"]
    for i, (pair, pos) in enumerate(pairs_pos):
        t1, t2 = PAIR_MAP[pair]
        sync = 1 if i == len(pairs_pos) - 1 else 0
        lines += [f"MANUAL_STEPPER STEPPER={t1} MOVE={pos} SPEED={speed} SYNC=0",
                  f"MANUAL_STEPPER STEPPER={t2} MOVE={-pos} SPEED={speed} SYNC={sync}"]
    send_script("\n".join(lines))

# =============================================================
# INITIALIZATION / FINE-TUNE POSITION
# =============================================================

# Stores the current init offset for each pair (in mm)
INIT_OFFSETS = {1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0}

def set_init_offset(pair_number, offset_mm, speed=5):
    """
    Fine-tune the initialization (neutral) position of a pair.
    offset_mm: positive or negative offset from mechanical zero.
    This moves the pair to the offset and re-zeros it there.
    """
    if pair_number not in PAIR_MAP:
        print(f"Unknown pair: {pair_number}")
        return
    t1, t2 = PAIR_MAP[pair_number]
    # Move to offset
    script = (
        f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={t1} MOVE={offset_mm} SPEED={speed} SYNC=0\n"
        f"MANUAL_STEPPER STEPPER={t2} MOVE={-offset_mm} SPEED={speed} SYNC=1"
    )
    send_script(script)
    time.sleep(0.5)
    # Re-zero at this new position so future moves are relative to it
    script_rezero = (
        f"MANUAL_STEPPER STEPPER={t1} SET_POSITION=0\n"
        f"MANUAL_STEPPER STEPPER={t2} SET_POSITION=0"
    )
    send_script(script_rezero)
    INIT_OFFSETS[pair_number] = offset_mm
    print(f"Pair {pair_number} init offset set to {offset_mm}mm")

def tune_init_interactive():
    """
    Interactive CLI to fine-tune the arm's neutral/init position.
    Adjust each pair individually using +/- steps until the arm
    sits straight, then confirm to lock in the offsets.
    """
    print("\n=== ARM INITIALIZATION FINE-TUNING ===")
    print("Adjust each pair's neutral position.")
    print("Commands: +N to move +N mm, -N to move -N mm, 0 to reset, done to finish\n")

    for pair in PAIR_MAP:
        t1, t2 = PAIR_MAP[pair]
        current = INIT_OFFSETS[pair]
        print(f"--- Pair {pair} ({t1} / {t2}) | Current offset: {current}mm ---")
        while True:
            raw = input(f"  Pair {pair} adjustment (e.g. +2, -1.5, 0, done): ").strip()
            if raw.lower() == "done":
                break
            if raw == "0":
                set_init_offset(pair, 0.0)
                print(f"  Pair {pair} reset to zero.")
                continue
            try:
                delta = float(raw)
                new_offset = round(current + delta, 3)
                set_init_offset(pair, new_offset)
                current = new_offset
                print(f"  Pair {pair} offset now: {current}mm")
            except ValueError:
                print("  Invalid input. Use a number like +2 or -1.5")

    print("\nFinal init offsets:")
    for pair, offset in INIT_OFFSETS.items():
        print(f"  Pair {pair}: {offset}mm")

    # Save offsets to file so they persist between runs
    offset_file = os.path.join(LOG_DIR, "init_offsets.json")
    os.makedirs(LOG_DIR, exist_ok=True)
    with open(offset_file, "w") as f:
        json.dump(INIT_OFFSETS, f, indent=2)
    print(f"Offsets saved to {offset_file}")

def load_init_offsets():
    """Load and apply previously saved init offsets."""
    offset_file = os.path.join(LOG_DIR, "init_offsets.json")
    if not os.path.exists(offset_file):
        print("No saved init offsets found, using zero.")
        return
    with open(offset_file) as f:
        saved = json.load(f)
    for pair_str, offset in saved.items():
        pair = int(pair_str)
        if offset != 0.0:
            set_init_offset(pair, offset)
    print(f"Init offsets loaded: {saved}")

def apply_init_offsets(speed=5):
    """Apply all current INIT_OFFSETS to the arm."""
    for pair, offset in INIT_OFFSETS.items():
        if offset != 0.0:
            set_init_offset(pair, offset, speed=speed)

# =============================================================
# DATA LOGGING
# =============================================================

LOG_DIR   = "motion_logs"
CSV_FILE  = os.path.join(LOG_DIR, "random_sample_log.csv")
JSON_FILE = os.path.join(LOG_DIR, "random_sample_log.json")

CSV_HEADERS = [
    # Metadata
    "sample_index", "timestamp",
    # Motor info — steps + sign is what matters for steppers
    "segment", "pair_x", "pair_y",
    "direction",
    "signed_steps", # e.g. +240 or -240 (sign encodes direction)
    "active_axis",  # "x" or "y" — which pair actually moved
    # Pre-move camera
    "pre_cx", "pre_cy",
    "pre_deg_x", "pre_deg_y",
    "pre_pixel_dist",
    "pre_capture_file",
    # Post-move camera
    "post_cx", "post_cy",
    "post_deg_x", "post_deg_y",
    "post_pixel_dist",
    "post_capture_file",
    # Post-undo camera (arm returned to neutral)
    "undo_cx", "undo_cy",
    "undo_deg_x", "undo_deg_y",
    "undo_pixel_dist",
    "undo_capture_file",
    # Derived
    "delta_cx", "delta_cy",
    "delta_pixel_dist",
    "undo_delta_cx", "undo_delta_cy",
]

def _ensure_log_dir():
    os.makedirs(LOG_DIR, exist_ok=True)
    if not os.path.exists(CSV_FILE):
        with open(CSV_FILE, "w", newline="") as f:
            csv.DictWriter(f, fieldnames=CSV_HEADERS).writeheader()

def _snapshot():
    """Read current detection data from camera_stream shared state."""
    return {
        "cx":             latest_data.get("cx"),
        "cy":             latest_data.get("cy"),
        "deg_x":          latest_data.get("deg_x"),
        "deg_y":          latest_data.get("deg_y"),
        "pixel_distance": latest_data.get("pixel_distance"),
    }

def _capture_image():
    """Save annotated frame via take_picture() and return filename."""
    try:
        filename = take_picture()
        return filename
    except Exception as e:
        print(f"  [capture] Warning: {e}")
        return None

def _save_record(records, record):
    """Append record to CSV and rewrite full JSON."""
    with open(CSV_FILE, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writerow({k: record.get(k, "") for k in CSV_HEADERS})
    records.append(record)
    with open(JSON_FILE, "w") as f:
        json.dump(records, f, indent=2)

def _load_records():
    if os.path.exists(JSON_FILE):
        with open(JSON_FILE) as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return []
    return []

# =============================================================
# RANDOM SAMPLING WITH FULL DATA CAPTURE
# =============================================================

DIRECTIONS = {
    "left":  ("x", -1),
    "right": ("x", +1),
    "up":    ("y", +1),
    "down":  ("y", -1),
}

# How many steps per mm for your steppers — adjust to match printer.cfg
STEPS_PER_MM = 80

def _steps_to_mm(steps):
    return round(steps / STEPS_PER_MM, 4)

def random_sample(
    n=100,
    seg=1,
    min_steps=80,
    max_steps=480,
    speed=10,
    settle=0.8,
    both_segments=False,
):
    """
    Perform n random small movements and record everything.

    For each sample:
      1. Snapshot camera (pre-move): cx, cy, deg_x, deg_y, pixel_dist + save image
      2. Execute random antagonistic move on chosen segment
      3. Snapshot camera (post-move): same fields + save image
      4. UNDO the move (return to neutral)
      5. Snapshot camera (post-undo): verify arm returned to start
      6. Save all data to CSV + JSON

    Parameters:
        n             : number of random samples
        seg           : segment to use (1 or 2). Ignored if both_segments=True.
        min_steps     : min move in steps (default 80 = 1mm at 80 steps/mm)
        max_steps     : max move in steps (default 480 = 6mm at 80 steps/mm)
        speed         : stepper speed (mm/s)
        settle        : seconds to wait after each move before sampling
        both_segments : independently randomize both segments per sample
    """
    _ensure_log_dir()
    records = _load_records()

    print(f"\n=== RANDOM SAMPLING: {n} samples | steps=[{min_steps},{max_steps}] ===")
    print(f"  CSV  -> {CSV_FILE}")
    print(f"  JSON -> {JSON_FILE}\n")

    for i in range(n):
        ts = datetime.now().isoformat()

        if both_segments:
            for s in [1, 2]:
                direction         = random.choice(list(DIRECTIONS.keys()))
                active_axis, sign = DIRECTIONS[direction]
                steps             = random.randint(min_steps, max_steps)
                signed_steps      = sign * steps
                dist_mm           = _steps_to_mm(steps)
                x_pos             = round(sign * dist_mm, 4) if active_axis == "x" else 0.0
                y_pos             = round(sign * dist_mm, 4) if active_axis == "y" else 0.0
                x_pair            = 1 if s == 1 else 3
                y_pair            = 2 if s == 1 else 4

                print(f"  [{i+1}/{n}] seg{s} | {direction} | {signed_steps:+d} steps")
                record = _do_sample(
                    i+1, ts, s, x_pair, y_pair,
                    direction, signed_steps, active_axis,
                    x_pos, y_pos, speed, settle, records
                )
                record["sample_index"] = f"{i+1}_seg{s}"
                _save_record(records, record)
        else:
            direction         = random.choice(list(DIRECTIONS.keys()))
            active_axis, sign = DIRECTIONS[direction]
            steps             = random.randint(min_steps, max_steps)
            signed_steps      = sign * steps
            dist_mm           = _steps_to_mm(steps)
            x_pos             = round(sign * dist_mm, 4) if active_axis == "x" else 0.0
            y_pos             = round(sign * dist_mm, 4) if active_axis == "y" else 0.0
            x_pair            = 1 if seg == 1 else 3
            y_pair            = 2 if seg == 1 else 4

            print(f"  [{i+1}/{n}] seg{seg} | {direction} | {signed_steps:+d} steps")
            record = _do_sample(
                i+1, ts, seg, x_pair, y_pair,
                direction, signed_steps, active_axis,
                x_pos, y_pos, speed, settle, records
            )
            record["sample_index"] = i + 1
            _save_record(records, record)

        pre_d  = record.get("pre_pixel_dist")
        post_d = record.get("post_pixel_dist")
        undo_d = record.get("undo_pixel_dist")
        delta  = round(post_d - pre_d, 2) if pre_d and post_d else "N/A"
        print(f"    pre={pre_d}px | post={post_d}px | delta={delta}px | undo={undo_d}px\n")

    print(f"Done. {n} samples saved.")

def _do_sample(idx, ts, seg, x_pair, y_pair,
               direction, signed_steps, active_axis,
               x_pos, y_pos, speed, settle, records):
    """
    Core sample routine: pre → move → post → undo → undo_snapshot.
    """
    # --- 1. PRE-MOVE ---
    time.sleep(settle)
    pre      = _snapshot()
    pre_file = _capture_image()

    # --- 2. MOVE ---
    move_segment(seg, x_pos, y_pos, speed=speed)
    time.sleep(settle)

    # --- 3. POST-MOVE ---
    post      = _snapshot()
    post_file = _capture_image()

    # --- 4. UNDO ---
    home_pair(x_pair, speed=speed)
    home_pair(y_pair, speed=speed)
    time.sleep(settle)

    # --- 5. POST-UNDO ---
    undo      = _snapshot()
    undo_file = _capture_image()

    # --- 6. DERIVED ---
    pre_cx  = pre.get("cx")  or 0
    pre_cy  = pre.get("cy")  or 0
    post_cx = post.get("cx") or 0
    post_cy = post.get("cy") or 0
    undo_cx = undo.get("cx") or 0
    undo_cy = undo.get("cy") or 0
    pre_d   = pre.get("pixel_distance")
    post_d  = post.get("pixel_distance")

    return {
        "timestamp":        ts,
        "segment":          seg,
        "pair_x":           x_pair,
        "pair_y":           y_pair,
        "direction":        direction,
        "signed_steps":     signed_steps,
        "active_axis":      active_axis,
        # pre
        "pre_cx":           pre.get("cx"),
        "pre_cy":           pre.get("cy"),
        "pre_deg_x":        pre.get("deg_x"),
        "pre_deg_y":        pre.get("deg_y"),
        "pre_pixel_dist":   pre_d,
        "pre_capture_file": pre_file,
        # post
        "post_cx":          post.get("cx"),
        "post_cy":          post.get("cy"),
        "post_deg_x":       post.get("deg_x"),
        "post_deg_y":       post.get("deg_y"),
        "post_pixel_dist":  post_d,
        "post_capture_file": post_file,
        # undo
        "undo_cx":          undo.get("cx"),
        "undo_cy":          undo.get("cy"),
        "undo_deg_x":       undo.get("deg_x"),
        "undo_deg_y":       undo.get("deg_y"),
        "undo_pixel_dist":  undo.get("pixel_distance"),
        "undo_capture_file": undo_file,
        # derived
        "delta_cx":         round(post_cx - pre_cx, 3),
        "delta_cy":         round(post_cy - pre_cy, 3),
        "delta_pixel_dist": round(post_d - pre_d, 3) if pre_d and post_d else None,
        "undo_delta_cx":    round(undo_cx - pre_cx, 3),
        "undo_delta_cy":    round(undo_cy - pre_cy, 3),
    }

# =============================================================
# JACOBIAN ESTIMATION (scipy)
# =============================================================

def load_samples_for_jacobian(json_file=JSON_FILE):
    """
    Parse saved samples into motor input (q) and camera output (delta_y).
    q       = [signed_steps]  — signed step count (+/-), shape (N, 1)
    delta_y = [delta_cx, delta_cy]             shape (N, 2)

    The Jacobian maps: [delta_cx, delta_cy] = J @ [signed_steps]
    where signed_steps = sign * steps.
    """
    records = _load_records()
    q_list, dy_list = [], []
    for r in records:
        signed_steps = r.get("signed_steps")
        dcx          = r.get("delta_cx")
        dcy          = r.get("delta_cy")
        if None in (signed_steps, dcx, dcy):
            continue
        q_list.append([float(signed_steps)])
        dy_list.append([float(dcx), float(dcy)])
    if len(q_list) < 4:
        print(f"Not enough valid samples ({len(q_list)}) for Jacobian.")
        return None, None
    Q  = np.array(q_list,  dtype=float)
    DY = np.array(dy_list, dtype=float)
    print(f"Loaded {len(Q)} valid samples.")
    return Q, DY

def estimate_jacobian_2x2(json_file=JSON_FILE):
    """
    Estimate 2x2 Jacobian J: [delta_cx, delta_cy] = J @ [motor_x, motor_y]
    Using pseudoinverse least squares over all samples.
    """
    Q, DY = load_samples_for_jacobian(json_file)
    if Q is None:
        return None
    J = (pinv(Q) @ DY).T   # shape (2, 2)
    print("\n=== 2x2 Jacobian ===")
    print(f"  J =\n{J}")
    print(f"  1mm motorX → camera ({J[0,0]:.3f}px, {J[1,0]:.3f}px)")
    print(f"  1mm motorY → camera ({J[0,1]:.3f}px, {J[1,1]:.3f}px)")
    return J

def estimate_jacobian_full(json_file=JSON_FILE):
    """
    Estimate full 2x4 Jacobian across both segments.
    q = [x1, y1, x2, y2], output = [delta_cx, delta_cy]
    """
    records = _load_records()
    from collections import defaultdict
    groups = defaultdict(dict)
    for r in records:
        idx = str(r.get("sample_index", ""))
        seg = r.get("segment", 1)
        groups[idx][seg] = r

    q_list, dy_list = [], []
    for idx, segs in groups.items():
        r1 = segs.get(1, {})
        r2 = segs.get(2, {})
        x1 = float(r1.get("motor_x_pos", 0) or 0)
        y1 = float(r1.get("motor_y_pos", 0) or 0)
        x2 = float(r2.get("motor_x_pos", 0) or 0)
        y2 = float(r2.get("motor_y_pos", 0) or 0)
        r  = r1 if r1 else r2
        dcx = r.get("delta_cx")
        dcy = r.get("delta_cy")
        if None in (dcx, dcy):
            continue
        q_list.append([x1, y1, x2, y2])
        dy_list.append([float(dcx), float(dcy)])

    if len(q_list) < 5:
        print(f"Not enough samples ({len(q_list)}) for 2x4 Jacobian.")
        return None

    Q  = np.array(q_list,  dtype=float)  # (N, 4)
    DY = np.array(dy_list, dtype=float)  # (N, 2)
    J  = (pinv(Q) @ DY).T                # (2, 4)

    print("\n=== Full 2x4 Jacobian ===")
    print(f"  J =\n{J}")
    print("  Columns: [seg1_x, seg1_y, seg2_x, seg2_y]")
    print("  Rows:    [delta_cam_x, delta_cam_y]")
    return J

def compute_control(J, error_x, error_y, alpha=0.1):
    """
    Compute motor command from pixel error using damped pseudo-inverse.
    alpha: Tikhonov damping (increase if commands blow up).
    Returns q_cmd as a flat numpy array.
    """
    target = np.array([[error_x], [error_y]], dtype=float)
    JJT    = J @ J.T
    J_pinv = J.T @ np.linalg.inv(JJT + alpha**2 * np.eye(JJT.shape[0]))
    q_cmd  = (J_pinv @ target).flatten()
    print(f"  Target error: ({error_x:.1f}px, {error_y:.1f}px)")
    print(f"  Motor command: {np.round(q_cmd, 3)}")
    return q_cmd

def save_jacobian(J, filename):
    path = os.path.join(LOG_DIR, filename)
    os.makedirs(LOG_DIR, exist_ok=True)
    np.save(path, J)
    print(f"Jacobian saved → {path}")

def load_jacobian(filename):
    path = os.path.join(LOG_DIR, filename)
    if not os.path.exists(path):
        print(f"No Jacobian found at {path}")
        return None
    J = np.load(path)
    print(f"Jacobian loaded:\n{J}")
    return J

# =============================================================
# MOTION DEMOS
# =============================================================

def sweep_all_pairs(amplitude=10, speed=15, delay=0.5):
    print("Sweeping all 4 pairs...")
    for pair in PAIR_MAP:
        move_pair(pair,  amplitude, speed); time.sleep(delay)
        move_pair(pair, -amplitude, speed); time.sleep(delay)
        home_pair(pair, speed);             time.sleep(delay)

def circle_segment(seg=1, radius=8, steps=36, speed=25):
    print(f"Circle on segment {seg}")
    for i in range(steps + 1):
        angle = (2 * math.pi * i) / steps
        move_segment(seg, round(radius * math.cos(angle), 2),
                         round(radius * math.sin(angle), 2), speed=speed)
        time.sleep(0.05)

def figure8(radius=8, steps=72, speed=25):
    print("Figure-8 both segments")
    for i in range(steps + 1):
        a = (2 * math.pi * i) / steps
        move_all(round(radius * math.sin(a), 2),
                 round(radius * math.sin(2*a) / 2, 2),
                 round(-radius * math.sin(a), 2),
                 round(-radius * math.sin(2*a) / 2, 2), speed=speed)
        time.sleep(0.05)

def wave_motion(amplitude=10, cycles=2, steps_per_cycle=20, speed=20):
    print("Wave motion")
    total = cycles * steps_per_cycle
    offset = math.pi / 2
    for i in range(total + 1):
        t = (2 * math.pi * i) / steps_per_cycle
        move_all(round(amplitude * math.sin(t), 2),
                 round(amplitude * math.cos(t), 2),
                 round(amplitude * math.sin(t - offset), 2),
                 round(amplitude * math.cos(t - offset), 2), speed=speed)
        time.sleep(0.05)

def ml_track(error_x, error_y, gain=0.15, speed=20):
    """Drop-in for YOLO tracking: drives both segments toward target."""
    pos_x = round(error_x * gain, 2)
    pos_y = round(error_y * gain, 2)
    move_all(pos_x, pos_y, pos_x * 0.5, pos_y * 0.5, speed=speed)

# =============================================================
# MAIN
# =============================================================

if __name__ == "__main__":
    enable_all()
    time.sleep(0.5)

    # --- Optional: fine-tune arm init position ---
    # tune_init_interactive()   # uncomment for manual CLI tuning
    # load_init_offsets()       # uncomment to restore saved offsets

    # -------------------------------------------------------
    # PHASE 1: Collect 100 samples (50 per segment)
    # -------------------------------------------------------
    print("\n=== PHASE 1: Data Collection (100 samples) ===")

    random_sample(
        n=50,
        seg=1,
        min_dist=1.0,
        max_dist=6.0,
        speed=10,
        settle=0.8,
    )
    random_sample(
        n=50,
        seg=2,
        min_dist=1.0,
        max_dist=6.0,
        speed=10,
        settle=0.8,
    )

    home_all()
    time.sleep(1)

    # -------------------------------------------------------
    # PHASE 2: Estimate Jacobian
    # -------------------------------------------------------
    print("\n=== PHASE 2: Jacobian Estimation ===")

    J2 = estimate_jacobian_2x2()
    if J2 is not None:
        save_jacobian(J2, "jacobian_2x2.npy")

    J4 = estimate_jacobian_full()
    if J4 is not None:
        save_jacobian(J4, "jacobian_2x4.npy")

    # -------------------------------------------------------
    # PHASE 3: Demo pseudo-inverse control
    # -------------------------------------------------------
    if J4 is not None:
        print("\n=== PHASE 3: Control Demo (flower 30px right, 20px up) ===")
        q = compute_control(J4, error_x=30, error_y=-20)
        # Uncomment to actually execute:
        # move_all(q[0], q[1], q[2], q[3])

    print("\nAll done. Disabling steppers.")
    disable_all()
