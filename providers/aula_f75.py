import ctypes
from ctypes import wintypes
import time
from typing import Optional

from models import DeviceBattery

DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010
GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_FLAG_OVERLAPPED = 0x40000000
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

AULA_VID = 0x3554
AULA_PID = 0xFA09
AULA_USAGE_PAGE = 0xFF02
AULA_USAGE = 0x0002


class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("InterfaceClassGuid", GUID),
        ("Flags", wintypes.DWORD),
        ("Reserved", ctypes.POINTER(ctypes.c_ulong)),
    ]


class HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("Size", wintypes.ULONG),
        ("VendorID", wintypes.USHORT),
        ("ProductID", wintypes.USHORT),
        ("VersionNumber", wintypes.USHORT),
    ]


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ("Usage", wintypes.USHORT),
        ("UsagePage", wintypes.USHORT),
        ("InputReportByteLength", wintypes.USHORT),
        ("OutputReportByteLength", wintypes.USHORT),
        ("FeatureReportByteLength", wintypes.USHORT),
        ("Reserved", wintypes.USHORT * 17),
        ("NumberLinkCollectionNodes", wintypes.USHORT),
        ("NumberInputButtonCaps", wintypes.USHORT),
        ("NumberInputValueCaps", wintypes.USHORT),
        ("NumberInputDataIndices", wintypes.USHORT),
        ("NumberOutputButtonCaps", wintypes.USHORT),
        ("NumberOutputValueCaps", wintypes.USHORT),
        ("NumberOutputDataIndices", wintypes.USHORT),
        ("NumberFeatureButtonCaps", wintypes.USHORT),
        ("NumberFeatureValueCaps", wintypes.USHORT),
        ("NumberFeatureDataIndices", wintypes.USHORT),
    ]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [
        ("Internal", ctypes.c_void_p),
        ("InternalHigh", ctypes.c_void_p),
        ("Offset", wintypes.DWORD),
        ("OffsetHigh", wintypes.DWORD),
        ("hEvent", ctypes.c_void_p),
    ]


_hid = ctypes.WinDLL("hid")
_setupapi = ctypes.WinDLL("setupapi")
_kernel32 = ctypes.WinDLL("kernel32")

_setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
_setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD
]
_setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID),
    wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA)
]
_setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p
]
_setupapi.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]

_kernel32.CreateFileW.restype = ctypes.c_void_p
_kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p
]
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
_kernel32.CreateEventW.restype = ctypes.c_void_p
_kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, wintypes.DWORD]
_kernel32.GetOverlappedResult.argtypes = [
    ctypes.c_void_p, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wintypes.DWORD), wintypes.BOOL
]
_kernel32.CancelIo.argtypes = [ctypes.c_void_p]
_kernel32.WriteFile.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(OVERLAPPED)
]
_kernel32.ReadFile.argtypes = [
    ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD), ctypes.POINTER(OVERLAPPED)
]

_hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(GUID)]
_hid.HidD_GetAttributes.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDD_ATTRIBUTES)]
_hid.HidD_GetPreparsedData.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
_hid.HidD_FreePreparsedData.argtypes = [ctypes.c_void_p]
_hid.HidD_FlushQueue.argtypes = [ctypes.c_void_p]
_hid.HidP_GetCaps.argtypes = [ctypes.c_void_p, ctypes.POINTER(HIDP_CAPS)]


def _find_aula_hid_interface():
    hid_guid = GUID()
    _hid.HidD_GetHidGuid(ctypes.byref(hid_guid))

    dev_info = _setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE
    )
    if dev_info == INVALID_HANDLE_VALUE:
        return None

    try:
        idx = 0
        while True:
            iface = SP_DEVICE_INTERFACE_DATA()
            iface.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not _setupapi.SetupDiEnumDeviceInterfaces(
                dev_info, None, ctypes.byref(hid_guid), idx, ctypes.byref(iface)
            ):
                break
            idx += 1

            req_size = wintypes.DWORD(0)
            _setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(iface), None, 0, ctypes.byref(req_size), None
            )
            if req_size.value == 0:
                continue

            buf = ctypes.create_string_buffer(req_size.value)
            cb_detail = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
            ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = cb_detail
            if not _setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(iface), buf, req_size.value, None, None
            ):
                continue

            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            if "vid_3554" not in path.lower():
                continue

            h = _kernel32.CreateFileW(
                path, 0, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, 0, None
            )
            if h == INVALID_HANDLE_VALUE:
                continue

            try:
                attrs = HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(HIDD_ATTRIBUTES)
                if not _hid.HidD_GetAttributes(h, ctypes.byref(attrs)):
                    continue
                if attrs.VendorID != AULA_VID or attrs.ProductID != AULA_PID:
                    continue

                ppd = ctypes.c_void_p()
                caps = HIDP_CAPS()
                if _hid.HidD_GetPreparsedData(h, ctypes.byref(ppd)):
                    try:
                        _hid.HidP_GetCaps(ppd, ctypes.byref(caps))
                    finally:
                        _hid.HidD_FreePreparsedData(ppd)
                    if caps.UsagePage == AULA_USAGE_PAGE and caps.Usage == AULA_USAGE:
                        return path, caps.InputReportByteLength, caps.OutputReportByteLength
            finally:
                _kernel32.CloseHandle(h)
    finally:
        _setupapi.SetupDiDestroyDeviceInfoList(dev_info)

    return None


