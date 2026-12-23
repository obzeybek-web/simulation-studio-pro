"""Sürecin kendi bellek ve işlemci kullanımı. Yalnız standart kitaplık. Ölçülemeyen değer None döner, sıfır yazılmaz."""
import ctypes
import sys
import time

MIB = 1024 * 1024
TEPE, SIMDI = 2, 3  # Yapının ilk iki alanı 4 bayttır, sonrakiler adres boyundadır.


class _Sayac(ctypes.Structure):
    """PROCESS_MEMORY_COUNTERS: boy, sayfa hatası, tepe çalışma kümesi, çalışma kümesi ve kota alanları."""
    _fields_ = [("boy", ctypes.c_ulong), ("hata", ctypes.c_ulong)] + [(f"a{i}", ctypes.c_size_t) for i in range(TEPE, 10)]


def bellek():
    """(şu an, tepe) MiB. Windows'ta çalışma kümesi, diğerlerinde yalnız tepe bilinir ve ikisi için de o döner."""
    if sys.platform == "win32":
        try:
            s = _Sayac()
            s.boy = ctypes.sizeof(s)
            cekirdek = ctypes.WinDLL("kernel32")
            cekirdek.GetCurrentProcess.restype = ctypes.c_void_p
            islev = cekirdek.K32GetProcessMemoryInfo
            islev.argtypes = [ctypes.c_void_p, ctypes.POINTER(_Sayac), ctypes.c_ulong]
            if islev(cekirdek.GetCurrentProcess(), ctypes.byref(s), s.boy):
                return s.a3 / MIB, s.a2 / MIB
        except (OSError, AttributeError):
            pass
        return None, None
    try:
        import resource
    except ImportError:
        return None, None
    tepe = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024) / MIB
    return tepe, tepe


def islemci():
    """Bu sürecin kullandığı işlemci saniyesi."""
    return time.process_time()
