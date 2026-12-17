import ctypes
from ctypes import wintypes
from typing import Dict, List

from models import DeviceBattery

DIGCF_PRESENT = 0x00000002
DIGCF_ALLCLASSES = 0x00000004
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
DEVPROP_TYPE_BYTE = 0x00000003
DEVPROP_TYPE_UINT32 = 0x00000007
DEVPROP_TYPE_STRING = 0x00000012


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class DEVPROPKEY(ctypes.Structure):
    _fields_ = [
        ("fmtid", GUID),
        ("pid", wintypes.ULONG),
    ]


class SP_DEVINFO_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("ClassGuid", GUID),
        ("DevInst", wintypes.DWORD),
        ("Reserved", ctypes.POINTER(ctypes.c_ulong)),
    ]


# DEVPKEY_Device_BatteryLevel = {104EA319-6EE2-4701-BD47-8DDBF425BBE5}, 2
DEVPKEY_DEVICE_BATTERY_LEVEL = DEVPROPKEY(
    GUID(0x104EA319, 0x6EE2, 0x4701, (ctypes.c_ubyte * 8)(0xBD, 0x47, 0x8D, 0xDB, 0xF4, 0x25, 0xBB, 0xE5)),
    2,
)
# DEVPKEY_Device_FriendlyName = {A45C254E-DF1C-4EFD-8020-67D146A850E0}, 14
DEVPKEY_DEVICE_FRIENDLY_NAME = DEVPROPKEY(
    GUID(0xA45C254E, 0xDF1C, 0x4EFD, (ctypes.c_ubyte * 8)(0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0)),
    14,
)
# DEVPKEY_Device_DeviceDesc = {A45C254E-DF1C-4EFD-8020-67D146A850E0}, 2
DEVPKEY_DEVICE_DESC = DEVPROPKEY(
    GUID(0xA45C254E, 0xDF1C, 0x4EFD, (ctypes.c_ubyte * 8)(0x80, 0x20, 0x67, 0xD1, 0x46, 0xA8, 0x50, 0xE0)),
    2,
)
# DEVPKEY_Device_ContainerId = {8C7ED206-3F8A-4827-B3AB-AE9E1FAEFC6C}, 2
DEVPKEY_DEVICE_CONTAINER_ID = DEVPROPKEY(
    GUID(0x8C7ED206, 0x3F8A, 0x4827, (ctypes.c_ubyte * 8)(0xB3, 0xAB, 0xAE, 0x9E, 0x1F, 0xAE, 0xFC, 0x6C)),
    2,
)

_setupapi = ctypes.WinDLL("setupapi")
_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD
]
_setupapi.SetupDiEnumDeviceInfo.argtypes = [
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(SP_DEVINFO_DATA)
]
_setupapi.SetupDiGetDevicePropertyW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(SP_DEVINFO_DATA),
    ctypes.POINTER(DEVPROPKEY),
    ctypes.POINTER(wintypes.ULONG),
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    wintypes.DWORD,
]
_setupapi.SetupDiGetDeviceInstanceIdW.argtypes = [
    ctypes.c_void_p,
    ctypes.POINTER(SP_DEVINFO_DATA),
    wintypes.LPWSTR,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]


def _get_string_prop(dev_info, dev_data, prop_key) -> str:
    prop_type = wintypes.ULONG(0)
    req_size = wintypes.DWORD(0)
    _setupapi.SetupDiGetDevicePropertyW(
        dev_info, ctypes.byref(dev_data), ctypes.byref(prop_key),
        ctypes.byref(prop_type), None, 0, ctypes.byref(req_size), 0
    )
    if req_size.value == 0:
        return ""
    buf = ctypes.create_string_buffer(req_size.value)
    if _setupapi.SetupDiGetDevicePropertyW(
        dev_info, ctypes.byref(dev_data), ctypes.byref(prop_key),
        ctypes.byref(prop_type), buf, req_size.value, None, 0
    ):
        if prop_type.value == DEVPROP_TYPE_STRING:
            return ctypes.wstring_at(buf)
    return ""


def _guess_kind(name: str) -> str:
    low = name.lower()
    if any(k in low for k in ("mouse", "mx ", "deathadder", "viper", "g pro", "klaus", "trackball")):
        return "mouse"
    if any(k in low for k in ("keyboard", "teclado", "keychron", "aula", "kbd")):
        return "keyboard"
    if any(k in low for k in ("headset", "headphone", "buds", "airpods", "earbud", "fone", "wh-", "wf-", "jbl", "bose")):
        return "audio"
    if any(k in low for k in ("controller", "xbox", "dualsense", "dualshock", "gamepad", "controle")):
        return "gamepad"
    return "other"


def read_bluetooth_batteries() -> List[DeviceBattery]:
    """Reads battery levels for all present PnP devices exposing DEVPKEY_Device_BatteryLevel."""
    dev_info = _setupapi.SetupDiGetClassDevsW(None, None, None, DIGCF_PRESENT | DIGCF_ALLCLASSES)
    if dev_info == INVALID_HANDLE_VALUE:
        return []

    found: Dict[str, DeviceBattery] = {}
    try:
        idx = 0
        while True:
            dev_data = SP_DEVINFO_DATA()
            dev_data.cbSize = ctypes.sizeof(SP_DEVINFO_DATA)
            if not _setupapi.SetupDiEnumDeviceInfo(dev_info, idx, ctypes.byref(dev_data)):
                break
            idx += 1

            prop_type = wintypes.ULONG(0)
            bat_buf = (ctypes.c_ubyte * 4)()
            req_size = wintypes.DWORD(0)
            ok = _setupapi.SetupDiGetDevicePropertyW(
                dev_info,
                ctypes.byref(dev_data),
                ctypes.byref(DEVPKEY_DEVICE_BATTERY_LEVEL),
                ctypes.byref(prop_type),
                bat_buf,
                ctypes.sizeof(bat_buf),
                ctypes.byref(req_size),
                0,
            )
            if not ok:
                continue

            if prop_type.value == DEVPROP_TYPE_BYTE:
                percent = int(bat_buf[0])
            elif prop_type.value == DEVPROP_TYPE_UINT32:
                percent = int.from_bytes(bytes(bat_buf), "little")
            else:
                continue

            if percent < 0 or percent > 100:
                continue

            inst_buf = ctypes.create_unicode_buffer(512)
            _setupapi.SetupDiGetDeviceInstanceIdW(
                dev_info, ctypes.byref(dev_data), inst_buf, 512, None
            )
            inst_id = inst_buf.value

            # Skip internal laptop battery if it ever appears here
            if inst_id.upper().startswith("ACPI\\"):
                continue

            name = _get_string_prop(dev_info, dev_data, DEVPKEY_DEVICE_FRIENDLY_NAME)
            if not name:
                name = _get_string_prop(dev_info, dev_data, DEVPKEY_DEVICE_DESC)
            if not name:
                name = inst_id

            # Clean common Bluetooth suffixes
            clean_name = (
                name.replace(" Hands-Free AG Audio", "")
                .replace(" Hands-Free AG", "")
                .replace(" Avrcp Transport", "")
                .replace(" Transporte de Avrcp", "")
                .strip()
            )
            key = f"bt:{clean_name.lower()}"

            if key not in found:
                found[key] = DeviceBattery(
                    device_id=key,
                    name=clean_name,
                    kind=_guess_kind(clean_name),
                    percent=percent,
                    charging=False,
                    online=True,
                    source="Bluetooth / Windows",
                )
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(dev_info)

    return list(found.values())
