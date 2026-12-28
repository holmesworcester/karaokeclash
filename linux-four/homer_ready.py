"""Whether the character voices can have the graphics card, and a reminder at startup when Homer can't sing."""
import json
import os
from pathlib import Path
import threading
import time
import urllib.request

SLOTS = "http://127.0.0.1:8731/slots"  # The AI that sorts e-mail, `llm-triage`. It shares the card.


def gpu_free(url=SLOTS):
    """Whether the e-mail AI leaves the card alone. When it is off, it does."""
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            return not any(slot["is_processing"] for slot in json.load(response))
    except OSError as error:
        # Any other failure means that it is there: it loads its model, or is too busy to answer.
        return isinstance(getattr(error, "reason", error), ConnectionRefusedError)


def problem(lab, gpu=Path("/dev/kfd"), slots=SLOTS, patience=10):
    """Why Homer can't sing on this computer now, or None."""
    if not (lab / "run-lab").exists():
        return None  # Nobody installed the voices here, so nobody misses him.
    for path in (lab / "gpu/bin/python", lab / "framework-rvc/rvc", lab / "framework-rvc/alternate/homer.pth"):
        if not path.exists():
            return f"His voice is not complete: {path} is missing."
    if not os.access(gpu, os.R_OK | os.W_OK):
        return f"The desk may not use the graphics card ({gpu})."
    until = time.monotonic() + patience
    while not gpu_free(slots):
        if time.monotonic() >= until:
            return ("The AI that sorts e-mail is using the graphics card. Homer can sing when it is done, "
                    "or after this command:\n\nsystemctl --user stop llm-triage")
        time.sleep(.5)
    return None


def remind(desk, **where):
    """Look without holding up the desk, and say so if he can't."""
    from gi.repository import GLib, Gtk
    from audio import LAB

    def show(text):
        if desk.closed:
            return
        dialog = Gtk.MessageDialog(transient_for=desk.window, message_type=Gtk.MessageType.WARNING,
                                   buttons=Gtk.ButtonsType.OK, text="Homer can’t sing now", secondary_text=text)
        dialog.set_name("homer.reminder")
        dialog.connect("response", lambda w, _: w.destroy())
        dialog.show()

    def look():
        text = problem(**{"lab": LAB, **where})
        if text:
            GLib.idle_add(show, text)
    threading.Thread(target=look, daemon=True).start()
