package org.inkmind.app;

import java.awt.*;
import java.awt.image.BufferedImage;
import java.util.List;
import java.util.Random;

public final class PhotoPageLayoutTest {
    static void check(boolean value){if(!value)throw new AssertionError();}
    static void reject(int[] p,int w,int h){try{PhotoPageLayout.propose(p,w,h);throw new AssertionError("Unexpected acceptance");}catch(IllegalArgumentException expected){}}
    static int[] pixels(BufferedImage im){return im.getRGB(0,0,im.getWidth(),im.getHeight(),null,0,im.getWidth());}
    static BufferedImage paper(int w,int h,int shade){BufferedImage im=new BufferedImage(w,h,BufferedImage.TYPE_INT_ARGB);Graphics2D g=im.createGraphics();g.setColor(new Color(shade,shade,shade));g.fillRect(0,0,w,h);g.dispose();return im;}
    public static void main(String[] args){
        Random rng=new Random(7721);long start=System.nanoTime();int valid=0;
        String[] lines={"Привет мир", "Проверка текста", "Рукописный лист", "Hello world"};
        for(int k=0;k<240;k++){
            int w=640+rng.nextInt(241),h=500+rng.nextInt(201),n=2+rng.nextInt(5),size=22+rng.nextInt(10);
            BufferedImage im=paper(w,h,210+rng.nextInt(46));Graphics2D g=im.createGraphics();
            g.setFont(new Font("SansSerif",k%2==0?Font.PLAIN:Font.ITALIC,size));g.setColor(new Color(20,35,80));
            g.setRenderingHint(RenderingHints.KEY_TEXT_ANTIALIASING,RenderingHints.VALUE_TEXT_ANTIALIAS_ON);
            int[] baselines=new int[n];for(int i=0;i<n;i++){baselines[i]=60+i*65;g.drawString(lines[(k+i)%lines.length],30+rng.nextInt(21),baselines[i]);}g.dispose();
            int[] p=pixels(im);List<PhotoPageLayout.Box> boxes=PhotoPageLayout.propose(p,w,h);check(boxes.size()==n);
            for(int i=0;i<n;i++){var b=boxes.get(i);check(b.top()<baselines[i]&&b.bottom()>=baselines[i]);check(i==0||boxes.get(i-1).bottom()<=b.top());}
            // Every dark text pixel is inside a proposed crop (never discard ink silently).
            for(int y=0;y<h;y++)for(int x=0;x<w;x++){int c=p[y*w+x]&255;if(c<120){boolean covered=false;for(var b:boxes)if(x>=b.left()&&x<b.right()&&y>=b.top()&&y<b.bottom()){covered=true;break;}check(covered);}}
            valid++;
        }
        reject(pixels(paper(640,480,255)),640,480);reject(pixels(paper(640,480,40)),640,480);reject(new int[10],640,480);reject(null,2000,3000);
        BufferedImage ruled=paper(640,480,255);Graphics2D g=ruled.createGraphics();g.setColor(Color.BLACK);g.fillRect(5,100,630,2);g.dispose();reject(pixels(ruled),640,480);
        BufferedImage columns=paper(640,480,255);g=columns.createGraphics();g.setColor(Color.BLACK);g.setFont(new Font("SansSerif",Font.PLAIN,26));for(int y=70;y<=300;y+=65){g.drawString("Текст",40,y);g.drawString("Столбец",380,y);}g.dispose();reject(pixels(columns),640,480);
        BufferedImage noise=paper(640,480,255);g=noise.createGraphics();g.setColor(Color.BLACK);g.fillRect(100,20,1,1);g.fillRect(100,100,160,20);g.dispose();reject(pixels(noise),640,480);
        BufferedImage many=paper(640,1800,255);g=many.createGraphics();g.setColor(Color.BLACK);for(int i=0;i<25;i++)g.fillRect(40,20+i*65,120,12);g.dispose();reject(pixels(many),640,1800);
        System.out.printf("PASS: %d rendered RU/EN pages with ink coverage and 8 rejected malformed/ambiguous pages; elapsed %.3fs%n",valid,(System.nanoTime()-start)/1e9);
    }
}
