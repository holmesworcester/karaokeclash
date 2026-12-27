#pragma once
#include <atomic>
#include <cmath>
#include <type_traits>

// Something a written word can hold for as long as it is sung. Only the audio thread holds and drops.
struct Holdable {
    // A voice takes time to pass through the mic's chain, so each part of it meets a word a little later.
    enum Stage { tuning, voice, level, stages };
    int stage = level;
    virtual void write(float) {} // The desk's own value. A plug-in's settings have their own way in.
    virtual void hold(float value) = 0;
    virtual void keep() = 0; // Take back the value just dropped.
    virtual void drop() = 0;
    virtual bool held() const = 0;
protected:
    ~Holdable() = default;
};

// A mic setting. The desk writes its own value at any time. A held value lies over it and leaves it
// alone, so the end of a word returns to whatever the desk has in force by then.
template <class T> class Dial final : public Holdable {
    std::atomic<T> value;
    T over{};
    bool holding = false;
    static T round(float next) {
        if constexpr (std::is_same_v<T, bool>) return next != 0;
        else if constexpr (std::is_integral_v<T>) return T(std::lround(next));
        else return next;
    }
public:
    Dial(T start = T{}) : value(start) {}
    T operator=(T next) { value.store(next); return next; }
    T load() const { return holding ? over : value.load(); }
    operator T() const { return load(); }
    T written() const { return value.load(); }
    void write(float next) override { value.store(round(next)); }
    void hold(float next) override {
        over = round(next);
        holding = true;
    }
    void keep() override { holding = true; }
    void drop() override { holding = false; }
    bool held() const override { return holding; }
};
