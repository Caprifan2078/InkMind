package org.inkmind.app;
import java.util.Random;

public final class PhotoDetectorComponentsTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    static boolean inside(double[] q,double x,double y){
        for(int i=0;i<4;i++){int j=(i+1)%4;double cross=(q[2*j]-q[2*i])*(y-q[2*i+1])-(q[2*j+1]-q[2*i+1])*(x-q[2*i]);if(cross< -1e-7)return false;}return true;
    }
    static int draw(float[][] a,double cx,double cy,double w,double h,double theta){int count=0;double c=Math.cos(theta),s=Math.sin(theta);
        for(int y=0;y<a.length;y++)for(int x=0;x<a[0].length;x++){double dx=x+.5-cx,dy=y+.5-cy;if(Math.abs(dx*c+dy*s)<=w/2&&Math.abs(-dx*s+dy*c)<=h/2){a[y][x]=.9f;count++;}}return count;}
    static void reject(float[][] a)throws Exception{try{PhotoDetectorComponents.extract(a);throw new AssertionError("Invalid map accepted");}catch(IllegalArgumentException expected){}}
    public static void main(String[] args)throws Exception{
        Random r=new Random(87);
        for(int i=0;i<400;i++){
            float[][] a=new float[128][128];double theta=r.nextDouble()*2-1,w=35+r.nextInt(45),h=7+r.nextInt(10);
            int pixels=draw(a,64,64,w,h,theta);PhotoDetectorComponents.Result result=PhotoDetectorComponents.extract(a);
            check(result.regions.size()==1&&result.foreground==pixels&&result.components==1);
            PhotoDetectorComponents.Region region=result.regions.get(0);check(region.pixels==pixels&&Math.abs(region.angle-theta)<.08&&region.score>.89);
            double[] q=region.quad();for(int y=0;y<128;y++)for(int x=0;x<128;x++)if(a[y][x]>.3f)check(inside(q,x+.5,y+.5));
            q[0]=Double.NaN;check(Double.isFinite(region.quad()[0]));
        }
        float[][] a=new float[128][128];draw(a,60,30,85,8,.1);draw(a,60,85,85,8,-.1);a[4][4]=.9f;
        PhotoDetectorComponents.Result result=PhotoDetectorComponents.extract(a);check(result.regions.size()==2&&result.components==3);
        float[][] empty=new float[32][32];check(PhotoDetectorComponents.extract(empty).regions.isEmpty());
        float[][] faint=new float[32][32];for(int y=6;y<12;y++)for(int x=6;x<20;x++)faint[y][x]=.4f;check(PhotoDetectorComponents.extract(faint).regions.isEmpty());
        float[][] flood=new float[32][32];for(float[] row:flood)java.util.Arrays.fill(row,1);reject(flood);
        empty[0][0]=Float.NaN;reject(empty);reject(new float[31][32]);reject(new float[32][33]);
        float[][] many=new float[512][512];for(int y=2;y<510;y+=8)for(int x=2;x<510;x+=8)for(int j=0;j<3;j++)for(int k=0;k<4;k++)many[y+j][x+k]=.9f;
        reject(many);
        Thread.currentThread().interrupt();try{PhotoDetectorComponents.extract(a);throw new AssertionError("Cancellation ignored");}catch(java.io.InterruptedIOException expected){}finally{Thread.interrupted();}
        float[][] large=new float[1280][1280];for(int y=30;y<1240;y+=50)draw(large,640,y,1100,12,0);
        long start=System.nanoTime();check(PhotoDetectorComponents.extract(large).regions.size()==25);
        System.out.printf(java.util.Locale.ROOT,"PASS: 400 rotated components, separate lines/noise, faint/empty/flood/malformed/overflow/cancel; 1.64M pixel synthetic map %.2f ms%n",(System.nanoTime()-start)/1e6);
    }
}
