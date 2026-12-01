package org.inkmind.app;

/** A cancelled UI request may still be running in ML Kit. Never queue another
 * expensive native request until the previous task actually terminates. */
final class RecognitionGate {
    private long sequence;
    private long active;
    private boolean closed;

    synchronized long acquire() {
        if (closed || active != 0) return 0;
        active = ++sequence;
        return active;
    }

    synchronized boolean finish(long token) {
        if (token == 0 || token != active) return false;
        active = 0;
        return !closed;
    }

    synchronized long activeToken() { return active; }

    synchronized void close() {
        closed = true;
        active = 0;
    }
}
