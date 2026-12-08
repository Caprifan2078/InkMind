package org.inkmind.app;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.SystemClock;
import androidx.test.platform.app.InstrumentationRegistry;
import org.json.*;
import org.junit.Test;
import java.io.*;
import java.nio.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Locale;
import static org.junit.Assert.*;

public class PhotoDetectorAndroidTest {
    @Test public void actualOfflineDetectorMapParity()throws Exception{
        Context context=InstrumentationRegistry.getInstrumentation().getTargetContext();
        File dir=new File(context.getFilesDir(),"photo-detector-smoke"),model=new File(dir,"det.onnx");
        File damaged=new File(dir,"invalid.onnx");
        try{
            Files.write(damaged.toPath(),new byte[]{1,2,3});
            try(PhotoDetectorEngine ignored=PhotoDetectorEngine.open(damaged)){fail("Invalid detector accepted");}
            catch(IllegalArgumentException expected){}
        }finally{damaged.delete();}
        long started=SystemClock.elapsedRealtime();
        JSONArray rows=new JSONArray();double sum=0,worst=0,minIou=1;long samples=0;
        try(PhotoDetectorEngine engine=PhotoDetectorEngine.open(model)){
            long openMs=SystemClock.elapsedRealtime()-started;
            for(int i=0;i<4;i++){
                String stem=String.format(Locale.ROOT,"%02d",i);
                Bitmap image=BitmapFactory.decodeFile(new File(dir,stem+".png").getAbsolutePath());
                assertNotNull(image);
                int w=image.getWidth(),h=image.getHeight();
                assertArrayEquals(new int[]{w,h},PhotoDetectorInput.shape(w,h));
                File refFile=new File(dir,stem+".bin");
                assertEquals(4L*w*h,refFile.length());
                ByteBuffer ref=ByteBuffer.wrap(Files.readAllBytes(refFile.toPath())).order(ByteOrder.LITTLE_ENDIAN);
                float[][] map;double[] range=new double[3];long start=SystemClock.elapsedRealtime();
                try{map=engine.detect(image,range);}finally{image.recycle();}
                long ms=SystemClock.elapsedRealtime()-start;
                double total=0,max=0;long overlap=0,union=0;
                for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                    float a=map[y][x],b=ref.getFloat();
                    assertTrue(Float.isFinite(b)&&b>=0&&b<=1);
                    double d=Math.abs((double)a-b);total+=d;max=Math.max(max,d);
                    if(a>.3f||b>.3f)union++;
                    if(a>.3f&&b>.3f)overlap++;
                }
                assertTrue("Empty detector foreground",union>0);
                double mae=total/(w*h),iou=(double)overlap/union;
                assertTrue("Map mean absolute difference "+mae,mae<=.002);
                assertTrue("Map max absolute difference "+max,max<=.12);
                assertTrue("Mask agreement "+iou,iou>=.985);
                rows.put(new JSONObject().put("width",w).put("height",h).put("mae",mae).put("max_difference",max).put("mask_iou",iou).put("latency_ms",ms).put("raw_min",range[0]).put("raw_max",range[1]).put("rounded_values",(long)range[2]));
                sum+=total;samples+=(long)w*h;worst=Math.max(worst,max);minIou=Math.min(minIou,iou);
            }
            JSONObject report=new JSONObject().put("pages",4).put("pixels",samples).put("mae",sum/samples)
                .put("max_difference",worst).put("min_mask_iou",minIou).put("session_open_ms",openMs)
                .put("model_bytes",model.length()).put("rows",rows)
                .put("scope","Matched pre-resized PNG pixels; raw probability maps only, not text boxes or OCR accuracy");
            Files.write(new File(dir,"aggregate.json").toPath(),report.toString().getBytes(StandardCharsets.UTF_8));
        }
    }
}
