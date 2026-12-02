package org.inkmind.app;

/** Keep the pen sequence, but do not pass epoch timestamps into the recognizer. */
final class InkTimeline {
    private long base = -1;
    private long last;
    long add(long timestamp) {
        long value = Math.max(0L, timestamp);
        if (base < 0) base = value;
        last = Math.max(last, value);
        return last - base;
    }
}
