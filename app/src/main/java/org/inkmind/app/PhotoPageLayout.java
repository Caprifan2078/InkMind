package org.inkmind.app;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;

/** Conservative proposals for clean, upright, single-column pages; never a guarantee of OCR coverage. */
public final class PhotoPageLayout {
    public static final int MAX_PIXELS=4_000_000, MAX_LINES=24;
    private PhotoPageLayout() {}
    public record Box(int left,int top,int right,int bottom) {
        public int width(){return right-left;}
        public int height(){return bottom-top;}
    }
    private static int gray(int p){
        int a=p>>>24,r=(p>>>16)&255,g=(p>>>8)&255,b=p&255;
        int y=(77*r+150*g+29*b+128)>>8;
        return (a*y+(255-a)*255+127)/255;
    }
    /** Bounds use exclusive right/bottom. Reject ambiguous inputs instead of truncating. */
    public static List<Box> propose(int[] pixels,int w,int h){
        if(w<64||h<64||(long)w*h>MAX_PIXELS||pixels==null||pixels.length!=(long)w*h)
            throw new IllegalArgumentException("Invalid page dimensions");
        int[] histogram=new int[256];
        for(int p:pixels)histogram[gray(p)]++;
        int background=255,seen=0;
        for(;background>0;background--){seen+=histogram[background];if(seen>=pixels.length/2)break;}
        if(background<175)throw new IllegalArgumentException("Dark or low-contrast page");
        int threshold=background-45;
        int[] rowLeft=new int[h],rowRight=new int[h],rows=new int[h];
        int[] columns=new int[w];
        int total=0;
        for(int y=0;y<h;y++){
            rowLeft[y]=w;rowRight[y]=-1;
            for(int x=0;x<w;x++)if(gray(pixels[y*w+x])<threshold){
                rows[y]++;columns[x]++;total++;rowLeft[y]=Math.min(rowLeft[y],x);rowRight[y]=x;
            }
            if(rows[y]>w*0.70)throw new IllegalArgumentException("Rule, border or dense region");
        }
        if(total<20||total>pixels.length*0.30)throw new IllegalArgumentException("Blank or dense page");
        ArrayList<int[]> bands=new ArrayList<>();
        int start=-1,last=-1,gap=Math.max(2,Math.min(8,h/200));
        // Include every dark pixel; merge short internal vertical gaps, never discard small bands.
        for(int y=0;y<h;y++)if(rows[y]>0){
            if(start<0){start=y;last=y;}
            else if(y-last>gap+1){bands.add(new int[]{start,last+1});start=y;last=y;}
            else last=y;
        }
        if(start>=0)bands.add(new int[]{start,last+1});
        if(bands.isEmpty()||bands.size()>MAX_LINES)throw new IllegalArgumentException("Unsupported line count");
        int minX=w,maxX=-1;
        for(int x=0;x<w;x++)if(columns[x]>0){minX=Math.min(minX,x);maxX=x;}
        // A wide, page-wide internal gutter is a common two-column signal. Reject, not reorder.
        int span=maxX-minX+1,blank=0;
        for(int x=minX+span/4;x<maxX-span/4;x++){
            blank=columns[x]==0?blank+1:0;
            if(bands.size()>1&&blank>=Math.max(12,span/8))throw new IllegalArgumentException("Possible multi-column page");
        }
        ArrayList<Box> result=new ArrayList<>();
        for(int i=0;i<bands.size();i++){
            int a=bands.get(i)[0],b=bands.get(i)[1],left=w,right=-1;
            for(int y=a;y<b;y++){left=Math.min(left,rowLeft[y]);right=Math.max(right,rowRight[y]);}
            int height=b-a,pad=Math.max(2,height/5);
            if(height<5||height>h/3||right-left+1<height)throw new IllegalArgumentException("Ambiguous line geometry");
            int prev=i==0?0:bands.get(i-1)[1],next=i+1==bands.size()?h:bands.get(i+1)[0];
            int top=Math.max((prev+a)/2,a-pad),bottom=Math.min((b+next)/2,b+pad);
            if(i==0)top=Math.max(0,a-pad);if(i+1==bands.size())bottom=Math.min(h,b+pad);
            Box box=new Box(Math.max(0,left-pad),top,Math.min(w,right+1+pad),bottom);
            // Reject crops outside the actual recognizer's contract instead of silently clipping.
            PhotoLineInput.resizedWidth(box.width(),box.height());
            result.add(box);
        }
        // Check a second, weaker contrast band outside the proposed crops.
        // Do not return an apparently complete page if a pale line or shadow was excluded.
        int weakThreshold=background-20,uncovered=0,boxIndex=0;
        for(int y=0;y<h;y++){
            while(boxIndex<result.size()&&result.get(boxIndex).bottom()<=y)boxIndex++;
            Box box=boxIndex<result.size()?result.get(boxIndex):null;
            for(int x=0;x<w;x++){
                if(box!=null&&y>=box.top()&&x>=box.left()&&x<box.right())continue;
                if(gray(pixels[y*w+x])<=weakThreshold&&++uncovered>=8)
                    throw new IllegalArgumentException("Uncovered low-contrast ink or shadow");
            }
        }
        return Collections.unmodifiableList(result);
    }
}
