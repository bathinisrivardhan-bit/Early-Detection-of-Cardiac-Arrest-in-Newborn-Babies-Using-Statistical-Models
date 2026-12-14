"""Stop only the recorded server belonging to this project."""
import ctypes
from ctypes import wintypes
from pathlib import Path

root = Path(__file__).resolve().parent
pid_file = root / '.server.pid'
if not pid_file.exists():
    print('No recorded cardiac demo server. It may already be stopped.')
    raise SystemExit(0)
pid = int(pid_file.read_text(encoding='ascii').strip())
api = ctypes.WinDLL('kernel32', use_last_error=True)
api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
api.OpenProcess.restype = wintypes.HANDLE
api.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
api.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
api.CloseHandle.argtypes = [wintypes.HANDLE]
handle = api.OpenProcess(0x1000 | 0x0001, False, pid)
if not handle:
    print('Recorded server is no longer running or cannot be accessed.')
    raise SystemExit(0)
try:
    image = ctypes.create_unicode_buffer(32768)
    length = wintypes.DWORD(len(image))
    if not api.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(length)):
        raise ctypes.WinError(ctypes.get_last_error())
    expected = root / '.venv' / 'Scripts' / 'python.exe'
    if Path(image.value).resolve() != expected.resolve():
        raise SystemExit('Recorded PID belongs to another program; nothing was stopped.')
    if not api.TerminateProcess(handle, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    print('Local cardiac demo stopped. Session data has been cleared.')
finally:
    api.CloseHandle(handle)
