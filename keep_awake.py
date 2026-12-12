import ctypes


def main():
    set_state = ctypes.windll.kernel32.SetThreadExecutionState
    set_state.argtypes = [ctypes.c_uint32]
    set_state.restype = ctypes.c_uint32
    continuous = 0x80000000
    if not set_state(continuous | 0x00000001 | 0x00000002):
        raise OSError("Could not keep the system and display awake")
    try:
        input("Keeping the system and display awake. Press Enter to stop.\n")
    finally:
        set_state(continuous)


if __name__ == "__main__":
    main()
