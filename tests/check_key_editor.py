"""Insert and remove a timed correction in the GTK editor."""
import os
from pathlib import Path
import tempfile
import unittest
import wave

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk

from backing_loops import calibrated_catalog
from key_editor import KeyEditor
from song_key import playback_key


class TransportKeyEdit(unittest.TestCase):
    def test_edit_and_reload_an_alias(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "backing.wav"
            with wave.open(str(path), "wb") as wav:
                wav.setparams((1, 2, 1000, 0, "NONE", ""))
                wav.writeframes(bytes(24000))
            alias = path.with_name("echo.wav")
            os.link(path, alias)
            song = dict(id="cut", label="Test cut", carrierBacking=path, cuts=["cut"], key="C major",
                        keyDetection=dict(key="D major", sections=[
                            dict(startMs=0, endMs=8000, key="D major"),
                            dict(startMs=8000, endMs=12000, key="A major")]))
            def catalog():
                return calibrated_catalog({"cut": song, "echo": dict(song, id="echo", carrierBacking=alias)})
            songs = catalog()
            self.assertIs(songs["cut"]["keyChanges"], songs["echo"]["keyChanges"])
            parent = Gtk.Window()
            self.addCleanup(parent.destroy)
            def use_dialog(restore):
                dialog = KeyEditor(parent, songs["cut" if restore else "echo"], 12000, 6500)
                try:
                    self.assertEqual(dialog.start.get_value(), 6.5)
                    self.assertEqual(dialog.end.get_value(), 8.)
                    self.assertTrue(dialog.choice.set_active_id("auto" if restore else "G minor"))
                    GLib.idle_add(dialog.response, Gtk.ResponseType.OK)
                    self.assertEqual(dialog.run(), Gtk.ResponseType.OK)
                    songs["cut"]["keyChanges"][:] = dialog.apply()
                finally:
                    dialog.destroy()
            use_dialog(False)
            for row in (songs["echo"], catalog()["cut"]):
                self.assertEqual([playback_key(row, t) for t in (6.499, 6.5, 8)], ["D major", "G minor", "A major"])
            # Exact spelling remains selectable when an external editor used a sharp.
            from song_key import audio_stamp, save_key_change
            save_key_change(path, audio_stamp(path), 12000, 1001, 1003, "F# minor")
            songs = catalog()
            dialog = KeyEditor(parent, songs["echo"], 12000, 1001)
            try:
                self.assertEqual(dialog.choice.get_active_id(), "F# minor")
                self.assertEqual(playback_key(songs["echo"], 1.001), "F# minor")
                self.assertEqual(playback_key(songs["echo"], 1.003), "D major")
                dialog.apply()
            finally:
                dialog.destroy()
            use_dialog(True)
            self.assertEqual(playback_key(catalog()["cut"], 6.5), "D major")


if __name__ == "__main__":
    unittest.main()
