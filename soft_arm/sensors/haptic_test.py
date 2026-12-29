import time
import board
import busio
import adafruit_drv2605

# Initialize I2C
i2c = busio.I2C(board.SCL, board.SDA)

# Initialize DRV2605 haptic driver
drv = adafruit_drv2605.DRV2605(i2c)


# -------------------------
# VIBRATION FUNCTIONS
# -------------------------

def vibrate_soft():
    drv.sequence[0] = adafruit_drv2605.Effect(1)
    drv.play()


def vibrate_medium():
    drv.sequence[0] = adafruit_drv2605.Effect(47)
    drv.play()


def vibrate_strong():
    drv.sequence[0] = adafruit_drv2605.Effect(84)
    drv.play()


def vibrate_buzz_pollination():
    drv.sequence[0] = adafruit_drv2605.Effect(58)
    drv.sequence[1] = adafruit_drv2605.Effect(58)
    drv.sequence[2] = adafruit_drv2605.Effect(58)
    drv.play()


def stop_vibration():
    drv.stop()


# -------------------------
# TEST LOOP
# -------------------------

while True:

    print("Soft vibration")
    vibrate_soft()
    time.sleep(2)
    stop_vibration()

    time.sleep(1)

    print("Buzz pollination vibration")
    vibrate_buzz_pollination()
    time.sleep(3)
    stop_vibration()

    time.sleep(3)