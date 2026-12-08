package org.inkmind.app;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;

public final class ExportPayloadTest {
    interface Check {void run()throws Exception;}
    static void fail(Check c)throws Exception{try{c.run();throw new AssertionError("Expected I/O failure");}catch(IOException expected){}}
    public static void main(String[] args) throws Exception {
        Random random=new Random(42);
        int[] sizes={0,1,2,3,7,49151,49152,49153,16*1024*1024};
        for(int size:sizes){
            byte[] input=new byte[size];random.nextBytes(input);
            String payload=Base64.getEncoder().encodeToString(input);
            MessageDigest hash=MessageDigest.getInstance("SHA-256");
            OutputStream sink=new OutputStream(){public void write(int b){hash.update((byte)b);}public void write(byte[] b,int off,int len){if(len>49152)throw new AssertionError("oversized chunk");hash.update(b,off,len);}};
            if(ExportPayload.decode(payload,sink)!=size || !Arrays.equals(hash.digest(),MessageDigest.getInstance("SHA-256").digest(input)))throw new AssertionError("mismatch "+size);
        }
        for(String bad:new String[]{"A","AB==AA==","!!!!","AAAA=AAA","A===",null}){
            try{ExportPayload.decode(bad,OutputStream.nullOutputStream());throw new AssertionError("accepted invalid data");}catch(IllegalArgumentException expected){}
        }
        fail(()->ExportPayload.decode("AAAA",new OutputStream(){public void write(int b)throws IOException{throw new IOException("disk full");}}));
        for(int i=0;i<1000;i++){
            byte[] raw=new byte[1+random.nextInt(8192)];random.nextBytes(raw);
            ByteArrayOutputStream target=new ByteArrayOutputStream();
            byte[] digest=ExportPayload.copy(new ByteArrayInputStream(raw),target,raw.length);
            if(!Arrays.equals(raw,target.toByteArray())||!Arrays.equals(digest,MessageDigest.getInstance("SHA-256").digest(raw)))throw new AssertionError("Copy mismatch");
            ExportPayload.verify(new ByteArrayInputStream(raw),raw.length,digest);
            byte[] damaged=raw.clone();damaged[random.nextInt(raw.length)]^=1;
            fail(()->ExportPayload.verify(new ByteArrayInputStream(damaged),raw.length,digest));
            fail(()->ExportPayload.verify(new ByteArrayInputStream(Arrays.copyOf(raw,raw.length-1)),raw.length,digest));
            fail(()->ExportPayload.verify(new ByteArrayInputStream(Arrays.copyOf(raw,raw.length+1)),raw.length,digest));
        }
        byte[] raw=new byte[ExportPayload.CHUNK*2+1];random.nextBytes(raw);
        ByteArrayOutputStream target=new ByteArrayOutputStream();
        byte[] digest=ExportPayload.copy(new ByteArrayInputStream(raw),target,raw.length);
        ExportPayload.verify(new ByteArrayInputStream(target.toByteArray()),raw.length,digest);
        fail(()->ExportPayload.copy(new ByteArrayInputStream(raw),OutputStream.nullOutputStream(),raw.length-1));
        fail(()->ExportPayload.copy(new ByteArrayInputStream(raw),OutputStream.nullOutputStream(),ExportPayload.MAX_DECODED+1));
        fail(()->ExportPayload.copy(new ByteArrayInputStream(raw),null,raw.length));
        fail(()->ExportPayload.verify(null,raw.length,digest));
        fail(()->ExportPayload.copy(new InputStream(){public int read(){return 0;}public int read(byte[] b,int off,int len){return 0;}},OutputStream.nullOutputStream(),1));
        fail(()->ExportPayload.copy(new ByteArrayInputStream(raw),new OutputStream(){public void write(int b)throws IOException{throw new IOException("disk full");}},raw.length));
        try{fail(()->ExportPayload.verify(new ByteArrayInputStream(raw){public synchronized int read(byte[] b,int off,int len){int n=super.read(b,off,len);if(n==-1)Thread.currentThread().interrupt();return n;}},raw.length,digest));}finally{Thread.interrupted();}
        try{fail(()->ExportPayload.decode("AAAA",new ByteArrayOutputStream(){public synchronized void write(byte[] b,int off,int len){super.write(b,off,len);Thread.currentThread().interrupt();}}));}finally{Thread.interrupted();}
        byte[] emptyDigest=ExportPayload.copy(new ByteArrayInputStream(new byte[0]),OutputStream.nullOutputStream(),0);
        ExportPayload.verify(new ByteArrayInputStream(new byte[0]),0,emptyDigest);
        System.out.println("PASS ExportPayload: 9 base64 sizes up to 16 MiB, 1000 verified copies and 3000 corrupt/truncated/extended refusals, chunk/limit/zero-read/write/EOF cancellation guards");
    }
}
