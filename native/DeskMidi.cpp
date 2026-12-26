// Each source gets an independent JACK input and queue. Adding or removing one
// never deactivates the audio engine or interrupts another controller.
#include <jack/jack.h>
#include <jack/midiport.h>
#include <jack/ringbuffer.h>
#include <atomic>
#include <iterator>
#include <map>
#include <memory>
#include <mutex>
#include <set>
#include <string>

namespace {
struct Message {
    jack_time_t when, cycleEnd, received;
    unsigned char bytes[3];
};

struct Listener {
    jack_client_t *client = nullptr;
    jack_port_t *port = nullptr;
    jack_ringbuffer_t *queue = jack_ringbuffer_create(4096 * sizeof(Message));
    std::atomic<bool> overflow{false};
    std::atomic<bool> listening{false};

    static int process(jack_nframes_t frames, void *arg) {
        auto &self = *static_cast<Listener *>(arg);
        auto *buffer = jack_port_get_buffer(self.port, frames);
        if (!self.listening.load()) return 0;
        auto count = jack_midi_get_event_count(buffer);
        if (!count) return 0;
        auto first = jack_last_frame_time(self.client);
        auto end = jack_frames_to_time(self.client, first + frames);
        for (unsigned i = 0; i < count; ++i) {
            jack_midi_event_t e;
            if (jack_midi_event_get(&e, buffer, i) || e.size != 3) continue;
            auto kind = e.buffer[0] >> 4;
            if (kind != 8 && kind != 9 && kind != 11 && kind != 14) continue;
            Message msg{jack_frames_to_time(self.client, first + e.time), end, jack_get_time(), {e.buffer[0], e.buffer[1], e.buffer[2]}};
            if (jack_ringbuffer_write_space(self.queue) >= sizeof(msg))
                jack_ringbuffer_write(self.queue, reinterpret_cast<const char *>(&msg), sizeof(msg));
            else self.overflow = true;
        }
        return 0;
    }
    bool open(const char *source) {
        client = jack_client_open("Karaoke MIDI in", JackNoStartServer, nullptr);
        if (!client || !queue) return false;
        port = jack_port_register(client, "in", JACK_DEFAULT_MIDI_TYPE, JackPortIsInput, 0);
        return port && !jack_set_process_callback(client, process, this) && !jack_activate(client)
            && !jack_connect(client, source, jack_port_name(port));
    }
    ~Listener() {
        if (client) jack_client_close(client);
        if (queue) jack_ringbuffer_free(queue);
    }
};

struct Inputs {
    jack_client_t *watch = nullptr;
    std::atomic<bool> offline{false};
    std::map<std::string, std::unique_ptr<Listener>> listeners;
    std::mutex ports; // Only protects insertion/removal against the GTK queue reader.
    ~Inputs() {
        if (watch) jack_client_close(watch);
    }
};
}

extern "C" {
Inputs *desk_midi_open() {
    auto m = std::make_unique<Inputs>();
    m->watch = jack_client_open("Karaoke MIDI discovery", JackNoStartServer, nullptr);
    if (!m->watch) return nullptr;
    jack_on_shutdown(m->watch, [](void *p) { static_cast<Inputs *>(p)->offline = true; }, m.get());
    return m.release();
}
void desk_midi_close(Inputs *m) { delete m; }
int desk_midi_scan(Inputs *m) {
    if (!m || !m->watch || m->offline) return -1;
    auto ports = jack_get_ports(m->watch, nullptr, JACK_DEFAULT_MIDI_TYPE, JackPortIsOutput);
    std::set<std::string> current;
    if (ports) {
        for (unsigned i = 0; ports[i]; ++i) current.insert(ports[i]);
        jack_free(ports);
    }
    for (auto it = m->listeners.begin(); it != m->listeners.end();) {
        if (current.count(it->first) && jack_port_connected_to(it->second->port, it->first.c_str())) {
            ++it;
            continue;
        }
        std::unique_ptr<Listener> removed;
        {
            std::lock_guard guard(m->ports);
            removed = std::move(it->second);
            it = m->listeners.erase(it);
        } // Close the JACK client without holding the reader lock.
    }
    for (auto &name : current) {
        if (m->listeners.count(name)) continue;
        auto source = std::make_unique<Listener>();
        if (source->open(name.c_str())) {
            std::lock_guard guard(m->ports);
            m->listeners.emplace(name, std::move(source));
        }
    }
    return static_cast<int>(m->listeners.size());
}
const char *desk_midi_source(Inputs *m, int index) {
    if (!m || index < 0) return nullptr;
    std::lock_guard guard(m->ports);
    if (size_t(index) >= m->listeners.size()) return nullptr;
    auto it = m->listeners.begin();
    std::advance(it, index);
    return it->first.c_str();
}
// The GTK thread reads whole events while the discovery worker sets up ports.
int desk_midi_read(Inputs *m, const char *name, Message *out, int capacity) {
    if (!m || !name || !out || capacity <= 0) return -1;
    std::lock_guard guard(m->ports);
    auto it = m->listeners.find(name);
    if (it == m->listeners.end()) return -1;
    auto &source = *it->second;
    if (!source.listening.load()) {
        source.listening = true;
        return -1; // Release held notes if the same port reappeared between scans.
    }
    if (source.overflow.exchange(false)) {
        jack_ringbuffer_read_advance(source.queue, jack_ringbuffer_read_space(source.queue));
        return -1;
    }
    auto bytes = jack_ringbuffer_read(source.queue, reinterpret_cast<char *>(out), capacity * sizeof(Message));
    return static_cast<int>(bytes / sizeof(Message));
}
uint64_t desk_midi_now() { return jack_get_time(); }
}
