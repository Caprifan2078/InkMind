package org.inkmind.app;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.Random;

public final class PhotoDraftBackupTest {
    interface Check {void run()throws Exception;}
    static void refuse(Check c)throws Exception{try{c.run();throw new AssertionError("Accepted invalid draft");}catch(IOException expected){}}
    static void equal(String text)throws Exception{
        byte[] raw=PhotoDraftBackup.encode(text);
        if(!text.equals(PhotoDraftBackup.read(new ByteArrayInputStream(raw))))throw new AssertionError("Round-trip changed text");
    }
    public static void main(String[] args)throws Exception{
        Random r=new Random(87);
        for(int i=0;i<1000;i++){
            StringBuilder b=new StringBuilder("  Тест\r\n\t");
            for(int j=0;j<i%100;j++)b.appendCodePoint(j%2==0?0x410+r.nextInt(64):0x1f600+r.nextInt(80));
            equal(b.append("  ").toString());
        }
        equal("я".repeat(200000));equal("😀".repeat(100000));equal("\ufeffТекст");
        for(String bad:new String[]{null,"","  \t\n","\ud800","\udc00","a\u0000","a\u007f","x".repeat(200001)})refuse(()->PhotoDraftBackup.encode(bad));
        for(byte[] bad:new byte[][]{{(byte)0xc3,0x28},{(byte)0xed,(byte)0xa0,(byte)0x80},{(byte)0xff},new byte[800001],"x".repeat(200001).getBytes(StandardCharsets.UTF_8)})refuse(()->PhotoDraftBackup.read(new ByteArrayInputStream(bad)));
        refuse(()->PhotoDraftBackup.read(null));
        refuse(()->PhotoDraftBackup.read(new InputStream(){public int read(){return 0;}public int read(byte[] b){return 0;}}));
        PhotoDraftBackup.verify(new ByteArrayInputStream(PhotoDraftBackup.encode("Текст 😀")),"Текст 😀");
        refuse(()->PhotoDraftBackup.verify(new ByteArrayInputStream(PhotoDraftBackup.encode("Другое")),"Текст 😀"));
        refuse(()->PhotoDraftBackup.verify(new ByteArrayInputStream(new byte[]{(byte)0xff}),"Текст 😀"));
        Thread.currentThread().interrupt();try{refuse(()->PhotoDraftBackup.encode("текст"));}finally{Thread.interrupted();}
        try{refuse(()->PhotoDraftBackup.read(new ByteArrayInputStream(new byte[]{65}){
            @Override public synchronized int read(byte[] b,int off,int len){int n=super.read(b,off,len);if(n==-1)Thread.currentThread().interrupt();return n;}
        }));}finally{Thread.interrupted();}
        System.out.println("PASS: 1000 Unicode round trips, 3 exact boundary/BOM fixtures, malformed/oversize/empty/zero-read and interruption refusal");
    }
}
