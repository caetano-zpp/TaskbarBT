from dataclasses import dataclass
from typing import Optional


@dataclass
class DeviceBattery:
    device_id: str
    name: str
    kind: str  # "keyboard", "mouse", "audio", "gamepad", "other"
    percent: Optional[int]  # 0..100 or None if unknown/sleeping
    charging: bool = False
    online: bool = True
    source: str = ""
