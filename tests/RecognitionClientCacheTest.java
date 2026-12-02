package org.inkmind.app;

public class RecognitionClientCacheTest {
    private static class Client implements AutoCloseable {
        int closes;
        @Override public void close() { closes++; }
    }
    private static void check(boolean b) { if (!b) throw new AssertionError(); }
    public static void main(String[] args) {
        RecognitionClientCache<Client> c = new RecognitionClientCache<>();
        Client ru = new Client(), en = new Client();
        check(c.get("ru") == null);
        check(c.getOrCreate("ru", () -> ru) == ru);
        for (int i=0;i<10000;i++)
            check(c.getOrCreate("ru", () -> {throw new AssertionError("unnecessary creation");}) == ru);
        check(ru.closes == 0);
        check(c.getOrCreate("en", () -> en) == en);
        check(ru.closes == 1 && c.get("ru") == null);
        c.clear(); c.clear();
        check(en.closes == 1 && c.get("en") == null);
        try { c.getOrCreate("ru", () -> {throw new IllegalStateException();}); throw new AssertionError(); }
        catch (IllegalStateException expected) {}
        check(c.get("ru") == null);
        System.out.println("PASS: 10000 warm requests, language switch, failed factory, idempotent release");
    }
}
