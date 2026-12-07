package org.inkmind.app;

import android.graphics.Bitmap;
import ai.onnxruntime.*;
import java.io.File;
import java.nio.FloatBuffer;
import java.util.Collections;

/** Experimental offline recognizer for a user-selected horizontal line, not a page detector. */
public final class PhotoLineEngine {
    private PhotoLineEngine() {}
    public static String recognize(File model,Bitmap image) throws Exception {
        if(!PhotoModelStore.valid(model,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA))
            throw new IllegalStateException("Pinned Medium model is missing or damaged");
        int resized=PhotoLineInput.resizedWidth(image.getWidth(),image.getHeight());
        int padded=PhotoLineInput.paddedWidth(image.getWidth(),image.getHeight());
        Bitmap scaled=Bitmap.createScaledBitmap(image,resized,PhotoLineInput.HEIGHT,true);
        float[] input;
        try{
            int[] pixels=new int[resized*PhotoLineInput.HEIGHT];
            scaled.getPixels(pixels,0,resized,0,0,resized,PhotoLineInput.HEIGHT);
            input=PhotoLineInput.packBgr(pixels,resized,padded);
        }finally{if(scaled!=image)scaled.recycle();}
        OrtEnvironment env=OrtEnvironment.getEnvironment();
        try(OrtSession.SessionOptions options=new OrtSession.SessionOptions()){
            options.setIntraOpNumThreads(2);options.setInterOpNumThreads(1);
            try(OrtSession session=env.createSession(model.getAbsolutePath(),options)){
                if(!session.getInputNames().equals(Collections.singleton("x"))||
                   !session.getOutputNames().equals(Collections.singleton("fetch_name_0")))
                    throw new IllegalStateException("Unexpected recognition graph");
                String dictionary=session.getMetadata().getCustomMetadata().get("character");
                if(dictionary==null||dictionary.length()>100000)throw new IllegalStateException("Missing dictionary");
                String[] entries=dictionary.split("\\r?\\n");
                if(entries.length!=850)throw new IllegalStateException("Unexpected dictionary length: "+entries.length);
                String[] alphabet=new String[852];
                alphabet[0]="blank";System.arraycopy(entries,0,alphabet,1,entries.length);alphabet[851]=" ";
                try(OnnxTensor tensor=OnnxTensor.createTensor(env,FloatBuffer.wrap(input),new long[]{1,3,48,padded});
                    OrtSession.Result result=session.run(Collections.singletonMap("x",tensor))){
                    Object value=result.get(0).getValue();
                    if(!(value instanceof float[][][])||((float[][][])value).length!=1)
                        throw new IllegalStateException("Unexpected output tensor");
                    return PhotoCtcDecoder.decode(((float[][][])value)[0],alphabet);
                }
            }
        }
    }
}
