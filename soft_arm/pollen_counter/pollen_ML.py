import cv2
import numpy as np
import os
import matplotlib.pyplot as plt
from pathlib import Path
from pillow_heif import register_heif_opener
from PIL import Image

register_heif_opener()

# =========================
# CONFIG
# =========================

IMAGE_DIR_1  = r"C:\Users\vihan\OneDrive\Desktop\pollen_swatches"
OUTPUT_DIR_1 = r"C:\Users\vihan\OneDrive\Desktop\pollen_results"

IMAGE_DIR_2  = r"C:\Users\vihan\OneDrive\Desktop\pollen_swatches2"
OUTPUT_DIR_2 = r"C:\Users\vihan\OneDrive\Desktop\pollen_results2"

os.makedirs(OUTPUT_DIR_1, exist_ok=True)
os.makedirs(OUTPUT_DIR_2, exist_ok=True)

# tune these separately using tune_hsv_all(IMAGE_DIR_1) and tune_hsv_all(IMAGE_DIR_2)
YELLOW_LOWER_1 = np.array([15,  40,  40])
YELLOW_UPPER_1 = np.array([45, 255, 255])

YELLOW_LOWER_2 = np.array([15,  40,  40])
YELLOW_UPPER_2 = np.array([45, 255, 255])

CLAHE_CLIP       = 3.0
CLAHE_GRID       = (8, 8)
TAPE_SIZE_MM_MIN = 0.8
TAPE_SIZE_MM_MAX = 1.2
TAPE_SIZE_MM     = (TAPE_SIZE_MM_MIN + TAPE_SIZE_MM_MAX) / 2

DEP_COLOR  = '#ffdc68'
COL_COLOR  = '#1fd7d7'
MEAN_COLOR = '#37474F'

# =========================
# HEIC CONVERSION
# =========================

def convert_heic_to_jpg(image_dir):
    converted = 0
    for heic in list(Path(image_dir).glob("*.heic")) + list(Path(image_dir).glob("*.HEIC")):
        jpg_path = heic.with_suffix(".jpg")
        if not jpg_path.exists():
            img = Image.open(heic)
            img.save(jpg_path, "JPEG", quality=95)
            print(f"  Converted: {heic.name}")
            converted += 1
    print(f"  Converted {converted} HEIC files.\n" if converted else "  No new HEIC files.\n")

# =========================
# CORE FUNCTIONS
# =========================

def boost_contrast(img):
    lab     = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe   = cv2.createCLAHE(clipLimit=CLAHE_CLIP, tileGridSize=CLAHE_GRID)
    l       = clahe.apply(l)
    return cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2BGR)

