package org.inkmind.app;
import java.util.concurrent.atomic.AtomicInteger;
public final class RecognizerCacheTest{
    public static void main(String[] args){
        AtomicInteger created=new AtomicInteger(),closed=new AtomicInteger();
        RecognizerCache<Integer> c=new RecognizerCache<>(v->closed.incrementAndGet());
        for(int i=0;i<10000;i++)if(c.get("ru",created::incrementAndGet)!=1)throw new AssertionError("cache missed");
        if(created.get()!=1||closed.get()!=0)throw new AssertionError("reuse");
        if(c.get("en-US",created::incrementAndGet)!=2||closed.get()!=1)throw new AssertionError("switch");
        try{c.get("ru",()->{throw new IllegalStateException("factory");});throw new AssertionError("failure lost");}catch(IllegalStateException expected){}
        if(closed.get()!=2)throw new AssertionError("old resource leaked");
        if(c.get("ru",created::incrementAndGet)!=3)throw new AssertionError("recovery");
        c.clear();c.clear();if(closed.get()!=3)throw new AssertionError("double close");
        RecognizerCache<Integer> bad=new RecognizerCache<>(v->{throw new IllegalStateException("close");});
        bad.get("ru",()->1);
        try{bad.clear();throw new AssertionError("close failure lost");}catch(IllegalStateException expected){}
        bad.clear();
        if(bad.get("en",()->2)!=2)throw new AssertionError("close failure recovery");
        System.out.println("PASS: 10000 sequential cache hits, language change, factory failure, clear and disposal failure");
    }
}
