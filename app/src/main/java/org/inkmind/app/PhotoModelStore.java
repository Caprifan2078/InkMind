package org.inkmind.app;

import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Bounded import of an explicitly selected, pinned model into private storage. */
public final class PhotoModelStore {
    public static final long MEDIUM_SIZE = 62764959L;
    public static final String MEDIUM_SHA = "997e543cc73c2f99935fce99a79a74a5165602c816e15cf2b3e923e5a3420ac0";
    private static final int BUFFER = 256 * 1024;
    private PhotoModelStore() {}
    private static MessageDigest digest() {
        try { return MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
    }
    private static String hex(byte[] bytes) {
        char[] chars = "0123456789abcdef".toCharArray();
        StringBuilder out = new StringBuilder(bytes.length * 2);
        for (byte b : bytes) { out.append(chars[(b & 255) >>> 4]); out.append(chars[b & 15]); }
        return out.toString();
    }
    public static boolean valid(File file, long size, String expected) throws IOException {
        if (!file.isFile() || Files.isSymbolicLink(file.toPath()) || file.length() != size) return false;
        MessageDigest hash = digest();
        byte[] buffer = new byte[BUFFER];
        long received = 0;
        try (InputStream in = new FileInputStream(file)) {
            int n;
            while ((n = in.read(buffer)) != -1) {
                if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
                if (n == 0) throw new IOException("Empty stream read");
                received += n;
                if (received > size) return false;
                hash.update(buffer, 0, n);
            }
        }
        if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
        return received == size && expected.equals(hex(hash.digest()));
    }
    public static void install(InputStream in, File destination, long size, String expected) throws IOException {
        install(in,destination,size,expected,null,null);
    }
    public static void install(InputStream in, File destination, long size, String expected,
                               PhotoOcrCancellation cancellation, java.util.function.LongConsumer progress) throws IOException {
        if (in == null || size <= 0 || size > 100_000_000L || expected == null || !expected.matches("[0-9a-f]{64}"))
            throw new IllegalArgumentException("Invalid model specification");
        if (Thread.currentThread().isInterrupted() || (cancellation!=null&&cancellation.isCancelled())) throw new InterruptedIOException();
        if (Files.isSymbolicLink(destination.toPath())) throw new IOException("Unexpected model path");
        File temp = File.createTempFile("photo-model-", ".part", destination.getParentFile());
        try {
            MessageDigest hash = digest();
            byte[] buffer = new byte[BUFFER];
            long received = 0;
            try (FileOutputStream out = new FileOutputStream(temp)) {
                int n;
                while ((n = in.read(buffer, 0, (int)Math.min(buffer.length, size - received + 1))) != -1) {
                    if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
                    if (n == 0) throw new IOException("Empty stream read");
                    received += n;
                    if (received > size) throw new IOException("Model exceeds expected size");
                    hash.update(buffer, 0, n); out.write(buffer, 0, n);
                    if(progress!=null)progress.accept(received);
                    if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
                }
                if (Thread.currentThread().isInterrupted()) throw new InterruptedIOException();
                if (received != size || !expected.equals(hex(hash.digest()))) throw new IOException("Model size or SHA-256 mismatch");
                out.getFD().sync();
            }
            if (Thread.currentThread().isInterrupted() || (cancellation!=null&&!cancellation.beginCommit())) throw new InterruptedIOException();
            Files.move(temp.toPath(), destination.toPath(), StandardCopyOption.ATOMIC_MOVE, StandardCopyOption.REPLACE_EXISTING);
        } finally { Files.deleteIfExists(temp.toPath()); }
    }
}
