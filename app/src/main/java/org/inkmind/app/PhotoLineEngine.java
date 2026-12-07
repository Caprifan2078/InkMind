package org.inkmind.app;

import android.graphics.Bitmap;
import ai.onnxruntime.*;
import java.io.File;
import java.io.InterruptedIOException;
import java.nio.FloatBuffer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.function.IntConsumer;

/** Bounded offline recognizer for horizontal crops, not a page detector. */
public final class PhotoLineEngine {
    public static final int MAX_BATCH=8;
    private PhotoLineEngine() {}
    @FunctionalInterface public interface ImageLoader { Bitmap load(int index)throws Exception; }
    private static void checkInterrupted()throws InterruptedIOException{
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("Photo OCR interrupted");
    }
    private static final class Session implements AutoCloseable{
        private final OrtEnvironment env;
        private final OrtSession session;
        private final OrtSession.SessionOptions options;
        private final String[] alphabet;
        Session(OrtEnvironment env,OrtSession session,OrtSession.SessionOptions options,String[] alphabet){
            this.env=env;this.session=session;this.options=options;this.alphabet=alphabet;
        }
        String recognize(Bitmap image)throws Exception{
            checkInterrupted();
            int resized=PhotoLineInput.resizedWidth(image.getWidth(),image.getHeight());
            int padded=PhotoLineInput.paddedWidth(image.getWidth(),image.getHeight());
            Bitmap scaled=Bitmap.createScaledBitmap(image,resized,PhotoLineInput.HEIGHT,true);
            float[] input;
            try{
                int[] pixels=new int[resized*PhotoLineInput.HEIGHT];
                scaled.getPixels(pixels,0,resized,0,0,resized,PhotoLineInput.HEIGHT);
                input=PhotoLineInput.packBgr(pixels,resized,padded);
            }finally{if(scaled!=image)scaled.recycle();}
            checkInterrupted();
            try(OnnxTensor tensor=OnnxTensor.createTensor(env,FloatBuffer.wrap(input),new long[]{1,3,48,padded});
                OrtSession.Result result=session.run(Collections.singletonMap("x",tensor))){
                checkInterrupted();
                Object value=result.get(0).getValue();
                if(!(value instanceof float[][][])||((float[][][])value).length!=1)
                    throw new IllegalStateException("Unexpected output tensor");
                return PhotoCtcDecoder.decode(((float[][][])value)[0],alphabet);
            }
        }
        @Override public void close()throws OrtException{
            try{session.close();}finally{options.close();}
        }
    }
    private static Session open(File model)throws Exception{
        checkInterrupted();
        if(!PhotoModelStore.valid(model,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA))
            throw new IllegalStateException("Pinned Medium model is missing or damaged");
        OrtEnvironment env=OrtEnvironment.getEnvironment();
        OrtSession.SessionOptions options=new OrtSession.SessionOptions();
        OrtSession session=null;
        try{
            options.setIntraOpNumThreads(2);options.setInterOpNumThreads(1);
            session=env.createSession(model.getAbsolutePath(),options);
            if(!session.getInputNames().equals(Collections.singleton("x"))||
               !session.getOutputNames().equals(Collections.singleton("fetch_name_0")))
                throw new IllegalStateException("Unexpected recognition graph");
            String dictionary=session.getMetadata().getCustomMetadata().get("character");
            if(dictionary==null||dictionary.length()>100000)throw new IllegalStateException("Missing dictionary");
            String[] entries=dictionary.split("\\r?\\n");
            if(entries.length!=850)throw new IllegalStateException("Unexpected dictionary length: "+entries.length);
            String[] alphabet=new String[852];
            alphabet[0]="blank";System.arraycopy(entries,0,alphabet,1,entries.length);alphabet[851]=" ";
            return new Session(env,session,options,alphabet);
        }catch(Exception|Error e){
            try{if(session!=null)session.close();}catch(Exception cleanup){e.addSuppressed(cleanup);}
            finally{try{options.close();}catch(Exception cleanup){e.addSuppressed(cleanup);}}
            throw e;
        }
    }
    /** The caller owns a single image. A model is checked for each independent request. */
    public static String recognize(File model,Bitmap image)throws Exception{
        try(Session session=open(model)){return session.recognize(image);}
    }
    /** One verified session per request; the loader transfers ownership of each bitmap. */
    public static List<String> recognizeBatch(File model,int count,ImageLoader loader,IntConsumer progress)throws Exception{
        if(count<1||count>MAX_BATCH||loader==null)throw new IllegalArgumentException("Invalid photo batch");
        ArrayList<String> output=new ArrayList<>(count);
        int chars=0;
        try(Session session=open(model)){
            for(int i=0;i<count;i++){
                checkInterrupted();
                Bitmap image=loader.load(i);
                if(image==null)throw new IOExceptionForImage();
                String text;
                try{text=session.recognize(image);}finally{image.recycle();}
                if(text.trim().isEmpty())throw new IllegalStateException("Empty OCR result");
                if((long)chars+text.length()+(i==0?0:1)>200000)throw new IllegalStateException("OCR text limit");
                chars+=text.length()+(i==0?0:1);output.add(text);
                if(progress!=null)progress.accept(i+1);
            }
            checkInterrupted();
        }
        return Collections.unmodifiableList(output);
    }
    private static final class IOExceptionForImage extends java.io.IOException{
        IOExceptionForImage(){super("Missing photo crop");}
    }
}
