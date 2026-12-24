#include <jack/jack.h>
#include "LivePitch.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include <thread>

// This client owns its short-window Rubber Band build and processes only its JACK ports.
namespace {
static_assert(std::atomic<bool>::is_always_lock_free);
std::atomic<bool> stopped{false};
void stop(int) { stopped.store(true); }
void serverStopped(void *) { stopped.store(true); }

struct Pitch {
    karaoke_four::LivePitch shifter;
    double steps;
    jack_port_t *input;
    jack_port_t *output;

    static int process(jack_nframes_t frames, void *context) {
        auto *pitch = static_cast<Pitch *>(context);
        auto *in = static_cast<const float *>(jack_port_get_buffer(pitch->input, frames));
        auto *out = static_cast<float *>(jack_port_get_buffer(pitch->output, frames));

        pitch->shifter.process(in, out, frames, pitch->steps, true);
        return 0;
    }
};
}

int main(int argc, char **argv) {
    char *end = nullptr;
    double semitones = argc == 2 ? std::strtod(argv[1], &end) : 0;
    if (argc != 2 || end == argv[1] || *end || !std::isfinite(semitones) || std::abs(semitones) > 12) {
        std::fprintf(stderr, "Usage: karaoke-live-pitch SEMITONES (from -12 to +12)\n");
        return 2;
    }
    // Close the client before freeing any callback state, including on failure.
    std::unique_ptr<Pitch> pitch;
    std::unique_ptr<jack_client_t, decltype(&jack_client_close)> client(
        jack_client_open("KaraokePitch", JackNoStartServer, nullptr), jack_client_close);
    if (!client) {
        std::fprintf(stderr, "Open a JACK or PipeWire audio server before starting the pitch monitor.\n");
        return 1;
    }
    const unsigned rate = jack_get_sample_rate(client.get());
    pitch.reset(new Pitch{karaoke_four::LivePitch(rate, semitones), semitones});
    if (!pitch->shifter.ready()) return 1;
    pitch->input = jack_port_register(client.get(), "mic", JACK_DEFAULT_AUDIO_TYPE, JackPortIsInput, 0);
    pitch->output = jack_port_register(client.get(), "shifted", JACK_DEFAULT_AUDIO_TYPE, JackPortIsOutput, 0);
    if (!pitch->input || !pitch->output || jack_set_process_callback(client.get(), Pitch::process, pitch.get())) return 1;
    jack_on_shutdown(client.get(), serverStopped, nullptr);
    std::signal(SIGINT, stop);
    std::signal(SIGTERM, stop);
    if (jack_activate(client.get())) return 1;
    std::printf("%s -> %s (%+.2f semitones at %u Hz)\n",
                jack_port_name(pitch->input), jack_port_name(pitch->output), semitones, rate);
    std::fflush(stdout);
    while (!stopped) std::this_thread::sleep_for(std::chrono::milliseconds(50));
    return 0;
}
