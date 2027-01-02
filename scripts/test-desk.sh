#!/usr/bin/env bash
set -euo pipefail
work=$(mktemp -d)
export KARAOKE_LYRICS_OFFLINE=1 KARAOKE_LYRIC_INDEX="$work/empty-lyric-index"
trap 'rm -rf "$work"' EXIT
if [[ ${1:-} != --playlist-installed ]]; then export KARAOKE_SONG_BUILDER_DB="$work/versions.sqlite3"; fi
cases=(discover -v -s tests -p 'test*.py')
if [[ ${1:-} == --source ]]; then
    export KARAOKE_DESK_ASSETS="$work/empty-desk-assets"
    cases=(-v test_side_by_side test_first_build test_midi_catalog test_repeating_parts test_local_midi_model test_starred_arrangements.StarredArrangements.test_full_performance_uses_the_recording_clock_and_separate_practice_words
           test_playlist_harmonies test_backing_harmonies test_voice_state test_midi_versions test_held_effects test_talk_box test_audio_routing
           test_polyphonic_carrier test_screens test_audience test_lyric_censor test_backup_handmade test_desk_stability test_routing test_takes test_mic_chain test_mic_effects test_throat test_dj_effects test_mic_tone test_lead_pitch test_vocal_toggle test_character_monitor test_homer_ready test_desk_chains test_two_player test_backing_instruments test_oke_recordings
           test_homer_timbre.HomerSound.test_character_voices_stay_silent_over_room_noise_and_keep_word_onsets
           test_performance_midi test_catalog_rhythm test_midi_reference test_sheet_music test_stem_phrasing test_scored_phrases test_stem_score_review test_import_bass test_song_import
           test_song_loops.SongLoops.test_import_preserves_pickup_and_gate_on_every_repeat
           test_loop_launch test_playback test_doin_it_right test_cowgirl_loops test_hang_with_me_acoustic
           test_tempo.RoomTempo.test_global_tempo_edit_keeps_a_pending_fractional_handoff_and_pitch
           test_tempo.RoomTempo.test_tempo_warp_keeps_an_off_center_stereo_stem_in_phase
           test_tempo.RoomTempo.test_native_transport_warps_each_measured_bar_and_preserves_wrap_phase
           test_tempo.RoomTempo.test_harmonizer_follows_leaders_note_changes_on_the_global_beat
           test_tempo.RoomTempo.test_legacy_prepared_main_discards_partial_bars_at_both_ends
           test_recording_parts.RecordingParts.test_sliding_effect_drum_hits_and_guitar_partials_are_not_separate_keys
           test_recording_parts.RecordingParts.test_source_pan_reaches_the_monitor_clear_hold_and_tal_synth)
elif [[ ${1:-} == --playlist || ${1:-} == --playlist-installed ]]; then
    cases=(-v test_desk_playlist test_shared_recordings)
    if [[ $1 == --playlist-installed ]]; then
        export KARAOKE_TEST_INSTALLED_PLAYLIST=1
    fi
elif [[ ${1:-} == --chains ]]; then
    cases=(-v test_desk_chains)
elif [[ ${1:-} == --performance-mix ]]; then
    cases=(-v test_desk_priority test_throat test_dj_effects test_mic_tone test_lead_pitch test_audio_routing.AudioRouting.test_dj_eq_kills_drums_and_midi_monitor_together
           test_mic_effects.MicEffects.test_four_faders_keep_their_ratios_through_the_compressors
           test_mic_effects.MicEffects.test_a_versions_backing_mic_setting_changes_three_rendered_mics_and_recalls_the_room)
elif [[ ${1:-} == --recorded-harmonies ]]; then
    cases=()
elif [[ ${1:-} == --stage ]]; then
    scripts/install-godot
    cases=(-v test_reading test_stage test_stage_agents test_stage_dashboard test_stage_ducks test_stage_films test_stage_heckler test_stage_kjslist test_stage_letters test_stage_office test_stage_picture test_stage_pinterest test_stage_status test_stage_toms)
elif [[ ${1:-} == --routing ]]; then
    cases=(-v test_side_by_side test_first_build test_backing_instruments test_playlist_harmonies test_backing_harmonies test_audio_routing test_dj_effects test_tempo test_held_effects test_talk_box test_atc_carrier test_vocoder_bass test_voice_state
           test_mic_effects.MicEffects.test_gate_closes_on_room_and_limiter_caps_only_its_mic_before_its_fader test_mic_chain test_oke_recordings)
elif [[ ${1:-} == --talk-box ]]; then
    cases=(-v test_talk_box)
elif [[ ${1:-} == --import-scope ]]; then
    cases=(-v test_song_import.SongRequests.test_desk_service_stop_leaves_codex_in_its_own_scope)
    export KARAOKE_TEST_IMPORT_SCOPE=1
