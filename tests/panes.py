"""Give the desk's panes their songs, as a playlist entry does."""


def assign(desk, lane, song, field="lyrics"):
    desk.set_song_assignment(lane, field, song)
    desk.configure()
    desk.assignment_changed(lane + 1)


def play_from(desk, pane):
    """This pane's song is the backing now."""
    desk.active_source_slot = pane
    desk.select_source()


def play_mix(desk, pane, mix):
    """"full" or "stripped", the drums alone."""
    desk.strips[pane - 1]["playback_mode"] = mix
    desk.select_source()
