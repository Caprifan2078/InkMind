package org.inkmind.app;

import android.graphics.Bitmap;
import ai.onnxruntime.*;
import java.io.File;
import java.io.InterruptedIOException;
import java.nio.FloatBuffer;
import java.util.Collections;

/** Research-only text probability detector; not yet connected to the page editor. */
final class PhotoDetectorEngine implements AutoCloseable {
    static final String SHA="f42c0fbd294d95eac1a550e131b277dac97462c8025fa4b6c3cec1b7894bd3d5";
    private final OrtEnvironment env;
    private final OrtSession session;
    private final OrtSession.SessionOptions options;
    private final String inputName;

    private PhotoDetectorEngine(OrtEnvironment env,OrtSession session,OrtSession.SessionOptions options){
        this.env=env;this.session=session;this.options=options;this.inputName=session.getInputNames().iterator().next();
    }
    private static void interrupted()throws InterruptedIOException{
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("Detector interrupted");
    }
    static PhotoDetectorEngine open(File model)throws Exception{
        interrupted();
        long size=model.length();
        if(size<=0||size>50_000_000L||!PhotoModelStore.valid(model,size,SHA))throw new IllegalArgumentException("Invalid pinned detector");
        OrtEnvironment env=OrtEnvironment.getEnvironment();
        OrtSession.SessionOptions options=new OrtSession.SessionOptions();
        OrtSession session=null;
        try{
            options.setIntraOpNumThreads(2);options.setInterOpNumThreads(1);
            session=env.createSession(model.getAbsolutePath(),options);
            if(session.getInputNames().size()!=1||session.getOutputNames().size()!=1)throw new IllegalStateException("Detector graph signature");
            return new PhotoDetectorEngine(env,session,options);
        }catch(Exception|Error e){
            try{if(session!=null)session.close();}catch(Exception cleanup){e.addSuppressed(cleanup);}
            finally{try{options.close();}catch(Exception cleanup){e.addSuppressed(cleanup);}}
            throw e;
        }
    }
    float[][] detect(Bitmap page,double[] range)throws Exception{
        interrupted();
        int[] shape=PhotoDetectorInput.shape(page.getWidth(),page.getHeight());
        int w=shape[0],h=shape[1];
        Bitmap scaled=Bitmap.createScaledBitmap(page,w,h,true);
        float[] input;
        try{
            int[] pixels=new int[w*h];
            scaled.getPixels(pixels,0,w,0,0,w,h);
            input=PhotoDetectorInput.pack(pixels,w,h);
        }finally{if(scaled!=page)scaled.recycle();}
        interrupted();
        try(OnnxTensor tensor=OnnxTensor.createTensor(env,FloatBuffer.wrap(input),new long[]{1,3,h,w});
            OrtSession.Result result=session.run(Collections.singletonMap(inputName,tensor))){
            interrupted();
            return PhotoDetectorInput.checkedMap(result.get(0).getValue(),w,h,range);
        }
    }
    @Override public void close()throws OrtException{
        try{session.close();}finally{options.close();}
    }
}
