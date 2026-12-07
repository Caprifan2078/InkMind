package org.inkmind.app;

import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.concurrent.*;

public final class PhotoModelCommitTest {
    private static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args)throws Exception{
        ExecutorService worker=Executors.newSingleThreadExecutor();
        try{
            for(int i=0;i<500;i++){
                PhotoOcrCancellation token=new PhotoOcrCancellation();
                CountDownLatch ready=new CountDownLatch(1),proceed=new CountDownLatch(1);
                Future<Boolean> result=worker.submit(()->{
                    token.attach();try{ready.countDown();
                        while(proceed.getCount()!=0)Thread.yield();
                        return token.beginCommit();
                    }finally{token.detach();}
                });
                check(ready.await(5,TimeUnit.SECONDS));check(token.cancel());proceed.countDown();
                check(!result.get(5,TimeUnit.SECONDS));check(token.isCancelled());
            }
            for(int i=0;i<500;i++){
                PhotoOcrCancellation token=new PhotoOcrCancellation();
                CountDownLatch committed=new CountDownLatch(1),proceed=new CountDownLatch(1);
                Future<Boolean> result=worker.submit(()->{
                    token.attach();try{check(token.beginCommit());committed.countDown();
                        while(proceed.getCount()!=0)Thread.yield();
                        return !Thread.currentThread().isInterrupted();
                    }finally{token.detach();}
                });
                check(committed.await(5,TimeUnit.SECONDS));check(!token.cancel());proceed.countDown();
                check(result.get(5,TimeUnit.SECONDS));check(!token.isCancelled());
            }
            check(worker.submit(()->!Thread.currentThread().isInterrupted()).get(5,TimeUnit.SECONDS));
        }finally{worker.shutdownNow();}
        System.out.println("PASS: 1000 model commit/cancel boundary scenarios; worker interruption does not leak");
    }
}
