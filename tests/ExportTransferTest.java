package org.inkmind.app;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;
public final class ExportTransferTest{
    interface Action{void run()throws Exception;}
    static void rejects(Action f)throws Exception{try{f.run();throw new AssertionError("accepted invalid operation");}catch(IOException|IllegalArgumentException expected){}}
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args)throws Exception{
        File dir=Files.createTempDirectory("ink-transfer-test").toFile();
        Random random=new Random(42);
        try(ExportTransfer t=new ExportTransfer()){
            for(long size:new long[]{0,1,2,3,ExportTransfer.CHUNK-1,ExportTransfer.CHUNK,ExportTransfer.CHUNK+1,110L*1024*1024+17}){
                String id=t.begin(dir,size);rejects(()->t.begin(dir,1));
                MessageDigest hash=MessageDigest.getInstance("SHA-256");
                for(long offset=0;offset<size;offset+=ExportTransfer.CHUNK){
                    byte[] data=new byte[(int)Math.min(ExportTransfer.CHUNK,size-offset)];
                    random.nextBytes(data);hash.update(data);t.append(id,Base64.getEncoder().encodeToString(data));
                }
                File f=t.finish(id);check(f.length()==size);
                MessageDigest actual=MessageDigest.getInstance("SHA-256");
                try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)actual.update(b,0,n);}
                check(Arrays.equals(hash.digest(),actual.digest()));rejects(()->t.finish(id));
                t.abort(id);check(f.exists());t.release(id);check(!f.exists());
            }
            String old=t.begin(dir,3);t.abort(old);
            String fresh=t.begin(dir,3);rejects(()->t.append(old,"AAAA"));t.abort(old);t.append(fresh,"YWJj");t.release(fresh);
            String shortId=t.begin(dir,5);rejects(()->t.finish(shortId));check(dir.list().length==0);
            String corrupt=t.begin(dir,3);rejects(()->t.append(corrupt,"!!!!"));check(dir.list().length==0);
            String extra=t.begin(dir,0);rejects(()->t.append(extra,"AAAA"));check(dir.list().length==0);
            rejects(()->t.begin(dir,-1));rejects(()->t.begin(dir,ExportTransfer.LIMIT+1));
            String unfinished=t.begin(dir,1);t.close();check(dir.list().length==0);rejects(()->t.append(unfinished,"AA=="));rejects(()->t.begin(dir,1));
        }finally{check(dir.list().length==0);check(dir.delete());}
        System.out.println("PASS: staged export up to 110 MiB + 17 bytes; SHA-256, chunk boundaries, stale tokens, malformed data, cleanup and limits");
    }
}
