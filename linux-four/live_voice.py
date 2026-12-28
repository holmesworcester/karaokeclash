"""Run one of the runtime's live character voices. They may sing while the e-mail AI is off."""
import sys

if __name__ == "__main__":
    sys.path.insert(0, sys.argv.pop(1))
    import bench
    from homer_ready import gpu_free
    bench.slots_idle = gpu_free  # Before anything takes it from there.
    import live_character
    live_character.main()
