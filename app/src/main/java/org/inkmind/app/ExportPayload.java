package org.inkmind.app;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Base64;

/** Decode a data URL's base64 payload in bounded chunks instead of allocating
 * a second full-size byte array. No Android dependency. */
final class ExportPayload {
    static final int MAX_ENCODED = 140_000_000;
    static final int CHUNK = 64 * 1024; // divisible by four
    static final long MAX_DECODED = 3L * MAX_ENCODED / 4;

    private static void interrupted() throws IOException {
        if (Thread.currentThread().isInterrupted()) throw new IOException("Экспорт прерван");
    }

    static long decode(String encoded, OutputStream output) throws IOException {
        interrupted();
        if (encoded == null || encoded.length() > MAX_ENCODED || (encoded.length() & 3) != 0)
            throw new IllegalArgumentException("Некорректный размер экспорта");
        int padding = encoded.indexOf('=');
        if (padding >= 0 && (padding < encoded.length() - 2 || !encoded.substring(padding).matches("={1,2}")))
            throw new IllegalArgumentException("Некорректный Base64");
        Base64.Decoder decoder = Base64.getDecoder();
        long bytes = 0;
        for (int i = 0; i < encoded.length(); i += CHUNK) {
            interrupted();
            byte[] data = decoder.decode(encoded.substring(i, Math.min(encoded.length(), i + CHUNK)));
            output.write(data);
            bytes += data.length;
        }
        interrupted();
        return bytes;
    }

    /** Read no more than expected+1 bytes, and never write the extra byte. */
    private static byte[] hashStream(InputStream input, OutputStream output, long expected) throws IOException {
        if (input == null || expected < 0 || expected > MAX_DECODED)
            throw new IOException("Некорректный размер файла");
        interrupted();
        MessageDigest hash;
        try { hash = MessageDigest.getInstance("SHA-256"); }
        catch (NoSuchAlgorithmException e) { throw new IllegalStateException(e); }
        byte[] buffer = new byte[CHUNK];
        long total = 0;
        while (true) {
            int limit = (int)Math.min(buffer.length, expected - total + 1);
            int n = input.read(buffer, 0, limit);
            interrupted();
            if (n == -1) break;
            if (n <= 0 || n > limit || total + n > expected)
                throw new IOException("Размер или чтение файла не совпадает");
            if (output != null) output.write(buffer, 0, n);
            interrupted();
            hash.update(buffer, 0, n);
            total += n;
        }
        if (total != expected) throw new IOException("Неполный файл");
        interrupted();
        return hash.digest();
    }

    static byte[] copy(InputStream input, OutputStream output, long expected) throws IOException {
        if (output == null) throw new IOException("Не удалось открыть файл");
        return hashStream(input, output, expected);
    }

    static void verify(InputStream input, long expected, byte[] digest) throws IOException {
        if (digest == null || digest.length != 32 || !MessageDigest.isEqual(digest, hashStream(input, null, expected)))
            throw new IOException("Контрольная сумма файла не совпадает");
    }

    private ExportPayload() {}
}
