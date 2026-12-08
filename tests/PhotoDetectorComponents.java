package org.inkmind.app;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Experimental bounded connected-component proposals from neural text probability maps. */
public final class PhotoDetectorComponents {
    private static final float THRESHOLD=.3f, MIN_MEAN=.5f;
    private static final int MAX_REGIONS=1000;
    private PhotoDetectorComponents(){}
    public static final class Region {
        public final double angle,score,distance;
        public final int pixels;
        private final double[] quad;
        Region(double angle,double score,double distance,int pixels,double[] quad){this.angle=angle;this.score=score;this.distance=distance;this.pixels=pixels;this.quad=quad;}
        public double[] quad(){return quad.clone();}
    }
    public static final class Result {
        public final List<Region> regions;
        public final int components,foreground;
        Result(List<Region> regions,int components,int foreground){this.regions=Collections.unmodifiableList(regions);this.components=components;this.foreground=foreground;}
    }
    private static void interrupted()throws java.io.InterruptedIOException{
        if(Thread.currentThread().isInterrupted())throw new java.io.InterruptedIOException("Detector components interrupted");
    }
    public static Result extract(float[][] map)throws java.io.IOException{
        if(map==null||map.length<32||map.length>1280||map[0]==null)throw new IllegalArgumentException("Map height");
        int h=map.length,w=map[0].length;
        if(w<32||w>1280||w%32!=0||h%32!=0)throw new IllegalArgumentException("Map width or stride");
        int total=w*h,foreground=0;
        byte[] mask=new byte[total];int[] queue=new int[total];
        for(int y=0;y<h;y++){
            interrupted();float[] row=map[y];if(row==null||row.length!=w)throw new IllegalArgumentException("Map row");
            for(int x=0;x<w;x++){float p=row[x];if(!Float.isFinite(p)||p<0f||p>1f)throw new IllegalArgumentException("Map probability");if(p>THRESHOLD){mask[y*w+x]=1;foreground++;}}
        }
        if(foreground>total*.7)throw new IllegalArgumentException("Excessive detector foreground");
        ArrayList<Region> regions=new ArrayList<>();int components=0;
        for(int start=0;start<total;start++){
            if((start&8191)==0)interrupted();if(mask[start]!=1)continue;
            components++;int count=1;queue[0]=start;mask[start]=2;
            long sx=0,sy=0,sxx=0,syy=0,sxy=0,perimeter=0;double sum=0;
            for(int at=0;at<count;at++){
                if((at&8191)==0)interrupted();int id=queue[at],x=id%w,y=id/w;
                sx+=x;sy+=y;sxx+=(long)x*x;syy+=(long)y*y;sxy+=(long)x*y;sum+=map[y][x];
                if(x==0||mask[id-1]==0)perimeter++;if(x==w-1||mask[id+1]==0)perimeter++;
                if(y==0||mask[id-w]==0)perimeter++;if(y==h-1||mask[id+w]==0)perimeter++;
                for(int yy=Math.max(0,y-1);yy<=Math.min(h-1,y+1);yy++)for(int xx=Math.max(0,x-1);xx<=Math.min(w-1,x+1);xx++){
                    int n=yy*w+xx;if(mask[n]==1){mask[n]=2;queue[count++]=n;}
                }
            }
            if(count<8||sum/count<MIN_MEAN)continue;
            if(count>total*.35)throw new IllegalArgumentException("Oversized detector component");
            double cx=(double)sx/count,cy=(double)sy/count;
            double vx=(double)sxx/count-cx*cx,vy=(double)syy/count-cy*cy,cov=(double)sxy/count-cx*cy;
            double angle=.5*Math.atan2(2*cov,vx-vy),c=Math.cos(angle),s=Math.sin(angle);
            double loU=Double.POSITIVE_INFINITY,hiU=Double.NEGATIVE_INFINITY,loV=loU,hiV=hiU;
            for(int at=0;at<count;at++){
                if((at&8191)==0)interrupted();int id=queue[at];double x=id%w+.5,y=id/w+.5;
                double u=x*c+y*s,v=-x*s+y*c;
                loU=Math.min(loU,u);hiU=Math.max(hiU,u);loV=Math.min(loV,v);hiV=Math.max(hiV,v);
            }
            double half=.5*(Math.abs(c)+Math.abs(s));loU-=half;hiU+=half;loV-=half;hiV+=half;
            if(hiU-loU<3||hiV-loV<3)continue;
            // Approximate DB area/perimeter unclip on a pixel component, not RapidOCR parity.
            double distance=1.2*count/perimeter;loU-=distance;hiU+=distance;loV-=distance;hiV+=distance;
            double[] quad=new double[8];double[] us={loU,hiU,hiU,loU},vs={loV,loV,hiV,hiV};
            for(int i=0;i<4;i++){quad[2*i]=us[i]*c-vs[i]*s;quad[2*i+1]=us[i]*s+vs[i]*c;}
            if(regions.size()==MAX_REGIONS)throw new IllegalArgumentException("Detector region count exceeded");
            regions.add(new Region(angle,sum/count,distance,count,quad));
        }
        interrupted();return new Result(regions,components,foreground);
    }
}
