package org.inkmind.app;

/** EXIF orientation matrices for raw JPEG pixels; no new native dependency. */
public final class PhotoJpegOrientation {
    private PhotoJpegOrientation(){}
    public static boolean swapsAxes(int orientation){return orientation>=5&&orientation<=8;}
    public static float[] matrix(int orientation){
        switch(orientation){
            case 2:return new float[]{-1,0,0,0,1,0,0,0,1};
            case 3:return new float[]{-1,0,0,0,-1,0,0,0,1};
            case 4:return new float[]{1,0,0,0,-1,0,0,0,1};
            case 5:return new float[]{0,1,0,1,0,0,0,0,1};
            case 6:return new float[]{0,-1,0,1,0,0,0,0,1};
            case 7:return new float[]{0,-1,0,-1,0,0,0,0,1};
            case 8:return new float[]{0,1,0,-1,0,0,0,0,1};
            default:return new float[]{1,0,0,0,1,0,0,0,1};
        }
    }
}
