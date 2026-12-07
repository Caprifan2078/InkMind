package org.inkmind.app;

import java.util.concurrent.*;

public final class PhotoOcrCancellationTest {
    private static void check(boolean v){if(!v)throw new AssertionError();}
    public static void main(String[] args)throws Exception{
        ExecutorService pool=Executors.newSingleThreadExecutor();
        try{
            for(int i=0;i<500;i++){
                PhotoOcrCancellation token=new PhotoOcrCancellation();token.cancel();
                check(pool.submit(()->{token.attach();try{return token.isCancelled()&&Thread.currentThread().isInterrupted();}finally{token.detach();}}).get(2,TimeUnit.SECONDS));
                check(pool.submit(()->!Thread.currentThread().isInterrupted()).get(2,TimeUnit.SECONDS));
            }
            for(int i=0;i<500;i++){
                PhotoOcrCancellation token=new PhotoOcrCancellation();CountDownLatch ready=new CountDownLatch(1);
                Future<Boolean> result=pool.submit(()->{token.attach();ready.countDown();try{Thread.sleep(10000);return false;}catch(InterruptedException expected){return token.isCancelled();}finally{token.detach();}});
                check(ready.await(2,TimeUnit.SECONDS));token.cancel();check(result.get(2,TimeUnit.SECONDS));
                check(pool.submit(()->!Thread.currentThread().isInterrupted()).get(2,TimeUnit.SECONDS));
            }
            for(int i=0;i<500;i++){
                PhotoOcrCancellation token=new PhotoOcrCancellation();
                pool.submit(()->{token.attach();token.detach();}).get(2,TimeUnit.SECONDS);
                CountDownLatch ready=new CountDownLatch(1),release=new CountDownLatch(1);
                Future<Boolean> next=pool.submit(()->{ready.countDown();try{return release.await(2,TimeUnit.SECONDS)&&!Thread.currentThread().isInterrupted();}catch(InterruptedException e){return false;}});
                check(ready.await(2,TimeUnit.SECONDS));token.cancel();release.countDown();check(next.get(2,TimeUnit.SECONDS));check(token.isCancelled());
            }
            System.out.println("PASS: 1500 cancellation scenarios (before start, active worker, late cancellation); next request not interrupted");
        }finally{pool.shutdownNow();}
    }
}
