"""Desk-wide DJ controls. The widget names are stable hardware mapping IDs."""
import math

from gi.repository import Gtk

from dial import Dial


def filter_label(value):
    if not value:
        return "Open"
    return f"{'LP' if value < 0 else 'HP'} {abs(value):.0f}"


def gain_label(value):
    return "Kill" if value == 0 else f"{20 * math.log10(value / 100):+.1f} dB"


# ID, display name, range, neutral value, readout. Order matches desk_dj.
DJ_CONTROLS = (
    ("dj.filter", "Filter", -100, 100, 0, filter_label),
    ("dj.eq.low", "Low", 0, 200, 100, gain_label),
    ("dj.eq.mid", "Mid", 0, 200, 100, gain_label),
    ("dj.eq.high", "High", 0, 200, 100, gain_label),
)


class DjControls(Gtk.Box):
    def __init__(self, audio, session, save):
        super().__init__(spacing=8)
        self.add(Gtk.Label(label="Backing DJ"))
        self.controls = {}
        values = session.get("dj")
        if not isinstance(values, dict):
            values = {}
        session["dj"] = values
        for index, (key, label, lo, hi, neutral, formatter) in enumerate(DJ_CONTROLS):
            saved = values.get(key)
            value = max(lo, min(hi, saved)) if isinstance(saved, (int, float)) and math.isfinite(saved) else neutral
            dial = Dial("Backing DJ " + label, lo, hi, value, neutral, "", formatter=formatter)
            dial.set_name(key)
            dial.set_size_request(70, 46)
            column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            column.add(Gtk.Label(label=label))
            column.add(dial)
            self.add(column)
            self.controls[key] = dial
            values[key] = value
            audio.call("dj", index, value / 100)

            def change(widget, control=index, ident=key):
                values[ident] = widget.get_value()
                audio.call("dj", control, values[ident] / 100)
                save()

            dial.connect("value-changed", change)
