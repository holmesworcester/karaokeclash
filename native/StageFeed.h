#pragma once
#include "StageStudy.h"
#include <chrono>
#include <cstddef>
#include <cstring>
#include <fcntl.h>
#include <memory>
#include <mutex>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <thread>
#include <unistd.h>

// Everything the game stage draws from, in one small block of shared memory: the room clock,
// each mic's voice, the music's energy and the words that just landed. stage/core/feed.gd reads it.
namespace stage {
constexpr unsigned mics = 4;

struct FeedMark {
    int64_t id;
    double bar;
    int32_t lane, kind, grade;
    float late, share;
    uint32_t streak;
};
struct FeedLane {
    float voice, pitch, clarity, want, onPitch, power;
    uint32_t streak, landed;
    int32_t singing, character;
    float level, habit;
};
struct FeedFrame {
    uint32_t magic, version, seq, playing; // A whole frame has the same number in `seq` and `tail`.
    double bar, rate;   // Room bars, and how many pass in a second.
    int64_t at, now;    // Nanoseconds: when `bar` was true, and when this was written.
    uint32_t jumps, marks;
    float music[4];     // Bass, middle, treble and all of it.
    uint32_t spare[2];
    FeedLane lanes[mics];
    FeedMark ring[64];
    uint32_t tail, unused;
};
static_assert(sizeof(FeedMark) == 40 && sizeof(FeedLane) == 48);
static_assert(offsetof(FeedFrame, lanes) == 80 && offsetof(FeedFrame, ring) == 272 && sizeof(FeedFrame) == 2840);

class Feed {
public:
    EarRing ears[mics], music;

    Feed() {
        for (auto &row : leaks) std::fill(std::begin(row), std::end(row), -18.f); // Until it is known.
        for (auto &levels : lately) levels = {-120, -120};
    }
    ~Feed() { close(); }

    // Audio thread, once a callback.
    void tick(double bar, double rate, bool playing, bool jumped) {
        const unsigned at = clockSeq.load(std::memory_order_relaxed);
        clockSeq.store(at + 1, std::memory_order_relaxed);
        std::atomic_thread_fence(std::memory_order_release);
        clockBar.store(bar, std::memory_order_relaxed);
        clockRate.store(playing ? rate : 0, std::memory_order_relaxed);
        clockAt.store(steady(), std::memory_order_relaxed);
        clockPlaying.store(playing, std::memory_order_relaxed);
        if (jumped) clockJumps.fetch_add(1, std::memory_order_relaxed);
        clockSeq.store(at + 2, std::memory_order_release);
    }

