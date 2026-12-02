package org.inkmind.app;

public class InkTimelineTest {
    private static void check(long a,long b) { if (a!=b) throw new AssertionError(a+" != "+b); }
    public static void main(String[] args) {
        InkTimeline t=new InkTimeline();
        long epoch=1760000000000L;
        check(t.add(epoch),0);check(t.add(epoch+5),5);
        check(t.add(epoch+3),5);check(t.add(epoch+12),12);
        check(t.add(-1),12);check(t.add(Long.MAX_VALUE),Long.MAX_VALUE-epoch);
        InkTimeline zero=new InkTimeline();
        check(zero.add(-1),0);check(zero.add(100),100);check(zero.add(90),100);
        System.out.println("PASS: epoch, repeated/backwards timestamps, overflow boundary");
    }
}
