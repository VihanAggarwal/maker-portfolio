# Prints the distance to whatever is in front of the sensor.
import time
import VL53L1X

tof = VL53L1X.VL53L1X(i2c_bus=1, i2c_address=0x29)
tof.open()
tof.start_ranging(1)    # 1 = short range

while True:
    print(f"Distance: {tof.get_distance() / 10:.2f} cm")
    time.sleep(0.1)