fi
if [[ $# -gt 0 ]]; then
    config=${XDG_CONFIG_HOME:-"$HOME/.config"}/karaokeclash/runtime
    if [[ -z ${KARAOKE_RUNTIME:-} && -f $config ]]; then
        IFS= read -r KARAOKE_RUNTIME < "$config"
    fi
fi
if [[ -z ${KARAOKE_RUNTIME:-} ]]; then
    archive=KaraokePlayground-4-linux-x86_64.tar.gz
    curl --fail --silent --show-error --location --retry 3 \
        "https://github.com/holmesworcester/karaokeclash/releases/download/four-way-linux-clean/$archive" \
        --output "$work/$archive"
    (cd "$work" && echo "1328377b3cf47723d053606252f416dbcd226b2556586056a2d41b4620884048  $archive" | sha256sum -c -)
    tar -xzf "$work/$archive" -C "$work"
    KARAOKE_RUNTIME="$work/KaraokePlayground-4-linux-x86_64"
fi
if [[ ${1:-} == --midi-map ]]; then
    export KARAOKE_RUNTIME KARAOKE_TEST_MIDI=1
    export KARAOKE_STATE="$work/session.json" KARAOKE_IMPORTS="$work/songs" KARAOKE_DATA="$work/data"
    export KARAOKE_DESK_ASSETS="$work/assets" KARAOKE_MIDI_ZONE="$work/midi-zone"
    export PIPEWIRE_RUNTIME_DIR="$work/pw" PIPEWIRE_REMOTE=pipewire-0 PIPEWIRE_RATE=1/48000 PIPEWIRE_LATENCY=256/48000
    export KARAOKE_DESK_ENGINE
    KARAOKE_DESK_ENGINE=$(scripts/build-engine.sh "${KARAOKE_LINUX_BUILD:-$KARAOKE_RUNTIME/build/linux-four}")
    export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1
    export PYTHONPATH="$PWD/tests:$PWD/linux-four:$KARAOKE_RUNTIME/linux-four"
    mkdir -m 700 "$PIPEWIRE_RUNTIME_DIR" "$KARAOKE_IMPORTS"
    mkdir -p build/evidence
    pipewire >build/evidence/midi-pipewire.log 2>&1 &
    server=$!
    trap 'kill "$server" 2>/dev/null || true; wait "$server" 2>/dev/null || true; rm -rf "$work"' EXIT
    for attempt in {1..100}; do
        [[ -S "$PIPEWIRE_RUNTIME_DIR/$PIPEWIRE_REMOTE" ]] && break
        sleep .05
    done
    [[ -S "$PIPEWIRE_RUNTIME_DIR/$PIPEWIRE_REMOTE" ]]
    jack=()
    if command -v pw-jack >/dev/null; then jack=(pw-jack); fi
    xvfb-run -a -s "-screen 0 1920x1440x24" "${jack[@]}" /usr/bin/python3 -m unittest -v test_desk_midi
    exit
fi
if [[ $# == 0 ]]; then
    export KARAOKE_TEST_LIVE_DEADLINES=1
    export KARAOKE_TTS_MODEL_DIR="${KARAOKE_TTS_MODEL_DIR:-$work/kokoro-v1}"
    scripts/install-connected-speech "$KARAOKE_TTS_MODEL_DIR"
    export KARAOKE_TEST_CONNECTED_SPEECH=1
fi
if [[ ${1:-} != --performance-mix && ${1:-} != --stage ]]; then
    if [[ ${1:-} != --source && ${1:-} != --playlist ]]; then scripts/desk-data link; fi
    if [[ ${1:-} != --playlist* ]]; then
        scripts/install-backing-vocal-model
        scripts/install-downbeat-model
        scripts/install-key-model
        scripts/install-transcript-model
    fi
    scripts/install-pitch-model
    scripts/install-tal-vst3
    scripts/install-chorale-vst3
fi
KARAOKE_DESK_ENGINE=$(scripts/build-engine.sh "${KARAOKE_LINUX_BUILD:-$KARAOKE_RUNTIME/build/linux-four}")
export KARAOKE_STATE="$work/session.json"
if [[ ${1:-} != --playlist-installed ]]; then export KARAOKE_MIDI_ZONE="$work/midi-zone"; fi
# Keep installed recordings in catalog tests, with a private request queue.
installed_songs=$(PYTHONPATH="$KARAOKE_RUNTIME/linux-four" /usr/bin/python3 -c 'from library import IMPORTS; print(IMPORTS.resolve())')
export KARAOKE_IMPORTS="$work/songs"
mkdir "$KARAOKE_IMPORTS"
for manifest in "$installed_songs"/*/song.json; do
    [[ -f $manifest ]] || continue
    folder=${manifest%/*}
    if [[ ${1:-} == --playlist-installed ]]; then
        # Private directory entries allow the mixer to replace a derived cache
        # without writing to an installed import or exposing the live job queue.
        cp -as "$folder" "$KARAOKE_IMPORTS/${folder##*/}"
    else
        ln -s "$folder" "$KARAOKE_IMPORTS/${folder##*/}"
    fi
done
export KARAOKE_DESK_ENGINE
export PYTHONPATH="$PWD/tests:$PWD/linux-four:$KARAOKE_RUNTIME/linux-four"
export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS=1
if [[ ${1:-} == --recorded-harmonies ]]; then
    /usr/bin/python3 tests/check_recorded_harmonies.py
    /usr/bin/python3 tests/check_pop_harmonies.py
else
    if [[ ${cases[0]} == discover ]]; then
        xvfb-run -a /usr/bin/python3 -m unittest "${cases[@]}"
    else
        # Each process draws two films at a time. This leaves half of the desk's GPU to a show.
        if [[ $1 == --stage ]]; then export KARAOKE_TESTS_AT_ONCE=${KARAOKE_TESTS_AT_ONCE:-$(( ($(nproc) + 7) / 8 ))}; fi
        /usr/bin/python3 tests/side_by_side.py "${cases[@]:1}"
    fi
fi
