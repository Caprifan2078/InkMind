package org.inkmind.app;

/** One warm recognizer at a time. Access is confined to the Activity main thread. */
final class RecognitionClientCache<T extends AutoCloseable> {
    private String key;
    private T client;

    T get(String requested) {
        return client != null && requested.equals(key) ? client : null;
    }

    T getOrCreate(String requested, java.util.function.Supplier<T> factory) {
        T existing = get(requested);
        if (existing != null) return existing;
        clear();
        T fresh = java.util.Objects.requireNonNull(factory.get());
        key = requested;
        client = fresh;
        return fresh;
    }

    void clear() {
        T old = client;
        client = null;
        key = null;
        if (old != null) {
            try { old.close(); }
            catch (Exception e) { System.err.println("InkMind recognizer close: " + e.getClass().getSimpleName()); }
        }
    }
}
