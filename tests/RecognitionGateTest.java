package org.inkmind.app;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;
public final class RecognitionGateTest {
    public static void main(String[] args) throws Exception {
        RecognitionGate g=new RecognitionGate();
        ExecutorService pool=Executors.newFixedThreadPool(12);
        for(int i=0;i<500;i++) {
            AtomicInteger wins=new AtomicInteger();
            long[] token={0};
            CountDownLatch start=new CountDownLatch(1);
            Future<?>[] jobs=new Future<?>[12];
            for(int j=0;j<jobs.length;j++) jobs[j]=pool.submit(()->{
                try {start.await();} catch(InterruptedException e){throw new RuntimeException(e);}
                long t=g.acquire();if(t!=0){wins.incrementAndGet();token[0]=t;}
            });
            start.countDown();for(Future<?> job:jobs)job.get();
            if(wins.get()!=1||g.acquire()!=0||g.finish(token[0]+1)||!g.finish(token[0])||g.finish(token[0])) throw new AssertionError("gate race");
        }
        // Timeout/cancel followed by a new request: late old callbacks must not
        // clear the new recognizer or unlock its gate.
        for(int i=0;i<10000;i++){
            long old=g.acquire();
            if(old==0||g.activeToken()!=old||!g.finish(old))throw new AssertionError("cancel");
            long fresh=g.acquire();
            if(fresh==0||fresh==old||g.finish(old)||g.activeToken()!=fresh||!g.finish(fresh)||g.activeToken()!=0)
                throw new AssertionError("stale callback");
        }
        long t=g.acquire();g.close();if(g.finish(t)||g.acquire()!=0)throw new AssertionError("closed gate");
        pool.shutdown();System.out.println("PASS: 500 rounds / 6000 concurrent acquisitions, stale completion and shutdown");
    }
}
