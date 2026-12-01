package org.inkmind.app;

import java.io.IOException;
import java.io.OutputStream;
import java.util.Base64;

/** Decode a data URL's base64 payload in bounded chunks instead of allocating
 * a second full-size byte array. No Android dependency. */
final class ExportPayload {
    static final int MAX_ENCODED = 140_000_000;
    static final int CHUNK = 64 * 1024; // divisible by four

    static long decode(String encoded, OutputStream output) throws IOException {
        if (encoded == null || encoded.length() > MAX_ENCODED || (encoded.length() & 3) != 0)
            throw new IllegalArgumentException("Некорректный размер экспорта");
        int padding = encoded.indexOf('=');
        if (padding >= 0 && (padding < encoded.length() - 2 || !encoded.substring(padding).matches("={1,2}")))
            throw new IllegalArgumentException("Некорректный Base64");
        Base64.Decoder decoder = Base64.getDecoder();
        long bytes = 0;
        for (int i = 0; i < encoded.length(); i += CHUNK) {
            if (Thread.currentThread().isInterrupted()) throw new IOException("Экспорт прерван");
            byte[] data = decoder.decode(encoded.substring(i, Math.min(encoded.length(), i + CHUNK)));
            output.write(data);
            bytes += data.length;
        }
        return bytes;
    }

    private ExportPayload() {}
}
