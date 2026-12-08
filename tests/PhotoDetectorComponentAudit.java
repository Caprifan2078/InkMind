package org.inkmind.app;

import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.util.Locale;

/** Test-only map reader and bounded component output. No images or labels in report. */
public final class PhotoDetectorComponentAudit {
    public static void main(String[] args)throws Exception{
        if(args.length!=4)throw new IllegalArgumentException("map width height output");
        Path input=Path.of(args[0]),output=Path.of(args[3]);
        int w=Integer.parseInt(args[1]),h=Integer.parseInt(args[2]);
        if(w<32||h<32||w>1280||h>1280||w%32!=0||h%32!=0||Files.size(input)!=4L*w*h)
            throw new IllegalArgumentException("Map bounds");
        ByteBuffer bytes=ByteBuffer.wrap(Files.readAllBytes(input)).order(ByteOrder.LITTLE_ENDIAN);
        float[][] map=new float[h][w];
        for(int y=0;y<h;y++)for(int x=0;x<w;x++)map[y][x]=bytes.getFloat();
        long start=System.nanoTime();
        PhotoDetectorComponents.Result result=PhotoDetectorComponents.extract(map);
        long elapsed=System.nanoTime()-start;
        try(PrintWriter out=new PrintWriter(Files.newBufferedWriter(output,StandardOpenOption.CREATE_NEW,StandardOpenOption.WRITE))){
            out.printf(Locale.ROOT,"%d\t%d\t%d\t%d\t%d\t%.6f%n",w,h,result.components,result.foreground,result.regions.size(),elapsed/1e6);
            for(var region:result.regions){
                double[] q=region.quad();
                for(int i=0;i<8;i++)out.printf(Locale.ROOT,"%.9f\t",q[i]);
                out.printf(Locale.ROOT,"%.9f\t%d\t%.9f%n",region.score,region.pixels,region.distance);
            }
            if(out.checkError())throw new IOException("Component output write failed");
        }
    }
}
