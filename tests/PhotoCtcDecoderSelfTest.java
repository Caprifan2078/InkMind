package org.inkmind.app;
import java.util.Random;

public final class PhotoCtcDecoderSelfTest {
    static final String[] ALPHABET = {"", "а", "б", " ", "ё", "🙂"};
    static void eq(String actual, String expected) {
        if (!actual.equals(expected)) throw new AssertionError(actual + " != " + expected);
    }
    static float[][] scores(int[] ids) {
        float[][] out = new float[ids.length][ALPHABET.length];
        for (int i=0;i<ids.length;i++) out[i][ids[i]]=1;
        return out;
    }
    static void reject(Runnable test) {
        try {test.run();} catch (IllegalArgumentException expected) {return;}
        throw new AssertionError("Invalid CTC accepted");
    }
    public static void main(String[] args) {
        eq(PhotoCtcDecoder.decode(scores(new int[]{1,1,0,1,3,2,2,4,5}),ALPHABET),"аа бё🙂");
        eq(PhotoCtcDecoder.decode(new float[0][],ALPHABET),"");
        eq(PhotoCtcDecoder.decode(new float[][]{{1,1,1,1,1,1}},ALPHABET),"");
        Random random = new Random(7);
        for (int trial=0;trial<10000;trial++) {
            int[] ids=new int[random.nextInt(128)];
            StringBuilder oracle=new StringBuilder();
            for (int i=0;i<ids.length;i++) ids[i]=random.nextInt(ALPHABET.length);
            for (int i=0;i<ids.length;) {
                int value=ids[i++];
                while(i<ids.length&&ids[i]==value)i++;
                if(value!=0)oracle.append(ALPHABET[value]);
            }
            eq(PhotoCtcDecoder.decode(scores(ids),ALPHABET),oracle.toString());
        }
        reject(()->PhotoCtcDecoder.decode(new float[][]{{1}},ALPHABET));
        reject(()->PhotoCtcDecoder.decode(new float[][]{{Float.NaN,1,2,3,4,5}},ALPHABET));
        reject(()->PhotoCtcDecoder.decode(new float[][]{{0,1,2,3,4,Float.POSITIVE_INFINITY}},ALPHABET));
        reject(()->PhotoCtcDecoder.decode(scores(new int[]{1}),new String[]{"",""}));
        reject(()->PhotoCtcDecoder.decode(new float[8193][],ALPHABET));
        System.out.println("PASS: 10000 random CTC sequences, repeated symbols, blank, tie, Unicode and malformed tensor guards");
    }
}
