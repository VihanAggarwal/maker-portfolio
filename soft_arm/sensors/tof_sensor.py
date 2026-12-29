import VL53L1X
import time

# =============================
# SENSOR SETUP
# =============================

tof = VL53L1X.VL53L1X(i2c_bus=1, i2c_address=0x29)

tof.open()

# start ranging (1 = short range, best for robotics)
tof.start_ranging(1)

# =============================
# DISTANCE FUNCTION
# =============================

def get_distance_cm():

    distance_mm = tof.get_distance()

    distance_cm = distance_mm / 10

    return distance_cm


# =============================
# TEST LOOP
# =============================

if __name__ == "__main__":

    while True:

        d = get_distance_cm()

        print(f"Distance: {d:.2f} cm")

        time.sleep(0.1)