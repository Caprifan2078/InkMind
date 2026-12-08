package org.inkmind.app;

/** Greedy CTC decoder for a single recognition crop. No Android dependencies. */
public final class PhotoCtcDecoder {
    private PhotoCtcDecoder() {}
    public static String decode(float[][] scores, String[] alphabet) {
        if (scores == null || alphabet == null || alphabet.length < 2 || alphabet.length > 65536 || scores.length > 8192)
            throw new IllegalArgumentException("Invalid CTC dimensions");
        for (int i = 1; i < alphabet.length; i++)
            if (alphabet[i] == null || alphabet[i].isEmpty()) throw new IllegalArgumentException("Invalid CTC alphabet");
        StringBuilder text = new StringBuilder();
        int previous = 0;
        for (float[] row : scores) {
            if (row == null || row.length != alphabet.length) throw new IllegalArgumentException("Invalid CTC row");
            int best = 0;
            for (int i = 0; i < row.length; i++) {
                if (!Float.isFinite(row[i])) throw new IllegalArgumentException("Nonfinite CTC score");
                if (row[i] > row[best]) best = i;
            }
            if (best != 0 && best != previous) {
                if (text.length() + (long) alphabet[best].length() > 200000) throw new IllegalArgumentException("CTC output too long");
                text.append(alphabet[best]);
            }
            previous = best;
        }
        return text.toString();
    }
}
