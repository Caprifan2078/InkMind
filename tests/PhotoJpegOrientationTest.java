package org.inkmind.app;
import java.util.*;

public final class PhotoJpegOrientationTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    // Independently specified output corners: TL,TR,BL,BR (1,2,3,4 input).
    static final int[][] CORNERS={{1,2,3,4},{2,1,4,3},{4,3,2,1},{3,4,1,2},{1,3,2,4},{3,1,4,2},{4,2,3,1},{2,4,1,3}};
    public static void main(String[] args){
        Random random=new Random(87);
        for(int i=0;i<500;i++){
            int w=2+random.nextInt(64),h=2+random.nextInt(64);
            for(int o=1;o<=8;o++){
                float[] m=PhotoJpegOrientation.matrix(o);
                int nw=PhotoJpegOrientation.swapsAxes(o)?h:w,nh=PhotoJpegOrientation.swapsAxes(o)?w:h;
                int minX=Math.min(0,(int)m[0]*(w-1))+Math.min(0,(int)m[1]*(h-1));
                int minY=Math.min(0,(int)m[3]*(w-1))+Math.min(0,(int)m[4]*(h-1));
                int[] result=new int[nw*nh];
                for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                    int xx=(int)(m[0]*x+m[1]*y)-minX,yy=(int)(m[3]*x+m[4]*y)-minY;
                    check(xx>=0&&xx<nw&&yy>=0&&yy<nh&&result[yy*nw+xx]==0);
                    result[yy*nw+xx]=1+y*w+x;
                }
                int[] original={1,w,1+(h-1)*w,w*h};int[] corners={result[0],result[nw-1],result[(nh-1)*nw],result[nw*nh-1]};
                for(int k=0;k<4;k++)check(corners[k]==original[CORNERS[o-1][k]-1]);
                for(int v:result)check(v>0);
            }
        }
        for(int bad:new int[]{-1,0,9,Integer.MAX_VALUE}){
            check(!PhotoJpegOrientation.swapsAxes(bad));check(Arrays.equals(PhotoJpegOrientation.matrix(bad),PhotoJpegOrientation.matrix(1)));
        }
        System.out.println("PASS: 4000 orientation bijections and corner mappings, invalid orientation fallback");
    }
}
