package org.inkmind.app;

import java.awt.*;
import java.awt.image.BufferedImage;
import java.util.Arrays;

/** Stress dark/weak ink separation; weak lines must not be silently dropped. */
public final class PhotoPageWeakInkTest {
    private static void check(boolean v,String message){if(!v)throw new AssertionError(message);}
    public static void main(String[] args){
        int missed=0,rejected=0,covered=0;
        for(int k=0;k<240;k++){
            int w=640,h=420,shade=218+k%14;
            BufferedImage im=new BufferedImage(w,h,BufferedImage.TYPE_INT_ARGB);Graphics2D g=im.createGraphics();
            g.setColor(Color.WHITE);g.fillRect(0,0,w,h);g.setFont(new Font("SansSerif",Font.PLAIN,28));
            g.setColor(Color.BLACK);g.drawString("Первая строка",30,75);g.drawString("Последняя строка",30,285);
            g.setColor(new Color(shade,shade,shade));g.drawString("Бледная строка",30,180);g.dispose();
            try{
                var boxes=PhotoPageLayout.propose(im.getRGB(0,0,w,h,null,0,w),w,h);
                boolean found=boxes.stream().anyMatch(b->b.top()<170&&b.bottom()>=170);
                if(found)covered++;else missed++;
            }catch(IllegalArgumentException e){rejected++;}
        }
        System.out.printf("Weak-line cases: covered=%d rejected=%d silently omitted=%d%n",covered,rejected,missed);
        check(missed==0,"Faint lines silently omitted");
        check(covered+rejected==240,"Wrong case count");
        int w=2000,h=2000;int[] p=new int[w*h];Arrays.fill(p,0x00ffffff);
        for(int y=300;y<330;y++)Arrays.fill(p,y*w+100,y*w+440,0xff142040);
        for(int y=600;y<630;y++)Arrays.fill(p,y*w+100,y*w+490,0xff142040);
        long start=System.nanoTime();var boxes=PhotoPageLayout.propose(p,w,h);
        check(boxes.size()==2,"Transparent background or max size regression");
        System.out.printf("PASS: 240 faint-line scenarios, 4M-pixel transparent page, %.1f ms max-page proposal%n",(System.nanoTime()-start)/1e6);
    }
}
