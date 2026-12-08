package org.inkmind.app;

/** Bounded BGR detector input. Research profile, independent of the line recognizer. */
public final class PhotoDetectorInput {
    public static final int MAX_SIDE=1280, STRIDE=32;
    private PhotoDetectorInput(){}
    public static int[] shape(int w,int h){
        if(w<=0||h<=0||(long)w*h>4_000_000L)throw new IllegalArgumentException("Page dimensions");
        int longest=Math.max(w,h);
        double scale=Math.min(1.0,(double)MAX_SIDE/longest);
        int nw=(int)Math.round(w*scale/STRIDE)*STRIDE,nh=(int)Math.round(h*scale/STRIDE)*STRIDE;
        if(!valid(nw,nh))throw new IllegalArgumentException("Detector dimensions");
        return new int[]{nw,nh};
    }
    private static boolean valid(int w,int h){return w>=STRIDE&&h>=STRIDE&&w<=MAX_SIDE&&h<=MAX_SIDE&&w%STRIDE==0&&h%STRIDE==0;}
    public static float[] pack(int[] argb,int w,int h){
        if(!valid(w,h)||argb==null||argb.length!=w*h)throw new IllegalArgumentException("Detector pixels");
        int plane=w*h;float[] input=new float[3*plane];
        for(int i=0;i<plane;i++){
            int p=argb[i],a=p>>>24;
            for(int c=0;c<3;c++){
                int v=(p>>>(8*c))&255;
                int opaque=(v*a+255*(255-a)+127)/255;
                input[c*plane+i]=(opaque/255f-.5f)/.5f;
            }
        }
        return input;
    }
    public static float[][] checkedMap(Object value,int w,int h){
        if(!valid(w,h)||!(value instanceof float[][][][]))throw new IllegalArgumentException("Detector output type");
        float[][][][] a=(float[][][][])value;
        if(a.length!=1||a[0]==null||a[0].length!=1||a[0][0]==null||a[0][0].length!=h)throw new IllegalArgumentException("Detector output shape");
        for(float[] row:a[0][0]){
            if(row==null||row.length!=w)throw new IllegalArgumentException("Detector row shape");
            for(float p:row)if(!Float.isFinite(p)||p<0f||p>1f)throw new IllegalArgumentException("Detector probability");
        }
        return a[0][0];
    }
}
