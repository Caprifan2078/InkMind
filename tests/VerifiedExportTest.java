package org.inkmind.app;

import java.io.*;
import java.nio.file.*;
import java.util.*;

public final class VerifiedExportTest {
    private static void require(boolean value) {if(!value)throw new AssertionError("Export verification mismatch");}
    private static VerifiedExport.Streams destination(ByteArrayOutputStream out, java.util.function.Supplier<InputStream> input) {
        return new VerifiedExport.Streams(){public OutputStream openWrite(){return out;}public InputStream openRead(){return input.get();}};
    }
    public static void main(String[] args) throws Exception {
        Path dir=Files.createTempDirectory("ink-export-test-"); File source=dir.resolve("source.bin").toFile();
        Random r=new Random(87);
        try {
            for(int i=0;i<500;i++) {
                byte[] original=new byte[1+r.nextInt(8192)];r.nextBytes(original);Files.write(source.toPath(),original);
                ByteArrayOutputStream out=new ByteArrayOutputStream();
                require(VerifiedExport.perform(source,destination(out,()->new ByteArrayInputStream(out.toByteArray())))==VerifiedExport.Outcome.VERIFIED);
                require(Arrays.equals(original,out.toByteArray()));
                byte[] corrupt=original.clone();corrupt[r.nextInt(corrupt.length)]^=1;
                require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->new ByteArrayInputStream(corrupt)))==VerifiedExport.Outcome.WRITTEN_UNVERIFIED);
                require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->new ByteArrayInputStream(Arrays.copyOf(original,original.length-1))))==VerifiedExport.Outcome.WRITTEN_UNVERIFIED);
                require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->new ByteArrayInputStream(Arrays.copyOf(original,original.length+1))))==VerifiedExport.Outcome.WRITTEN_UNVERIFIED);
                require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->null))==VerifiedExport.Outcome.WRITTEN_UNVERIFIED);
                require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->{throw new SecurityException();}))==VerifiedExport.Outcome.WRITTEN_UNVERIFIED);
                require(VerifiedExport.perform(source,new VerifiedExport.Streams(){public OutputStream openWrite(){return new OutputStream(){public void write(int v)throws IOException{throw new IOException("disk full");}};}public InputStream openRead(){throw new AssertionError("Read after failed write");}})==VerifiedExport.Outcome.FAILED);
                require(Arrays.equals(original,Files.readAllBytes(source.toPath())));
            }
            byte[] large=new byte[ExportPayload.CHUNK*3+1];r.nextBytes(large);Files.write(source.toPath(),large);
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            require(VerifiedExport.perform(source,destination(out,()->new ByteArrayInputStream(out.toByteArray())))==VerifiedExport.Outcome.VERIFIED);
            require(Arrays.equals(large,out.toByteArray()));
            require(VerifiedExport.perform(source,new VerifiedExport.Streams(){public OutputStream openWrite(){return new ByteArrayOutputStream(){public void close()throws IOException{throw new IOException("close failed");}};}public InputStream openRead(){throw new AssertionError("Read after failed close");}})==VerifiedExport.Outcome.FAILED);
            require(VerifiedExport.perform(source,new VerifiedExport.Streams(){public OutputStream openWrite(){return null;}public InputStream openRead(){throw new AssertionError("Read after null output");}})==VerifiedExport.Outcome.FAILED);
            Thread.currentThread().interrupt();try{require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->null))==VerifiedExport.Outcome.FAILED);}finally{Thread.interrupted();}
            try{require(VerifiedExport.perform(source,destination(new ByteArrayOutputStream(),()->new ByteArrayInputStream(large){public synchronized int read(byte[] b,int off,int len){int n=super.read(b,off,len);if(n==-1)Thread.currentThread().interrupt();return n;}}))==VerifiedExport.Outcome.WRITTEN_UNVERIFIED);}finally{Thread.interrupted();}
            Files.write(source.toPath(),new byte[0]);out.reset();require(VerifiedExport.perform(source,destination(out,()->new ByteArrayInputStream(out.toByteArray())))==VerifiedExport.Outcome.VERIFIED);
            require(VerifiedExport.perform(dir.resolve("missing").toFile(),destination(out,()->null))==VerifiedExport.Outcome.FAILED);
            Path link=dir.resolve("link");Files.createSymbolicLink(link,source.toPath());require(VerifiedExport.perform(link.toFile(),destination(out,()->null))==VerifiedExport.Outcome.FAILED);Files.delete(link);
            System.out.println("PASS: 500 verified copies, 3000 refused failure scenarios, multi-chunk/empty/close/null/interrupt/symlink guards and source preservation");
        } finally {Files.deleteIfExists(dir.resolve("link"));Files.deleteIfExists(source.toPath());Files.delete(dir);}
    }
}
