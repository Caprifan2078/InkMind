package org.inkmind.app;

/** Single-line recognition input, matching the research height and padding policy. */
public final class PhotoLineInput {
    public static final int HEIGHT=48, MIN_WIDTH=640, MAX_WIDTH=2048;
    private PhotoLineInput() {}
    public static int resizedWidth(int width,int height) {
        if(width<=0||height<=0||(long)width*height>30_000_000L||width<height)
            throw new IllegalArgumentException("Select one horizontal text line");
        long scaled=((long)HEIGHT*width+height-1)/height;
        if(scaled>MAX_WIDTH*2/3)throw new IllegalArgumentException("Select a shorter line");
        return (int)scaled;
    }
    public static int paddedWidth(int width,int height) {
        resizedWidth(width,height);
        int target=(int)Math.max(MIN_WIDTH,72L*width/height);
        return (target+7)/8*8;
    }
    public static float[] packBgr(int[] pixels,int resized,int padded) {
        if(resized<=0||padded<resized||padded<MIN_WIDTH||padded>MAX_WIDTH||pixels==null||pixels.length!=resized*HEIGHT)
            throw new IllegalArgumentException("Invalid resized image");
        int plane=padded*HEIGHT;
        float[] result=new float[3*plane];
        for(int y=0;y<HEIGHT;y++)for(int x=0;x<resized;x++){
            int p=pixels[y*resized+x],alpha=p>>>24,at=y*padded+x;
            for(int c=0;c<3;c++){
                int v=(p>>>(8*c))&255;
                // Transparent pixels are composited onto white paper.
                int opaque=(v*alpha+255*(255-alpha)+127)/255;
                result[c*plane+at]=(opaque/255f-.5f)/.5f;
            }
        }
        return result;
    }
}