def detect_tape_region(img):
    gray      = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    _, thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    kernel    = cv2.getStructuringElement(cv2.MORPH_RECT, (20, 20))
    closed    = cv2.morphologyEx(thresh, cv2.MORPH_CLOSE, kernel)
    opened    = cv2.morphologyEx(closed,  cv2.MORPH_OPEN,  kernel)
    contours, _ = cv2.findContours(opened, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

    if not contours:
        print("  Warning: tape not detected, using full image.")
        return np.ones(img.shape[:2], dtype=np.uint8) * 255, None

    largest   = max(contours, key=cv2.contourArea)
    img_area  = img.shape[0] * img.shape[1]
    tape_area = cv2.contourArea(largest)

    if tape_area < img_area * 0.05:
        print("  Warning: detected region too small, using full image.")
        return np.ones(img.shape[:2], dtype=np.uint8) * 255, None

    mask = np.zeros(img.shape[:2], dtype=np.uint8)
    cv2.drawContours(mask, [largest], -1, 255, -1)
    return mask, largest

def compute_px_per_mm(contour, tape_size_mm):
    if contour is None:
        return None
    x, y, w, h = cv2.boundingRect(contour)
    avg_side_px = (w + h) / 2
    return avg_side_px / tape_size_mm

def compute_area_mm2(pollen_px, contour, tape_size_mm):
    px_per_mm = compute_px_per_mm(contour, tape_size_mm)
    if px_per_mm and px_per_mm > 0:
        return pollen_px / (px_per_mm ** 2)
    return None

def detect_pollen(img, tape_mask, yellow_lower, yellow_upper):
    enhanced    = boost_contrast(img)
    hsv         = cv2.cvtColor(enhanced, cv2.COLOR_BGR2HSV)
    pollen_mask = cv2.inRange(hsv, yellow_lower, yellow_upper)
    pollen_mask = cv2.bitwise_and(pollen_mask, tape_mask)
    kernel      = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    pollen_mask = cv2.morphologyEx(pollen_mask, cv2.MORPH_OPEN,   kernel, iterations=1)
    pollen_mask = cv2.morphologyEx(pollen_mask, cv2.MORPH_DILATE, kernel, iterations=1)
    return pollen_mask

def analyze_swatch(image_path, yellow_lower, yellow_upper):
    img = cv2.imread(str(image_path))
    if img is None:
        print(f"  Could not load {image_path}")
        return None

    h, w = img.shape[:2]
    if max(h, w) > 2000:
        scale = 2000 / max(h, w)
        img   = cv2.resize(img, (int(w * scale), int(h * scale)))

    tape_mask, contour = detect_tape_region(img)
    pollen_mask        = detect_pollen(img, tape_mask, yellow_lower, yellow_upper)

    tape_area_px   = cv2.countNonZero(tape_mask)
    pollen_area_px = cv2.countNonZero(pollen_mask)
    coverage_pct   = (pollen_area_px / tape_area_px * 100) if tape_area_px > 0 else 0

    pollen_area_mm2     = compute_area_mm2(pollen_area_px, contour, TAPE_SIZE_MM)
    tape_area_mm2       = compute_area_mm2(tape_area_px,   contour, TAPE_SIZE_MM)
    pollen_area_mm2_min = compute_area_mm2(pollen_area_px, contour, TAPE_SIZE_MM_MAX)
    pollen_area_mm2_max = compute_area_mm2(pollen_area_px, contour, TAPE_SIZE_MM_MIN)

    annotated      = img.copy()
    tape_overlay   = np.zeros_like(img)
    tape_overlay[tape_mask > 0] = [0, 60, 0]
    annotated      = cv2.addWeighted(annotated, 1.0, tape_overlay,   0.3, 0)
    pollen_overlay = np.zeros_like(img)
    pollen_overlay[pollen_mask > 0] = [0, 0, 255]
    annotated      = cv2.addWeighted(annotated, 1.0, pollen_overlay, 0.6, 0)

    mm2_str = f"{pollen_area_mm2:.4f} mm2" if pollen_area_mm2 else "N/A"
    cv2.putText(annotated, f"Coverage: {coverage_pct:.2f}%  |  Pollen: {mm2_str}",
                (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 255), 2)
    cv2.putText(annotated, f"Tape: {tape_area_mm2:.3f} mm2" if tape_area_mm2 else "Tape: N/A",
                (20, 75), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (200, 200, 200), 2)

    return {
        "file":                image_path.name,
        "tape_area_px":        tape_area_px,
        "pollen_px":           pollen_area_px,
        "coverage_pct":        round(coverage_pct,        3),
        "tape_area_mm2":       round(tape_area_mm2,       4) if tape_area_mm2       else None,
        "pollen_area_mm2":     round(pollen_area_mm2,     4) if pollen_area_mm2     else None,
        "pollen_area_mm2_min": round(pollen_area_mm2_min, 4) if pollen_area_mm2_min else None,
        "pollen_area_mm2_max": round(pollen_area_mm2_max, 4) if pollen_area_mm2_max else None,
        "img_orig":            img,
        "img_annotated":       annotated,
        "tape_mask":           tape_mask,
        "pollen_mask":         pollen_mask,
    }

# =========================
# HSV TUNER
# =========================

def tune_hsv_all(image_dir, yellow_lower, yellow_upper, label=""):
    """
    Cycles through all images. Press N for next, Q to quit and print values.
    """
    image_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']
    paths = sorted([p for p in Path(image_dir).iterdir()
                    if p.suffix.lower() in image_extensions])

    if not paths:
        print("No images found to tune.")
        return

    hl, hh = yellow_lower[0], yellow_upper[0]
    sl, sh = yellow_lower[1], yellow_upper[1]
    vl, vh = yellow_lower[2], yellow_upper[2]

    win = f"Tune HSV {label} — N=next  Q=quit+save"
    cv2.namedWindow(win)
    cv2.createTrackbar("H low",  win, hl, 179, lambda x: None)
    cv2.createTrackbar("H high", win, hh, 179, lambda x: None)
    cv2.createTrackbar("S low",  win, sl, 255, lambda x: None)
    cv2.createTrackbar("S high", win, sh, 255, lambda x: None)
    cv2.createTrackbar("V low",  win, vl, 255, lambda x: None)
    cv2.createTrackbar("V high", win, vh, 255, lambda x: None)

    for i, path in enumerate(paths):
        img = cv2.imread(str(path))
        if img is None:
            continue
        hh2, ww2 = img.shape[:2]
        if max(hh2, ww2) > 1200:
            scale = 1200 / max(hh2, ww2)
            img   = cv2.resize(img, (int(ww2 * scale), int(hh2 * scale)))
        enhanced = boost_contrast(img)
        hsv      = cv2.cvtColor(enhanced, cv2.COLOR_BGR2HSV)
        print(f"[{label}] Image {i+1}/{len(paths)}: {path.name} — N=next  Q=finish")

        while True:
            hl = cv2.getTrackbarPos("H low",  win)
            hh = cv2.getTrackbarPos("H high", win)
            sl = cv2.getTrackbarPos("S low",  win)
            sh = cv2.getTrackbarPos("S high", win)
            vl = cv2.getTrackbarPos("V low",  win)
            vh = cv2.getTrackbarPos("V high", win)
            mask = cv2.inRange(hsv, np.array([hl, sl, vl]), np.array([hh, sh, vh]))
            cv2.imshow(win, mask)
            cv2.imshow(f"Original {label}", enhanced)
            key = cv2.waitKey(1) & 0xFF
            if key == ord('n'):
                break
            if key == ord('q'):
                cv2.destroyAllWindows()
                print(f"\n[{label}] Copy these into CONFIG:")
                print(f"YELLOW_LOWER_{label} = np.array([{hl}, {sl}, {vl}])")
                print(f"YELLOW_UPPER_{label} = np.array([{hh}, {sh}, {vh}])")
                return

    cv2.destroyAllWindows()
    print(f"\n[{label}] Copy these into CONFIG:")
    print(f"YELLOW_LOWER_{label} = np.array([{hl}, {sl}, {vl}])")
    print(f"YELLOW_UPPER_{label} = np.array([{hh}, {sh}, {vh}])")

# =========================
# PROCESS ONE FOLDER
# =========================

def process_folder(image_dir, output_dir, label, yellow_lower, yellow_upper):
    print(f"\n{'='*55}")
    print(f"Processing {label}: {image_dir}")
    print(f"{'='*55}")

    convert_heic_to_jpg(image_dir)

    image_extensions = ['.jpg', '.jpeg', '.png', '.bmp', '.tiff']
    image_paths = sorted([
        p for p in Path(image_dir).iterdir()
        if p.suffix.lower() in image_extensions
    ])

    if not image_paths:
        print(f"No images found in {image_dir}")
        return []

    print(f"Found {len(image_paths)} images\n")
    results = []

    for path in image_paths:
        print(f"  {path.name}")
        result = analyze_swatch(path, yellow_lower, yellow_upper)
        if result is None:
            continue
        results.append(result)
        mm2_str = f"{result['pollen_area_mm2']:.4f} mm2" if result['pollen_area_mm2'] else "N/A"
        print(f"    Coverage: {result['coverage_pct']:.2f}%  |  Pollen area: {mm2_str}")

        cv2.imwrite(
            str(Path(output_dir) / f"annotated_{path.stem}.jpg"),
            result["img_annotated"]
        )

        fig, axes = plt.subplots(1, 3, figsize=(15, 5))
        fig.suptitle(f"[{label}] {path.name}  |  Coverage: {result['coverage_pct']:.2f}%",
                     fontsize=12, fontweight='bold')
        axes[0].imshow(cv2.cvtColor(result["img_orig"],                 cv2.COLOR_BGR2RGB))
        axes[0].set_title("Original");              axes[0].axis('off')
        axes[1].imshow(cv2.cvtColor(boost_contrast(result["img_orig"]), cv2.COLOR_BGR2RGB))
        axes[1].set_title("Contrast Boosted");      axes[1].axis('off')
        axes[2].imshow(cv2.cvtColor(result["img_annotated"],            cv2.COLOR_BGR2RGB))
        axes[2].set_title("Pollen Detected (red)"); axes[2].axis('off')
        plt.tight_layout()
        plt.savefig(str(Path(output_dir) / f"analysis_{path.stem}.png"), dpi=150)
        plt.close()

    return results

# =========================
# SUMMARY STATS
# =========================

def print_stats(label, results):
    coverages = [r["coverage_pct"]    for r in results]
    areas     = [r["pollen_area_mm2"] for r in results if r["pollen_area_mm2"] is not None]

    print(f"\n{'='*55}")
    print(f"SUMMARY — {label}  ({len(results)} swatches)")
    print(f"{'='*55}")
    for r in results:
        mm2_str = f"{r['pollen_area_mm2']:.4f} mm2" if r["pollen_area_mm2"] else "N/A"
        err_str = (f"  [{r['pollen_area_mm2_min']:.4f} — {r['pollen_area_mm2_max']:.4f}]"
                   if r["pollen_area_mm2_min"] else "")
        print(f"  {r['file']:<30} {r['coverage_pct']:>7.2f}%   {mm2_str}{err_str}")
    print(f"{'-'*55}")
    print(f"  Coverage  — Mean: {np.mean(coverages):.2f}%   SD: {np.std(coverages):.2f}%"
          f"   Min: {np.min(coverages):.2f}%   Max: {np.max(coverages):.2f}%")
    if areas:
        print(f"  Pollen area — Mean: {np.mean(areas):.4f} mm2   SD: {np.std(areas):.4f} mm2"
              f"   Min: {np.min(areas):.4f} mm2   Max: {np.max(areas):.4f} mm2")
    return coverages, areas

# =========================
# HISTOGRAMS
# =========================

def area_histogram_with_error(ax, areas, areas_min, areas_max, color, title):
    if not areas:
        ax.set_visible(False)
        return

    bins          = np.linspace(min(areas_min), max(areas_max), 10)
    counts, edges = np.histogram(areas, bins=bins)
    centers       = (edges[:-1] + edges[1:]) / 2
    width         = (edges[1] - edges[0]) * 0.8

    err_lo = [abs(c - lo) for c, lo in zip(areas, areas_min)]
    err_hi = [abs(hi - c) for c, hi in zip(areas, areas_max)]
    mean_val    = np.mean(areas)
    mean_err_lo = np.mean(err_lo)
    mean_err_hi = np.mean(err_hi)

    ax.bar(centers, counts, width=width, color=color, edgecolor='white', alpha=0.9, zorder=2)
    ax.axvline(mean_val, color=MEAN_COLOR, linestyle='--', linewidth=1.8,
               label=f'mean = {mean_val:.4f} mm2')
    ax.errorbar(mean_val, max(counts) * 0.85,
                xerr=[[mean_err_lo], [mean_err_hi]],
                fmt='none', color=MEAN_COLOR, capsize=6, linewidth=2,
                label=f'error [{mean_val-mean_err_lo:.4f}, {mean_val+mean_err_hi:.4f}] mm2')
    ax.set_title(title, fontweight='bold')
    ax.set_xlabel("Area (mm²)")
    ax.set_ylabel("Count")
    ax.legend(fontsize=8)

def plot_histograms(results1, results2):
    coverages1 = [r["coverage_pct"] for r in results1]
    coverages2 = [r["coverage_pct"] for r in results2]

    areas1     = [r["pollen_area_mm2"]     for r in results1 if r["pollen_area_mm2"]     is not None]
    areas1_min = [r["pollen_area_mm2_min"] for r in results1 if r["pollen_area_mm2_min"] is not None]
    areas1_max = [r["pollen_area_mm2_max"] for r in results1 if r["pollen_area_mm2_max"] is not None]

    areas2     = [r["pollen_area_mm2"]     for r in results2 if r["pollen_area_mm2"]     is not None]
    areas2_min = [r["pollen_area_mm2_min"] for r in results2 if r["pollen_area_mm2_min"] is not None]
    areas2_max = [r["pollen_area_mm2_max"] for r in results2 if r["pollen_area_mm2_max"] is not None]

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle("Pollen Transfer Analysis", fontsize=14, fontweight='bold')

    # row 0 — coverage histograms
    axes[0, 0].hist(coverages1, bins=8, color=DEP_COLOR, edgecolor='white', alpha=0.9)
    axes[0, 0].axvline(np.mean(coverages1), color=MEAN_COLOR, linestyle='--', linewidth=1.8,
                       label=f'mean = {np.mean(coverages1):.2f}%')
    axes[0, 0].set_title("Deposition Coverage (%)\n(brush to flower)", fontweight='bold')
    axes[0, 0].set_xlabel("Coverage (%)")
    axes[0, 0].set_ylabel("Count")
    axes[0, 0].legend(fontsize=9)

    axes[0, 1].hist(coverages2, bins=8, color=COL_COLOR, edgecolor='white', alpha=0.9)
    axes[0, 1].axvline(np.mean(coverages2), color=MEAN_COLOR, linestyle='--', linewidth=1.8,
                       label=f'mean = {np.mean(coverages2):.2f}%')
    axes[0, 1].set_title("Collection Coverage (%)\n(flower to brush)", fontweight='bold')
    axes[0, 1].set_xlabel("Coverage (%)")
    axes[0, 1].set_ylabel("Count")
    axes[0, 1].legend(fontsize=9)

    # row 1 — area histograms with error
    area_histogram_with_error(
        axes[1, 0], areas1, areas1_min, areas1_max, DEP_COLOR,
        "Deposition Pollen Area (mm²)\n(brush to flower)"
    )
    area_histogram_with_error(
        axes[1, 1], areas2, areas2_min, areas2_max, COL_COLOR,
        "Collection Pollen Area (mm²)\n(flower to brush)"
    )

    plt.tight_layout()
    out = str(Path(OUTPUT_DIR_1).parent / "pollen_histograms.png")
    plt.savefig(out, dpi=150)
    plt.show()
    print(f"Saved: {out}")

# =========================
# MAIN
# =========================

# STEP 1: tune folder 1 — uncomment, run, paste values into YELLOW_LOWER_1/UPPER_1, recomment
#tune_hsv_all(IMAGE_DIR_1, YELLOW_LOWER_1, YELLOW_UPPER_1, label="1")

# STEP 2: tune folder 2 — uncomment, run, paste values into YELLOW_LOWER_2/UPPER_2, recomment
tune_hsv_all(IMAGE_DIR_2, YELLOW_LOWER_2, YELLOW_UPPER_2, label="2")

# STEP 3: run full analysis
results1 = process_folder(IMAGE_DIR_1, OUTPUT_DIR_1, "DEPOSITION", YELLOW_LOWER_1, YELLOW_UPPER_1)
results2 = process_folder(IMAGE_DIR_2, OUTPUT_DIR_2, "COLLECTION", YELLOW_LOWER_2, YELLOW_UPPER_2)

if results1:
    coverages1, areas1 = print_stats("DEPOSITION", results1)

if results2:
    coverages2, areas2 = print_stats("COLLECTION", results2)

if results1 and results2:
    plot_histograms(results1, results2)