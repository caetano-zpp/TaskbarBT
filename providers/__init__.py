from typing import List
from models import DeviceBattery
from providers.aula_f75 import read_aula_f75
from providers.bluetooth_win import read_bluetooth_batteries


def poll_all_devices() -> List[DeviceBattery]:
    devices: List[DeviceBattery] = []

    aula = read_aula_f75()
    if aula is not None:
        devices.append(aula)

    bt_devices = read_bluetooth_batteries()
    devices.extend(bt_devices)

    return devices
