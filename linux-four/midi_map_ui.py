"""Ableton-style learn mode for desk widgets with stable, dotted GTK names."""
import re
import time

from gi.repository import GLib, GObject, Gtk, Pango

from desk_midi import Mappings, MidiInput, MODES, source_label
from number_field import NumberField


class WidgetControl:
    def __init__(self, widget):
        self.w = w = widget
        self.face = None
        self.range = isinstance(w, (Gtk.Range, Gtk.SpinButton, NumberField))
        self.action = (isinstance(w, Gtk.Button) and not isinstance(w, Gtk.ToggleButton)
                       and not hasattr(w, "midi_state"))
        self.smooth = self.range and not getattr(w, "midi_discrete", False)
        self.prepare = getattr(w, "midi_prepare", None)

    def redraw(self):
        self.w.queue_draw()
        if self.face is not None:
            self.face.queue_draw()

    def available(self):
        return self.w.is_sensitive() and (self.prepare is None or self.prepare())

    def choices(self):
        w = self.w
        if hasattr(w, "midi_choices"):
            return w.midi_choices()
        if isinstance(w, Gtk.ComboBox):
            return list(range(len(w.get_model() or ()))), w.get_active(), w.set_active
        if isinstance(w, Gtk.TreeView):
            model, selected = w.get_selection().get_selected()
            if model is None:
                return [], None, lambda _i: None
            active = model.get_path(selected).get_indices()[0] if selected else None
            return list(range(len(model))), active, lambda i: w.set_cursor(Gtk.TreePath.new_from_indices([i]))
        if isinstance(w, Gtk.Notebook):
            return list(range(w.get_n_pages())), w.get_current_page(), w.set_current_page
        if isinstance(w, Gtk.ListBox):
            rows = [r for r in w.get_children() if r.get_child_visible() and r.get_selectable()]
            return rows, w.get_selected_row(), w.select_row
        if isinstance(w, Gtk.StackSwitcher):
            stack = w.get_stack()
            if stack is None:
                return [], None, lambda _c: None
            return stack.get_children(), stack.get_visible_child(), stack.set_visible_child

    def increment(self):
        if self.range:
            a = self.w.get_adjustment()
            return a.get_step_increment() / max(1e-12, a.get_upper()-a.get_lower())
        options = self.choices()
        return 1/max(1, len(options[0])-1) if options else 1.

    def read(self):
        w = self.w
        if self.range:
            a = w.get_adjustment()
            return (w.get_value()-a.get_lower()) / max(1e-12, a.get_upper()-a.get_lower())
        if hasattr(w, "midi_state"):
            return float(bool(w.midi_state()))
        options = self.choices()
        if options:
            values, active, _ = options
            return values.index(active)/max(1, len(values)-1) if active in values else 0.
        if isinstance(w, Gtk.Expander):
            return float(w.get_expanded())
        return float(w.get_active()) if isinstance(w, Gtk.ToggleButton) else 0.

    def trigger(self):
        self.w.clicked()

    def write(self, pos):
        w = self.w
        if self.range:
            a = w.get_adjustment()
            offset = pos*(a.get_upper()-a.get_lower())
            if getattr(w, "midi_discrete", False) and a.get_step_increment():
                offset = round(offset/a.get_step_increment()) * a.get_step_increment()
            w.set_value(a.get_lower() + offset)
            return
        options = self.choices()
        if options:
            values, active, select = options
            if values:
                value = values[round(pos*(len(values)-1))]
                if value != active:
                    select(value)
            return
        enabled = pos >= .5
        if hasattr(w, "midi_state"):
            if enabled != bool(w.midi_state()):
                w.clicked()
        elif isinstance(w, Gtk.RadioButton):
            if enabled:
                w.set_active(True)
        elif isinstance(w, Gtk.ToggleButton):
            w.set_active(enabled)
        elif isinstance(w, Gtk.Expander):
            w.set_expanded(enabled)


