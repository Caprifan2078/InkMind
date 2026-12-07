package org.inkmind.app;
import java.io.*;
import java.nio.file.*;
import java.security.*;
import java.util.*;

public final class PhotoNativeCoreSelfTest {
    static void check(boolean value){if(!value)throw new AssertionError();}
    static String sha(byte[] b)throws Exception{
        byte[] raw=MessageDigest.getInstance("SHA-256").digest(b);
        StringBuilder s=new StringBuilder();for(byte v:raw)s.append(String.format(Locale.ROOT,"%02x",v&255));return s.toString();
    }
    public static void main(String[] args)throws Exception{
        Path dir=Files.createTempDirectory("photo-native-");
        try{
            File path=dir.resolve("model.onnx").toFile();Random random=new Random(31);
            byte[] data=new byte[524305];random.nextBytes(data);String expected=sha(data);
            PhotoModelStore.install(new ByteArrayInputStream(data),path,data.length,expected);
            check(PhotoModelStore.valid(path,data.length,expected));
            for(int i=0;i<200;i++){
                byte[] replacement=new byte[i+1];random.nextBytes(replacement);String checksum=sha(replacement);
                PhotoModelStore.install(new ByteArrayInputStream(replacement),path,replacement.length,checksum);
                check(PhotoModelStore.valid(path,replacement.length,checksum));
                for(byte[] corrupt:new byte[][]{Arrays.copyOf(data,17),Arrays.copyOf(data,data.length+1),new byte[data.length]}){
                    try{PhotoModelStore.install(new ByteArrayInputStream(corrupt),path,data.length,expected);throw new AssertionError("Corruption accepted");}
                    catch(IOException wanted){}
                    check(PhotoModelStore.valid(path,replacement.length,checksum));
                }
                try(java.util.stream.Stream<Path> list=Files.list(dir)){check(list.count()==1);}
            }
            // Interrupted import must not replace the previous model.
            byte[] previous=Files.readAllBytes(path.toPath());
            Thread.currentThread().interrupt();
            try{PhotoModelStore.install(new ByteArrayInputStream(data),path,data.length,expected);throw new AssertionError("Interrupted import accepted");}
            catch(InterruptedIOException wanted){}finally{Thread.interrupted();}
            check(Arrays.equals(previous,Files.readAllBytes(path.toPath())));
            // A provider can report cancellation while returning EOF, after the last byte.
            for(int i=0;i<200;i++){
                InputStream eof=new ByteArrayInputStream(data){
                    @Override public synchronized int read(byte[] b,int off,int len){
                        int n=super.read(b,off,len);
                        if(n==-1)Thread.currentThread().interrupt();
                        return n;
                    }
                };
                try{PhotoModelStore.install(eof,path,data.length,expected);throw new AssertionError("EOF cancellation accepted");}
                catch(InterruptedIOException wanted){}finally{Thread.interrupted();}
                check(Arrays.equals(previous,Files.readAllBytes(path.toPath())));
                try(java.util.stream.Stream<Path> list=Files.list(dir)){check(list.count()==1);}
            }
        }finally{try(java.util.stream.Stream<Path> files=Files.list(dir)){for(Path p:files.toArray(Path[]::new))Files.deleteIfExists(p);}Files.delete(dir);}
        for(int i=1;i<=2000;i++){
            int h=48+(i%200),w=h+(i*13)%(h*19);
            int resized=PhotoLineInput.resizedWidth(w,h),padded=PhotoLineInput.paddedWidth(w,h);
            check(resized==(48L*w+h-1)/h);check(padded>=resized&&padded>=640&&padded<=2048&&padded%8==0);
        }
        int[] pixels=new int[48*2];Arrays.fill(pixels,0xffffffff);pixels[0]=0xffff0000;pixels[1]=0x00000000;
        float[] p=PhotoLineInput.packBgr(pixels,2,640);int plane=48*640;
        check(p[0]==-1f&&p[plane]==-1f&&p[2*plane]==1f);
        check(p[1]==1f&&p[plane+1]==1f&&p[2*plane+1]==1f);
        check(p[2]==0f&&p[plane+2]==0f&&p[2*plane+2]==0f);
        for(int[] dims:new int[][]{{0,1},{1,0},{1,2},{2000000000,1},{1000,1},{100000,100000}}){
            try{PhotoLineInput.resizedWidth(dims[0],dims[1]);throw new AssertionError("Invalid input accepted");}catch(IllegalArgumentException wanted){}
        }
        System.out.println("PASS: 200 model replacement cases, 600 corrupt imports, interrupt recovery, 200 EOF cancellations, 2000 tensor dimension scenarios and BGR/alpha/padding fixtures");
    }
}