def read_aula_f75() -> Optional[DeviceBattery]:
    found = _find_aula_hid_interface()
    if found is None:
        return None

    path, in_len, out_len = found
    h = _kernel32.CreateFileW(
        path,
        GENERIC_READ | GENERIC_WRITE,
        FILE_SHARE_READ | FILE_SHARE_WRITE,
        None,
        OPEN_EXISTING,
        FILE_FLAG_OVERLAPPED,
        None,
    )
    if h == INVALID_HANDLE_VALUE:
        return DeviceBattery(
            device_id="hid:3554:fa09",
            name="Aula F75",
            kind="keyboard",
            percent=None,
            charging=False,
            online=False,
            source="2.4GHz HID",
        )

    try:
        pkt_len = max(out_len, 20)
        pkt = bytearray(pkt_len)
        pkt[0] = 0x13
        pkt[1] = 0x4A
        pkt[19] = sum(pkt[:19]) & 0xFF
        buf_w = (ctypes.c_ubyte * pkt_len)(*pkt)
        read_len = max(in_len, 20)

        # Up to 3 attempts: first packet wakes the 2.4GHz link from idle
        for attempt in range(3):
            _hid.HidD_FlushQueue(h)
            ev_w = _kernel32.CreateEventW(None, True, False, None)
            try:
                ov_w = OVERLAPPED(hEvent=ev_w)
                ok_w = _kernel32.WriteFile(h, buf_w, pkt_len, None, ctypes.byref(ov_w))
                if not ok_w:
                    if _kernel32.WaitForSingleObject(ev_w, 1000) != 0:
                        _kernel32.CancelIo(h)
                        time.sleep(0.15)
                        continue
            finally:
                _kernel32.CloseHandle(ev_w)

            for _ in range(5):
                ev_r = _kernel32.CreateEventW(None, True, False, None)
                try:
                    ov_r = OVERLAPPED(hEvent=ev_r)
                    buf_r = (ctypes.c_ubyte * read_len)()
                    ok_r = _kernel32.ReadFile(h, buf_r, read_len, None, ctypes.byref(ov_r))
                    if not ok_r:
                        res = _kernel32.WaitForSingleObject(ev_r, 800)
                        if res != 0:
                            _kernel32.CancelIo(h)
                            break

                    nread = wintypes.DWORD(0)
                    _kernel32.GetOverlappedResult(h, ctypes.byref(ov_r), ctypes.byref(nread), False)
                    data = bytes(buf_r[: nread.value])
                    if len(data) >= 20 and data[0] == 0x13 and (data[1] & 0x7F) == 0x4A:
                        checksum = sum(data[:19]) & 0xFF
                        if checksum == data[19]:
                            percent = max(0, min(100, int(data[5])))
                            charging = data[6] == 0x10
                            return DeviceBattery(
                                device_id="hid:3554:fa09",
                                name="Aula F75",
                                kind="keyboard",
                                percent=percent,
                                charging=charging,
                                online=True,
                                source="2.4GHz HID",
                            )
                finally:
                    _kernel32.CloseHandle(ev_r)

            if attempt < 2:
                time.sleep(0.15)
    finally:
        _kernel32.CloseHandle(h)

    # Receiver is plugged in, keyboard didn't respond (likely sleeping)
    return DeviceBattery(
        device_id="hid:3554:fa09",
        name="Aula F75",
        kind="keyboard",
        percent=None,
        charging=False,
        online=False,
        source="2.4GHz HID",
    )
