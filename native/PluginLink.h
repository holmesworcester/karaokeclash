#pragma once
#include "ScoredVst.h"
#include <atomic>
#include <semaphore.h>

// Memory shared by the desk and one plug-in process. Sound is numbered from the first sample sent. The desk cuts
// its blocks at words, but some plug-ins only work with even ones, so they always get `block` samples.
struct PluginLink {
    static constexpr unsigned ring = 8192, block = 256, maxParameters = 1024, maxNotes = 1024;
    enum State : int { starting, ready, failed };
    enum Fd : int { memory = 3, control = 4 };
    struct Note { uint64_t at; uint8_t key; bool on; };
    // The control socket answers with the plug-in's own text for a value, or the value for a text.
    struct Ask { int index; float value; char text[128]; };

    std::atomic<int> state;
    char message[512]; // The plug-in's name, or why it did not start.
    int count, latency;
    bool sidechain, midi;
    std::atomic<bool> realtime;
    TalParameter parameters[maxParameters];
    std::atomic<float> target[maxParameters];

    sem_t work, answer;
    std::atomic<bool> wait;            // An offline render waits for the sound instead of the clock.
    std::atomic<float> bpm;
    std::atomic<uint64_t> written, used, rendered;
    std::atomic<uint32_t> noteCount;
    Note notes[maxNotes];
    float mic[ring], carrier[2][ring], wet[2][ring];
};
static_assert(std::atomic<uint64_t>::is_always_lock_free && std::atomic<float>::is_always_lock_free);
