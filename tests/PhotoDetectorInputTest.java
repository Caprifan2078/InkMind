package org.inkmind.app;
import java.util.Random;

public final class PhotoDetectorInputTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    static void refuse(Runnable test){try{test.run();throw new AssertionError("Invalid detector input accepted");}catch(IllegalArgumentException expected){}}
    public static void main(String[] args){
        Random random=new Random(87);int accepted=0,rejected=0;
        for(int i=0;i<3000;i++){
            int w=1+random.nextInt(4000),h=1+random.nextInt(4000);
            try{
                int[] s=PhotoDetectorInput.shape(w,h);accepted++;
                check((long)w*h<=4000000&&s[0]>=32&&s[1]>=32&&s[0]<=1280&&s[1]<=1280&&s[0]%32==0&&s[1]%32==0);
                double scale=Math.min(1.,1280./Math.max(w,h));
                check(Math.abs(s[0]-w*scale)<=16.000001&&Math.abs(s[1]-h*scale)<=16.000001);
            }catch(IllegalArgumentException e){rejected++;double scale=Math.min(1.,1280./Math.max(w,h));check((long)w*h>4000000||Math.min(w,h)*scale<16);}
        }
        check(accepted>0&&rejected>0);
        for(int i=0;i<200;i++){
            int[] p=new int[1024];for(int j=0;j<p.length;j++)p[j]=random.nextInt();
            float[] a=PhotoDetectorInput.pack(p,32,32);
            for(int j=0;j<p.length;j++)for(int c=0;c<3;c++){
                int alpha=p[j]>>>24,v=(p[j]>>>(8*c))&255;
                double expected=2*Math.round((v*alpha+255*(255-alpha))/255.0)/255.0-1;
                check(Math.abs(a[c*p.length+j]-expected)<2e-7);
            }
        }
        float[][][][] valid=new float[1][1][32][64];check(PhotoDetectorInput.checkedMap(valid,64,32)==valid[0][0]);
        valid[0][0][0][0]=-1e-7f;valid[0][0][0][1]=Math.nextUp(1f);
        double[] range=new double[3];PhotoDetectorInput.checkedMap(valid,64,32,range);
        check(valid[0][0][0][0]==0f&&valid[0][0][0][1]==1f&&range[0]==-1e-7f&&range[1]==Math.nextUp(1f)&&range[2]==2);
        for(float bad:new float[]{Float.NaN,Float.POSITIVE_INFINITY,-.01f,1.01f,-.000002f,1.000002f}){valid[0][0][0][0]=bad;refuse(()->PhotoDetectorInput.checkedMap(valid,64,32));}
        refuse(()->PhotoDetectorInput.checkedMap(new float[1][1][31][64],64,32));
        refuse(()->PhotoDetectorInput.checkedMap(new float[1][2][32][64],64,32));
        refuse(()->PhotoDetectorInput.pack(new int[1],32,32));
        refuse(()->PhotoDetectorInput.shape(Integer.MAX_VALUE,Integer.MAX_VALUE));
        System.out.println("PASS: 3000 bounded dimensions, 200 BGR/alpha tensors, probability and malformed-output refusal");
    }
}
