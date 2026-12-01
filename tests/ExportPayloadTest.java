package org.inkmind.app;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;

public final class ExportPayloadTest {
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
        try{ExportPayload.decode("AAAA",new OutputStream(){public void write(int b)throws IOException{throw new IOException("disk full");}});throw new AssertionError("write failure ignored");}catch(IOException expected){}
        System.out.println("PASS ExportPayload: 9 sizes up to 16 MiB, SHA-256 parity, bounded chunks, malformed base64, write failure");
    }
}
