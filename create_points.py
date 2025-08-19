import numpy as np
from PIL import Image
import math
import time
from numba import jit
from scipy.ndimage import map_coordinates
import concurrent.futures
from functools import lru_cache
from collections import deque

# Constants
PINS = 240
MIN_DISTANCE = 30
MAX_LINES = 4000
LINE_WEIGHT = 30

# Global variables
IMG_WIDTH = 500
IMG_HEIGHT = 500
IMG_SIZE_SQ = 250000

pin_coords = np.zeros((PINS, 2), dtype=np.int32)
source_image = np.array([])

@lru_cache(maxsize=PINS * PINS // 2)
def get_line_pixels_cached_args(pin1, pin2, img_w, img_h, pin_coords_tuple):
    """Helper wrapper so cache key depends on image size and pin positions.
    We store pin_coords as a tuple to include it in the cache key (immutable).
    This avoids returning stale indices when the image or pin layout changes.
    """
    # reconstruct local pin coords from tuple
    x0, y0 = pin_coords_tuple[2 * pin1], pin_coords_tuple[2 * pin1 + 1]
    x1, y1 = pin_coords_tuple[2 * pin2], pin_coords_tuple[2 * pin2 + 1]

    # call the pure bresenham routine
    points = bresenham_line(int(x0), int(y0), int(x1), int(y1))

    # Convert to 1D indices, filtering out of bounds
    indices = []
    for x, y in points:
        if 0 <= x < img_w and 0 <= y < img_h:
            indices.append(y * img_w + x)

    return np.array(indices, dtype=np.int32)


def import_picture_and_get_pixel_array(path="./image.jpg", max_size=800):
    """Import image and convert to pixel array - clears caches when dims change."""
    global IMG_WIDTH, IMG_HEIGHT, IMG_SIZE_SQ, source_image

    img = Image.open(path)

    # Resize if image is too large
    if max(img.size) > max_size:
        img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)

    # Convert to grayscale
    if img.mode != 'L':
        img = img.convert('L')

    # Update dimensions
    IMG_WIDTH, IMG_HEIGHT = img.size
    IMG_SIZE_SQ = IMG_WIDTH * IMG_HEIGHT

    # Convert to numpy array (flattened)
    source_image = np.array(img, dtype=np.float64).flatten()

    return source_image


def calculate_pin_coords():
    """Calculate coordinates for pins around a circle and clear caches."""
    global pin_coords

    center_x = IMG_WIDTH / 2.0
    center_y = IMG_HEIGHT / 2.0
    radius = min(IMG_WIDTH, IMG_HEIGHT) / 2.0 - 1.0

    angles = np.linspace(0, 2 * np.pi, PINS, endpoint=False)
    xs = np.floor(center_x + radius * np.cos(angles)).astype(np.int32)
    ys = np.floor(center_y + radius * np.sin(angles)).astype(np.int32)

    pin_coords[:, 0] = xs
    pin_coords[:, 1] = ys

    # Clear lru cache by design: get_line_pixels_cached_args cache depends on image size
    # and pin positions, but to be safe we simply clear it here.
    try:
        get_line_pixels_cached_args.cache_clear()
    except Exception:
        pass


def bresenham_line(x0, y0, x1, y1):
    """Pure-Python Bresenham line (returns list of (x,y)).
    Kept simple and robust so it works with/without Numba.
    """
    points = []

    x0 = int(x0)
    y0 = int(y0)
    x1 = int(x1)
    y1 = int(y1)

    dx = abs(x1 - x0)
    dy = abs(y1 - y0)

    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1

    err = dx - dy

    while True:
        points.append((x0, y0))
        if x0 == x1 and y0 == y1:
            break
        e2 = 2 * err
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy

    return points


@jit(nopython=True)
def calculate_line_error_fast(error, indices):
    """Fast line error calculation with Numba."""
    total = 0.0
    for idx in indices:
        if 0 <= idx < error.shape[0]:
            total += error[idx]
    return total


@jit(nopython=True)
def update_error_fast(error, indices, weight):
    """Fast error update with Numba."""
    for idx in indices:
        if 0 <= idx < error.shape[0]:
            error[idx] -= weight


def precalculate_all_potential_lines():
    """Precalculate all potential lines between pins (just warms cache)."""
    pairs = []
    for i in range(PINS):
        for j in range(i + MIN_DISTANCE, PINS):
            pairs.append((i, j))

    # Build a tuple of pin coords to make the cache key deterministic (immutable)
    pin_coords_tuple = tuple(pin_coords.flatten().tolist())

    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(get_line_pixels_cached_args, i, j, IMG_WIDTH, IMG_HEIGHT, pin_coords_tuple)
                   for i, j in pairs]
        concurrent.futures.wait(futures)


def calculate_lines():
    """Main algorithm to calculate the line sequence."""
    error = 255.0 - source_image.copy()

    line_sequence = [0]
    current_pin = 0

    # Use both a deque (FIFO) and a set to track recently used pins efficiently
    max_last_pins = 20
    last_queue = deque(maxlen=max_last_pins)
    last_set = set()

    # Pre-calculate candidates offsets
    valid_offsets = list(range(MIN_DISTANCE, PINS - MIN_DISTANCE))

    for line_num in range(MAX_LINES):
        best_pin = -1
        max_err = 0.0
        best_indices = None

        candidates = []
        for offset in valid_offsets:
            test_pin = (current_pin + offset) % PINS
            if test_pin in last_set:
                continue
            candidates.append(test_pin)

        if not candidates:
            break

        # Create immutable pin coords tuple once to use in cache key
        pin_coords_tuple = tuple(pin_coords.flatten().tolist())

        for test_pin in candidates:
            a, b = min(current_pin, test_pin), max(current_pin, test_pin)
            indices = get_line_pixels_cached_args(a, b, IMG_WIDTH, IMG_HEIGHT, pin_coords_tuple)
            # If indices is empty, skip
            if indices.size == 0:
                continue

            line_err = calculate_line_error_fast(error, indices)

            if line_err > max_err:
                max_err = line_err
                best_pin = test_pin
                best_indices = indices

        if best_pin == -1 or best_indices is None:
            break

        line_sequence.append(best_pin)
        update_error_fast(error, best_indices, LINE_WEIGHT)

        # update recent pins (FIFO + set)
        last_queue.append(best_pin)
        last_set.add(best_pin)
        if len(last_queue) == last_queue.maxlen:
            # ensure set stays in sync (deque auto pops oldest)
            while len(last_set) > len(last_queue):
                # this is just a safety net; normally sizes match
                last_set.pop()

        current_pin = best_pin

    return line_sequence


def main(image_path="./image.jpg"):
    global source_image

    start_time = time.time()

    source_image = import_picture_and_get_pixel_array(image_path)
    calculate_pin_coords()
    precalculate_all_potential_lines()

    line_sequence = calculate_lines()

    end_time = time.time()
    # print(f"Elapsed: {end_time - start_time:.2f}s")

    return line_sequence


if __name__ == "__main__":
    seq = main()
    print(f"Computed {len(seq)} lines")