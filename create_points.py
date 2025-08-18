import numpy as np
from PIL import Image
import math
import time
from numba import jit, prange
from scipy.ndimage import map_coordinates
import concurrent.futures
from functools import lru_cache

# Constants
PINS = 240
MIN_DISTANCE = 30
MAX_LINES = 4000
LINE_WEIGHT = 30

# Global variables
IMG_WIDTH = 500
IMG_HEIGHT = 500
IMG_SIZE_SQ = 250000

pin_coords = np.zeros((PINS, 2), dtype=np.float64)
source_image = np.array([])
line_cache = {}  # Dictionary for faster lookups
line_indices = {}  # Precomputed pixel indices for each line

def import_picture_and_get_pixel_array():
    """Import image and convert to pixel array - OPTIMIZED"""
    global IMG_WIDTH, IMG_HEIGHT, IMG_SIZE_SQ, source_image
    
    # Load image and resize if too large (optimization)
    img = Image.open("./image.jpg")
    
    # Resize if image is too large for faster processing
    max_size = 800
    if max(img.size) > max_size:
        img.thumbnail((max_size, max_size), Image.Resampling.LANCZOS)
    
    # Convert to grayscale if needed
    if img.mode != 'L':
        img = img.convert('L')
    
    # Update dimensions
    IMG_WIDTH, IMG_HEIGHT = img.size
    IMG_SIZE_SQ = IMG_WIDTH * IMG_HEIGHT
    
    # print(f"Image size: {IMG_WIDTH} x {IMG_HEIGHT}")
    # print(f"Pixels loaded: {IMG_SIZE_SQ}")
    
    # Convert to numpy array (faster than manual conversion)
    source_image = np.array(img, dtype=np.float64).flatten()
    
    return source_image

def calculate_pin_coords():
    """Calculate coordinates for pins around a circle - OPTIMIZED"""
    global pin_coords
    
    center_x = IMG_WIDTH / 2
    center_y = IMG_HEIGHT / 2
    radius = min(IMG_WIDTH, IMG_HEIGHT) / 2 - 1
    
    # Vectorized calculation using numpy
    angles = np.linspace(0, 2 * np.pi, PINS, endpoint=False)
    pin_coords[:, 0] = np.floor(center_x + radius * np.cos(angles))
    pin_coords[:, 1] = np.floor(center_y + radius * np.sin(angles))

@jit(nopython=True)
def bresenham_line(x0, y0, x1, y1):
    """Fast Bresenham line algorithm with Numba JIT compilation"""
    points = []
    
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    
    err = dx - dy
    
    while True:
        points.append((int(x0), int(y0)))
        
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

@lru_cache(maxsize=PINS*PINS//2)
def get_line_pixels(pin1, pin2):
    """Get pixel indices for a line between two pins - CACHED"""
    x0, y0 = pin_coords[pin1]
    x1, y1 = pin_coords[pin2]
    
    points = bresenham_line(x0, y0, x1, y1)
    
    # Convert to 1D indices, filtering out of bounds
    indices = []
    for x, y in points:
        if 0 <= x < IMG_WIDTH and 0 <= y < IMG_HEIGHT:
            indices.append(y * IMG_WIDTH + x)
    
    return np.array(indices, dtype=np.int32)

def precalculate_all_potential_lines():
    """Precalculate all potential lines between pins - OPTIMIZED"""
    # print("Precalculating lines with parallel processing...")
    
    # Use parallel processing for line calculation
    pairs = []
    for i in range(PINS):
        for j in range(i + MIN_DISTANCE, PINS):
            pairs.append((i, j))
    
    # Pre-cache all line calculations
    with concurrent.futures.ThreadPoolExecutor() as executor:
        futures = [executor.submit(get_line_pixels, i, j) for i, j in pairs]
        concurrent.futures.wait(futures)

@jit(nopython=True)
def calculate_line_error_fast(error, indices):
    """Fast line error calculation with Numba"""
    total = 0.0
    for idx in indices:
        if 0 <= idx < len(error):
            total += error[idx]
    return total

@jit(nopython=True)
def update_error_fast(error, indices, weight):
    """Fast error update with Numba"""
    for idx in indices:
        if 0 <= idx < len(error):
            error[idx] -= weight

def calculate_lines():
    """Main algorithm to calculate the line sequence - HIGHLY OPTIMIZED"""
    # print("Drawing Lines with optimizations...")
    
    # Initialize error array (vectorized operation)
    error = 255.0 - source_image.copy()
    
    line_sequence = [0]
    current_pin = 0
    last_pins = set()  # Use set for O(1) lookup instead of list
    max_last_pins = 20
    
    # Pre-calculate valid pin offsets
    valid_offsets = list(range(MIN_DISTANCE, PINS - MIN_DISTANCE))
    
    for line_num in range(MAX_LINES):
        best_pin = -1
        max_err = 0.0
        best_indices = None
        
        # Vectorized approach: try multiple pins at once when possible
        candidates = []
        for offset in valid_offsets:
            test_pin = (current_pin + offset) % PINS
            
            # Skip if pin was used recently
            if test_pin in last_pins:
                continue
                
            candidates.append(test_pin)
        
        # Batch process candidates
        if not candidates:
            # print(f"No valid candidates at line {line_num}")
            break
            
        # Find best candidate
        for test_pin in candidates:
            indices = get_line_pixels(min(current_pin, test_pin), max(current_pin, test_pin))
            line_err = calculate_line_error_fast(error, indices)
            
            if line_err > max_err:
                max_err = line_err
                best_pin = test_pin
                best_indices = indices
        
        if best_pin == -1:
            # print(f"No valid pin found at line {line_num}")
            break
        
        # Add best pin to sequence
        line_sequence.append(best_pin)
        
        # Update error array (optimized)
        update_error_fast(error, best_indices, LINE_WEIGHT)
        
        # Update last pins tracking (use set with size limit)
        last_pins.add(best_pin)
        if len(last_pins) > max_last_pins:
            # Remove oldest pin (approximate FIFO)
            last_pins.pop()
        
        current_pin = best_pin
        
        if line_num % 100 == 0:
            # print(f"Processed {line_num} lines...")
            pass
    
    # print(f"Final line sequence length: {len(line_sequence)}")
    # print(f"Line sequence: {line_sequence}")
    return line_sequence

def main():
    global source_image
    
    # print("Hello, world.")
    start_time = time.time()
    
    # Load and process image
    source_image = import_picture_and_get_pixel_array()
    
    # Calculate pin positions
    calculate_pin_coords()
    
    # Precalculate all lines
    precalculate_all_potential_lines()
    
    # Calculate the line sequence
    line_sequence = calculate_lines()
    
    end_time = time.time()
    diff = end_time - start_time
    # print(f"Total time taken: {diff:.6f} seconds")
    
    # print("End")
    return line_sequence

if __name__ == "__main__":
    main()