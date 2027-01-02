"""Open the current operator desk with a provisioned Karaoke Playground runtime."""
import argparse
import os
from pathlib import Path
import sys


def present_desk(app):
    desk = app.window
    if getattr(app.stage, "external_display", None) is not None:
        app.show_stage()
    else:
        display = desk.get_display()
        gdk_win = desk.get_window()
        if display is not None and gdk_win is not None:
            operator_monitor = display.get_monitor_at_window(gdk_win)
            for index in range(display.get_n_monitors()):
                if display.get_monitor(index) != operator_monitor:
                    app.stage.fullscreen_on_monitor(desk.get_screen(), index)
                    app.stage.full = True
                    app.show_stage()
                    break
    desk.present()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare-carriers", action="store_true", help="transcribe all playable backings")
    modes.add_argument("--audit-carriers", action="store_true", help="compare all carrier scores with their audio")
    modes.add_argument("--add-song", metavar="RECORDING", help="import one recording with the current song recipe")
    modes.add_argument("--import-oke", type=Path, metavar="FILE", help="add an .oke performance as a saved version")
    parser.add_argument("--name", help="version name for --import-oke (defaults to the file stem)")
    parser.add_argument("--mode", choices=("scripted", "custom"), default="scripted")
    parser.add_argument("--bars", type=int, choices=(4, 8, 16, 32), default=32)
    parser.add_argument("--notes", default="", help="instructions for custom preparation")
    parser.add_argument("--workers", type=int, default=2, help="parallel CPU transcription workers")
    parser.add_argument("--report", type=Path, help="write the library measurements as JSON")
    args = parser.parse_args()
    if args.workers < 1:
        parser.error("--workers must be positive")
    report = args.report.resolve() if args.report else None
    root = args.installation.resolve()
    desk_modules = Path(__file__).resolve().parent / "linux-four"
    performance = args.import_oke.resolve() if args.import_oke else None
    source = args.add_song
    if source and Path(source).expanduser().is_file():
        source = str(Path(source).expanduser().resolve())
    os.chdir(root)
    sys.path[:0] = [str(desk_modules), str(root / "linux-four")]
    # Add Song starts the importer in a child interpreter.
    os.environ["PYTHONPATH"] = os.pathsep.join(filter(None, [*sys.path[:2], os.environ.get("PYTHONPATH")]))
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    os.environ.setdefault("PIPEWIRE_LATENCY", f"{os.environ.get('KARAOKE_PERIOD', '256')}/48000")
    os.environ.setdefault("PIPEWIRE_RATE", "1/48000")
    if (root / "karaoke-playground-4").is_file():
        data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local/share"))
        os.environ.setdefault("KARAOKE_DATA", str(data_home / "karaoke-playground-4"))

    if performance:
        from oke import save_performance
        try:
            saved = save_performance(performance, args.name)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        print(f"Saved {saved['name']} under {saved['song']} ({saved['id']})")
        return
    if source:
        from import_job import run
        run(source, "", args.bars, args.notes, mode=args.mode)
        return
    if args.prepare_carriers or args.audit_carriers:
        from prepare_carriers import run
        run(args.workers, args.audit_carriers, report)
        return

    from desk import Desk, GLib, Gtk
    from gpu_turn import hold_for_desk
    from homer_ready import remind
    from session_log import SessionLog

    # Song imports wait while this is held. The system lets go of it when the desk closes or crashes.
    priority = hold_for_desk()
    app = Desk()
    present_desk(app)
    app.stage_show.start()
    app.keep_mics_connected()
    remind(app)
    log = SessionLog(app)
    GLib.timeout_add_seconds(1, log.poll)
    GLib.timeout_add_seconds(2, app.keep_mics_connected)
    try:
        Gtk.main()
    finally:
        log.close()
        priority.close()


if __name__ == "__main__":
    main()