class MidiMap:
    def __init__(self, window, session, save, lib):
        self.window = window
        self.maps = Mappings(session, save)
        self.input = MidiInput(lib)
        self.selected = None
        self.editing = False
        self.timer = None
        self.next_scan = self.next_label = 0
        self.latency = None
        self.closed = False
        self.toggle = Gtk.ToggleButton()
        self.toggle.set_name("desk.midi_map")
        self.toggle.get_accessible().set_name("MIDI map")
        self.toggle.set_tooltip_text("MIDI map — Connect a MIDI controller. Click something on the desk, then move the knob or press the key that should control it")
        icon = Gtk.DrawingArea(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        icon.set_size_request(21, 13)
        def draw_keyboard(widget, ctx):
            color = self.toggle.get_style_context().get_color(self.toggle.get_state_flags())
            ctx.set_source_rgba(color.red, color.green, color.blue, color.alpha)
            w, h = widget.get_allocated_width(), widget.get_allocated_height()
            ctx.set_line_width(1.3)
            ctx.rectangle(.65, .65, w - 1.3, h - 1.3)
            ctx.stroke()
            ctx.set_line_width(1.0)
            for frac in (.26, .5, .74):
                x = round(w * frac) + .5
                ctx.move_to(x, 1)
                ctx.line_to(x, h - 1)
            ctx.stroke()
            for frac in (.185, .43, .675):
                ctx.rectangle(w * frac, 1, w * .14, h * .56)
                ctx.fill()
            return False
        icon.connect("draw", draw_keyboard)
        self.toggle.add(icon)
        self.toggle.connect("toggled", self.toggle_mode)
        self.bar = Gtk.Box(spacing=6)
        self.bar.set_no_show_all(True)
        self.targets = Gtk.ComboBoxText()
        self.targets.get_cells()[0].set_properties(max_width_chars=34, ellipsize=Pango.EllipsizeMode.END)
        self.targets.set_tooltip_text("Choose a control, or click it on the desk")
        self.targets.append("", "Click a highlighted control")
        self.target_rows = {}
        for key in self.maps.entries:
            self.target_label(key, key + " (unavailable)")
        self.targets.set_active(0)
        self.targets.connect("changed", self.choose_target)
        self.source = Gtk.Label(label="Move a MIDI control to bind")
        self.mode = Gtk.ComboBoxText()
        self.low, self.high = [Gtk.SpinButton.new_with_range(0, 100, .1) for _ in range(2)]
        self.clear = Gtk.Button(label="Clear")
        self.clear.set_tooltip_text("Remove the MIDI binding for the selected control")
        self.clear.connect("clicked", self.clear_mapping)
        for w in (self.targets, self.source, self.mode, Gtk.Label(label="Min %"), self.low,
                  Gtk.Label(label="Max %"), self.high, self.clear):
            self.bar.add(w)
            w.show()
        for w in (self.low, self.high):
            w.connect("value-changed", self.edit)
        self.mode.connect("changed", self.edit)
        self.status = Gtk.Label(xalign=0)
        self.status.set_tooltip_text("Time from the JACK MIDI input callback to handling the event on the desk")
        self.hook = GObject.add_emission_hook(Gtk.Widget, "map", self.mapped)
        self.show_options()
        self.start()

    def start(self):
        if self.closed:
            return
        if not self.timer and (self.maps.entries or self.maps.learning):
            self.next_scan = 0
            self.timer = GLib.timeout_add(4, self.poll)

    def toggle_mode(self, button):
        self.maps.mode(button.get_active())
        self.select(None)
        self.bar.set_visible(self.maps.learning)
        for control in self.maps.controls.values():
            control.redraw()
        self.start()

    def select(self, key):
        old = self.selected
        self.selected = self.maps.armed = key
        for k in (old, key):
            if k in self.maps.controls:
                self.maps.controls[k].redraw()
        self.editing = True
        self.targets.set_active_id(key or "")
        self.editing = False
        self.show_options()

    def choose_target(self, combo):
        if not self.editing:
            self.select(combo.get_active_id() or None)

    def target_label(self, key, title=None):
        model = self.targets.get_model()
        if key in self.target_rows:
            row = self.target_rows[key]
            if title is None:
                del self.target_rows[key]
                model.remove(row)
            else:
                model.set_value(row, 0, title)
        elif title is not None:
            self.target_rows[key] = model.append([title, key])

    def clear_mapping(self, *_):
        key = self.selected
        self.maps.clear(key)
        if key not in self.maps.controls:
            self.target_label(key)
            key = None
        self.select(key)

    def edit(self, *_):
        if self.editing or self.selected not in self.maps.entries:
            return
        mode_id = self.mode.get_active_id()
        if not mode_id:
            return
        entry = self.maps.entries[self.selected]
        entry.update(mode=mode_id, min=self.low.get_value()/100,
                     max=self.high.get_value()/100)
        self.maps.save()

    def show_options(self):
        entry = self.maps.entries.get(self.selected)
        self.editing = True
        self.mode.remove_all()
        if entry:
            for key, label in MODES[entry["source"][2]].items():
                self.mode.append(key, label)
            self.mode.set_active_id(entry["mode"])
        self.low.set_value(100*entry["min"] if entry else 0)
        self.high.set_value(100*entry["max"] if entry else 100)
        for w in (self.mode, self.low, self.high, self.clear):
            w.set_sensitive(bool(entry))
        self.source.set_text(source_label(entry["source"]) if entry else
                             "Move a knob, wheel or key" if self.selected else "Select a control to learn")
        self.editing = False

    def mapped(self, widget):
        key = widget.get_name()
        top = widget.get_toplevel()
        if top != self.window and not (isinstance(top, Gtk.Window) and top.get_transient_for() == self.window):
            return True
        if isinstance(widget, (Gtk.MenuButton, Gtk.Stack)):
            self.discover(widget)
        elif "." in key:
            self.register(widget)
        return True

    def discover(self, widget):
        self.register(widget)
        if isinstance(widget, Gtk.MenuButton) and widget.get_popover():
            self.discover(widget.get_popover())
        if isinstance(widget, Gtk.Container):
            for child in widget.get_children():
                self.discover(child)

    def register(self, w):
        key = w.get_name()
        if hasattr(w, "midi_origin"):
            control = self.maps.controls.get(key)
            if control and control.w == w.midi_origin and control.face != w:
                # Never let a face in a hidden auxiliary window steal focus from a main-window face.
                if (control.face is not None
                        and control.face.get_toplevel() is self.window
                        and w.get_toplevel() is not self.window):
                    # All Mics and the chain can both expose this adjustment.
                    # MIDI learn should work on either face.
                    self.attach_face(w, key)
                    return
                control.face = w
                self.attach_face(w, key)
                def destroy(face):
                    if control.face == face:
                        control.face = None
                w.connect("destroy", destroy)
            return
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)+", key):
            return
        if key in self.maps.controls and self.maps.controls[key].w == w:
            return
        if not isinstance(w, (Gtk.Range, Gtk.SpinButton, NumberField, Gtk.Button, Gtk.ComboBox, Gtk.Expander,
                              Gtk.StackSwitcher, Gtk.ListBox, Gtk.TreeView, Gtk.Notebook)):
            return
        self.maps.controls[key] = control = WidgetControl(w)
        title = w.get_accessible().get_name() or key.split(".")[-1].replace("_", " ").title()
        if key.startswith("mic."):
            title = "Mic " + key.split(".")[1] + " · " + title
        self.target_label(key, title)
        self.attach_face(w, key)
        w.connect("destroy", self.forget, key)

    def attach_face(self, w, key):
        if getattr(w, "midi_gesture", None) is not None:
            return
        gesture = Gtk.GestureMultiPress.new(w)
        gesture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        def press(g, n, x, y):
            if self.maps.learning and w != self.toggle:
                event = g.get_last_event(g.get_current_sequence())
                target = Gtk.get_event_widget(event) if event else w
                while target and target != w:
                    nested = self.maps.controls.get(target.get_name())
                    if nested and nested.w == target:
                        return  # The more specific control gets its own capture gesture.
                    target = target.get_parent()
                g.set_state(Gtk.EventSequenceState.CLAIMED)
                self.select(key)
                # Open navigation popovers so their nested controls can be learned too.
                if isinstance(w, Gtk.MenuButton) and not hasattr(w, "midi_choices"):
                    w.set_active(True)
                elif isinstance(w, Gtk.Expander):
                    w.set_expanded(True)
        gesture.connect("pressed", press)
        w.midi_gesture = gesture
        # Release the gesture before GTK disconnects the widget's event handlers.
        w.connect("destroy", lambda face: setattr(face, "midi_gesture", None))
        w.connect_after("draw", self.draw, key)
        w.set_has_tooltip(True)
        w.connect("query-tooltip", self.tooltip, key)

    def forget(self, w, key):
        if self.closed or key not in self.maps.controls or self.maps.controls[key].w != w:
            return
        self.maps.release(key)
        del self.maps.controls[key]
        if key in self.maps.entries:
            self.target_label(key, key + " (unavailable)")
        else:
            self.target_label(key)
            if self.selected == key:
                self.select(None)

    def tooltip(self, w, x, y, keyboard, tip, key):
        entry = self.maps.entries.get(key)
        if not entry:
            return False
        tip.set_text("\n".join(filter(None, (w.get_tooltip_text(), source_label(entry["source"])))))
        return True

    def draw(self, w, cr, key):
        if not self.maps.learning:
            return False
        width, height = w.get_allocated_width(), w.get_allocated_height()
        cr.save()
        cr.set_source_rgba(.13, .25, .88, .20)
        cr.paint()
        selected = key == self.selected
        cr.set_source_rgb(*((.93, .46, .04) if selected else (.18, .25, .78)))
        cr.set_line_width(3 if selected else 1)
        cr.rectangle(1.5, 1.5, max(0, width-3), max(0, height-3))
        cr.stroke()
        entry = self.maps.entries.get(key)
        if entry:
            label = source_label(entry["source"], short=True)
            cr.set_font_size(10)
            cr.rectangle(0, 0, cr.text_extents(label).width+5, 13)
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(2, 10)
            cr.show_text(label)
        cr.restore()
        return False

    def poll(self):
        if self.closed:
            self.timer = None
            return False
        if not self.maps.learning and not self.maps.entries:
            self.input.close()
            self.status.set_text("")
            self.timer = None
            return False
        now = time.monotonic()
        before = set(self.input.sources)
        self.input.collect_scan()
        for name in before - self.input.sources.keys():
            self.maps.disconnect(name)
        if now >= self.next_scan:
            self.input.scan()
            self.next_scan = now + 1
        self.maps.advance(now)
        if self.closed:
            self.timer = None
            return False
        events, lost = self.input.read()
        for name in lost:
            self.maps.disconnect(name)
        for received, event in events:
            if self.closed:
                self.timer = None
                return False
            bound = self.maps.event(event, now)
            if self.closed:
                self.timer = None
                return False
            if bound:
                self.show_options()
                if bound in self.maps.controls:
                    self.maps.controls[bound].redraw()
            self.latency = (self.input.lib.desk_midi_now()-received)/1000
        if self.closed:
            self.timer = None
            return False
        if now >= self.next_label:
            count = len(self.input.sources)
            text = f"MIDI · {count} input{'s' if count != 1 else ''}" if self.input.handle else "MIDI · JACK unavailable"
            if self.latency is not None:
                text += f" · {self.latency:.1f} ms input"
            if text != self.status.get_text():
                self.status.set_text(text)
            self.next_label = now + .2
        return True

    def close(self):
        if self.closed:
            return
        self.closed = True
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        if self.hook:
            GObject.remove_emission_hook(Gtk.Widget, "map", self.hook)
            self.hook = None
        self.maps.held.clear()
        self.maps.ramps.clear()
        self.maps.armed = None
        self.maps.learning = False
        self.input.shutdown()
