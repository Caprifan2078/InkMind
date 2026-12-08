package org.inkmind.app;
import java.io.*;
import java.nio.file.*;
import java.security.MessageDigest;
import java.util.*;

public final class PhotoModelTransferTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    static String sha(byte[] b)throws Exception{return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(b));}
    public static void main(String[] args)throws Exception{
        Path dir=Files.createTempDirectory("photo-transfer");
        try{
            File target=dir.resolve("model.onnx").toFile();
            byte[] original={1,2,3},newData=new byte[600003];new Random(134).nextBytes(newData);String hash=sha(newData);
            for(int i=0;i<100;i++){
                Files.write(target.toPath(),original);
                PhotoOcrCancellation token=new PhotoOcrCancellation();token.attach();
                final long stop=i%2==0?1:newData.length;
                try{
                    PhotoModelStore.install(new ByteArrayInputStream(newData),target,newData.length,hash,token,n->{if(n>=stop)token.cancel();});
                    throw new AssertionError("Cancelled import committed");
                }catch(InterruptedIOException expected){}finally{token.detach();}
                check(Arrays.equals(original,Files.readAllBytes(target.toPath())));
                try(var files=Files.list(dir)){check(files.count()==1);}
            }
            ArrayList<Long> progress=new ArrayList<>();PhotoOcrCancellation token=new PhotoOcrCancellation();token.attach();
            try{PhotoModelStore.install(new ByteArrayInputStream(newData),target,newData.length,hash,token,progress::add);check(!token.cancel());}
            finally{token.detach();}
            check(progress.equals(List.of(262144L,524288L,600003L)));
            check(PhotoModelStore.valid(target,newData.length,hash));
            try(var files=Files.list(dir)){check(files.count()==1);}
            InputStream stuck=new InputStream(){public int read(){return 0;}public int read(byte[] b,int off,int len){return 0;}};
            try{PhotoModelStore.install(stuck,target,newData.length,hash);throw new AssertionError("Zero-progress provider accepted");}catch(IOException expected){}
            check(PhotoModelStore.valid(target,newData.length,hash));
        }finally{try(var files=Files.list(dir)){for(Path p:files.toArray(Path[]::new))Files.deleteIfExists(p);}Files.delete(dir);}
        System.out.println("PASS: 100 cancelled real file replacements, progress, late cancel, zero-progress provider and cleanup");
    }
}