    // Control thread from here on. With no path the caller pumps by hand, as an offline render does.
    bool open(const char *path) {
        close();
        if (path && *path) {
            const int file = ::open(path, O_RDWR | O_CREAT | O_CLOEXEC, 0600);
            if (file < 0) return false;
            void *memory = MAP_FAILED;
            if (ftruncate(file, sizeof(FeedFrame)) == 0)
                memory = mmap(nullptr, sizeof(FeedFrame), PROT_READ | PROT_WRITE, MAP_SHARED, file, 0);
            ::close(file);
            if (memory == MAP_FAILED) return false;
            shared = static_cast<FeedFrame *>(memory);
        }
        for (auto &ear : ears) ear.arm(true);
        music.arm(true);
        if (shared) {
            running.store(true);
            worker = std::thread([this] {
                setpriority(PRIO_PROCESS, id_t(syscall(SYS_gettid)), 5);
                while (running.load()) {
                    pump();
                    std::this_thread::sleep_for(std::chrono::milliseconds(4));
                }
            });
        }
        return true;
    }
    void close() {
        running.store(false);
        if (worker.joinable()) worker.join();
        for (auto &ear : ears) ear.arm(false);
        music.arm(false);
        if (shared) munmap(shared, sizeof(FeedFrame));
        shared = nullptr;
    }
    void page(int lane, std::vector<Word> words) {
        std::lock_guard<std::mutex> hold(lock);
        judges[lane].set(std::move(words));
    }
    void restart(int lane) {
        std::lock_guard<std::mutex> hold(lock);
        judges[lane].restart();
    }
    // Hands over marks nobody has read yet, for the desk's own log and for tests.
    int marks(FeedMark *out, int room) {
        std::lock_guard<std::mutex> hold(lock);
        int count = 0;
        if (frame.marks - told > 64) told = frame.marks - 64;
        for (; told != frame.marks && count < room; ++told) out[count++] = frame.ring[told % 64];
        return count;
    }
    FeedFrame snapshot() {
        std::lock_guard<std::mutex> hold(lock);
        return frame;
    }
    void pump() {
        std::lock_guard<std::mutex> hold(lock);
        for (unsigned j = 0; j < mics; ++j) {
            looks[j].clear();
            while (const auto *slot = ears[j].next()) {
                listeners[j].listen(*slot, [&](const Heard &now) { looks[j].push_back(now); });
                ears[j].done();
            }
        }
        for (unsigned j = 0; j < mics; ++j) {
            auto &lane = frame.lanes[j];
            for (size_t i = 0; i < looks[j].size(); ++i) {
                Heard &now = looks[j][i];
                if (overheard(j, i)) {
                    now.attack = 0;
                    now.pitch = -1;
                    now.singing = false;
                }
                judges[j].listen(now, [&](const Mark &m) {
                    frame.ring[frame.marks % 64] = {m.id, m.bar, int32_t(j), m.kind, m.grade, m.late, m.share, m.streak};
                    ++frame.marks;
                });
                const float loud = now.singing ? std::clamp((now.level - now.loud + 26) / 26, 0.f, 1.f) : 0.f;
                lane.voice += (loud > lane.voice ? .7f : .12f) * (loud - lane.voice);
                lane.pitch = now.pitch;
                lane.clarity = now.clarity;
                lane.singing = now.singing;
                lane.character = now.voice;
                lane.level = now.level;
            }
            idle[j] = looks[j].empty() ? idle[j] + 1 : 0;
            if (idle[j] > 20) { // The mic is off or the song has stopped.
                lane.voice *= .9f;
                lane.pitch = -1;
                lane.singing = 0;
            }
            const auto &judge = judges[j];
            lane.want = judge.want;
            lane.onPitch = judge.onPitch;
            lane.power = judge.power;
            lane.streak = judge.streak;
            lane.landed = judge.landed;
            lane.habit = judge.usual();
        }
        while (const auto *slot = music.next()) {
            for (unsigned i = 0; i < slot->frames; ++i) hearMusic(slot->audio[i]);
            music.done();
        }
        unsigned before;
        do {
            before = clockSeq.load(std::memory_order_acquire);
            frame.bar = clockBar.load(std::memory_order_relaxed);
            frame.rate = clockRate.load(std::memory_order_relaxed);
            frame.at = clockAt.load(std::memory_order_relaxed);
            frame.playing = clockPlaying.load(std::memory_order_relaxed);
            frame.jumps = clockJumps.load(std::memory_order_relaxed);
            std::atomic_thread_fence(std::memory_order_acquire);
        } while (before % 2 || before != clockSeq.load(std::memory_order_relaxed));
        frame.now = steady();
        frame.magic = 0x4754534b; // "KSTG"
        frame.version = 1;
        if (!shared) return;
        // A reader copies upwards. It has a whole frame if nobody had begun the next one by the
        // time that it reached the tail.
        const uint32_t serial = ++frame.seq;
        auto word = [this](size_t at) { return reinterpret_cast<std::atomic<uint32_t> *>(reinterpret_cast<char *>(shared) + at); };
        word(offsetof(FeedFrame, tail))->store(serial, std::memory_order_relaxed);
        std::atomic_thread_fence(std::memory_order_release);
        constexpr size_t head = offsetof(FeedFrame, seq), body = offsetof(FeedFrame, playing);
        std::memcpy(shared, &frame, head);
        std::memcpy(reinterpret_cast<char *>(shared) + body, reinterpret_cast<const char *>(&frame) + body,
                    offsetof(FeedFrame, tail) - body);
        std::atomic_thread_fence(std::memory_order_release);
        word(head)->store(serial, std::memory_order_relaxed);
    }

private:
    // A mic also picks up whoever sings beside it. While it is not this singer's turn, whatever it
    // hears of the others is that spill. In their turn, only what is louder than the spill is theirs.
    bool overheard(unsigned j, size_t i) {
        const float level = looks[j][i].level;
        lately[j] = {lately[j][1], level};
        bool spill = false;
        for (unsigned k = 0; k < mics; ++k) {
            if (k == j || looks[k].empty()) continue;
            const Heard &other = looks[k][std::min(i, looks[k].size() - 1)];
            const float theirs = std::max({other.level, lately[k][0], lately[k][1]});
            if (theirs < std::max(-58.f, other.loud - 15)) continue;
            float &leak = leaks[j][k];
            if (!judges[j].turn && judges[k].turn) leak += .01f * (std::clamp(level - theirs, -30.f, 0.f) - leak);
            spill |= level < theirs + std::min(0.f, leak + 4);
        }
        return spill;
    }
    static int64_t steady() {
        return std::chrono::duration_cast<std::chrono::nanoseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();
    }
    // Follow each part of the music against its own recent peak, so a quiet verse still moves.
    void hearMusic(float x) {
        low += .0196f * (x - low);     // 150 Hz
        mid += .2304f * (x - mid);     // 2 kHz
        const float parts[4] = {low, mid - low, x - mid, x};
        for (int i = 0; i < 4; ++i) energy[i] += parts[i] * parts[i];
        if (++counted < hop) return;
        counted = 0;
        for (int i = 0; i < 4; ++i) {
            const float now = std::sqrt(energy[i] / hop);
            energy[i] = 0;
            top[i] = std::max({top[i] * .9992f, now, 1e-3f});
            const float share = now / top[i];
            frame.music[i] += (share > frame.music[i] ? .8f : .1f) * (share - frame.music[i]);
        }
    }

    std::atomic<unsigned> clockSeq{0}, clockJumps{0};
    std::atomic<double> clockBar{0}, clockRate{0};
    std::atomic<int64_t> clockAt{0};
    std::atomic<int> clockPlaying{0};
    std::mutex lock; // Never touched by the audio thread.
    std::vector<Heard> looks[mics];
    std::array<float, 2> lately[mics]; // Each mic's last two levels.
    float leaks[mics][mics];           // How much of each other mic this one picks up, in dB.
    Ear listeners[mics];
    Judge judges[mics];
    unsigned idle[mics]{}, told = 0, counted = 0;
    float low = 0, mid = 0, energy[4]{}, top[4]{};
    FeedFrame frame{};
    FeedFrame *shared = nullptr;
    std::thread worker;
    std::atomic<bool> running{false};
};
} // namespace stage
