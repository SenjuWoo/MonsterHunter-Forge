"""A picture of one program's window as a .png, also when other windows cover it. Windows only, nothing else on the screen is read."""
import ctypes
import os
import struct
import zlib

from .core import CliError, ENV, FAIL


def png(width, height, bgra):
    """PNG bytes from top-down 32-bit BGRA rows."""
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    rows = b"".join(b"\0" + rgb[y * width * 3:(y + 1) * width * 3] for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b"")


def _window(user, pid):
    """The largest visible window of a process, or None."""
    from ctypes import wintypes
    found = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        owner, r = wintypes.DWORD(), wintypes.RECT()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and user.IsWindowVisible(hwnd):
            user.GetClientRect(hwnd, ctypes.byref(r))
            found.append((r.right * r.bottom, hwnd, r.right, r.bottom))
        return True
    user.EnumWindows(each, 0)
    return max(found) if found and max(found)[0] else None


def capture(pid, dest, width=1280):
    """Write the window's content to `dest`, at most `width` pixels wide."""
    if os.name != "nt":
        raise CliError("window pictures need Windows", ENV)
    from ctypes import wintypes
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    H, I = ctypes.c_void_p, ctypes.c_int
    for lib, name, args, res in ((user, "GetDC", [H], H), (user, "ReleaseDC", [H, H], I), (user, "PrintWindow", [H, H, wintypes.UINT], I),
                                 (user, "GetClientRect", [H, ctypes.c_void_p], I), (user, "IsWindowVisible", [H], I),
                                 (user, "GetWindowThreadProcessId", [H, ctypes.c_void_p], wintypes.DWORD),
                                 (gdi, "CreateCompatibleDC", [H], H), (gdi, "DeleteDC", [H], I), (gdi, "DeleteObject", [H], I), (gdi, "SelectObject", [H, H], H),
                                 (gdi, "CreateDIBSection", [H, ctypes.c_void_p, wintypes.UINT, ctypes.c_void_p, H, wintypes.DWORD], H),
                                 (gdi, "SetStretchBltMode", [H, I], I), (gdi, "StretchBlt", [H, I, I, I, I, H, I, I, I, I, wintypes.DWORD], I)):
        f = getattr(lib, name)
        f.argtypes, f.restype = args, res
    user.SetProcessDPIAware()
    hit = _window(user, pid)
    if not hit:
        raise CliError("the game has no window to look at yet", FAIL, fix="wait until it is open: mhforge live status")
    _, hwnd, w, h = hit
    screen = user.GetDC(None)
    made = []

    def canvas(cw, ch):
        dc, bits = gdi.CreateCompatibleDC(screen), ctypes.c_void_p()
        head = struct.pack("<IiiHHIIiiII", 40, cw, -ch, 1, 32, 0, 0, 0, 0, 0, 0)
        bmp = gdi.CreateDIBSection(screen, head, 0, ctypes.byref(bits), None, 0)
        if not dc or not bmp:
            raise CliError("Windows gave no memory for the picture", FAIL)
        made.append((dc, bmp, gdi.SelectObject(dc, bmp)))
        return dc, bits
    try:
        dc, bits = canvas(w, h)
        if not user.PrintWindow(hwnd, dc, 3):  # client area only, with what the graphics card drew
            raise CliError("the game window could not be read", FAIL)
        ow, oh = w, h
        if width and w > width:
            ow, oh = width, max(1, round(h * width / w))
            small, small_bits = canvas(ow, oh)
            gdi.SetStretchBltMode(small, 4)
            gdi.StretchBlt(small, 0, 0, ow, oh, dc, 0, 0, w, h, 0x00CC0020)
            bits = small_bits
        raw = ctypes.string_at(bits, ow * oh * 4)
    finally:
        for dc, bmp, before in made:
            gdi.SelectObject(dc, before)
            gdi.DeleteObject(bmp)
            gdi.DeleteDC(dc)
        user.ReleaseDC(None, screen)
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    with open(dest, "wb") as f:
        f.write(png(ow, oh, raw))
    sample = raw[0::401]
    return {"window": [w, h], "picture": [ow, oh], "blank": max(sample) - min(sample) < 8 or max(raw[1::404]) < 8}
