package org.inkmind.app;

import java.awt.image.BufferedImage;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import javax.imageio.ImageIO;

/** Desktop-only geometry audit. No labels, source paths or page identifiers in output. */
public final class PhotoPageLayoutAudit {
    private static final int MAX_PAGES=16,MAX_WORDS=1000;
    private PhotoPageLayoutAudit(){}
    private static void require(boolean v,String m){if(!v)throw new IllegalArgumentException(m);}
    static boolean covered(PhotoPageLayout.Box word,List<PhotoPageLayout.Box> lines){
        long area=(long)word.width()*word.height();
        if(area<=0)return false;
        for(var line:lines){
            int w=Math.max(0,Math.min(word.right(),line.right())-Math.max(word.left(),line.left()));
            int h=Math.max(0,Math.min(word.bottom(),line.bottom())-Math.max(word.top(),line.top()));
            if((long)w*h*100>=area*95)return true;
        }
        return false;
    }
    static final class Counts {
        int pages,accepted,rejected,partial,complete,words,acceptedWords,coveredWords;
        long nanos;
        void record(int[] pixels,int w,int h,List<PhotoPageLayout.Box> truth){
            pages++;words+=truth.size();long start=System.nanoTime();
            List<PhotoPageLayout.Box> lines;
            try{lines=PhotoPageLayout.propose(pixels,w,h);}catch(IllegalArgumentException e){rejected++;return;}
            finally{nanos+=System.nanoTime()-start;}
            accepted++;acceptedWords+=truth.size();int hits=0;
            for(var box:truth)if(covered(box,lines))hits++;
            coveredWords+=hits;if(hits==truth.size())complete++;else partial++;
        }
        String json(){return String.format(Locale.ROOT,"{\"pages\":%d,\"accepted_pages\":%d,\"rejected_pages\":%d,\"complete_accepted_pages\":%d,\"partial_accepted_pages\":%d,\"word_boxes\":%d,\"accepted_word_boxes\":%d,\"covered_word_boxes\":%d,\"all_page_word_box_coverage\":%.6f,\"accepted_page_word_box_coverage\":%s,\"proposal_total_ms\":%.3f,\"scope\":\"geometry only; 95 percent of each annotated word box in one proposal; rejected pages count as uncovered; not OCR or writer independence\"}",pages,accepted,rejected,complete,partial,words,acceptedWords,coveredWords,words==0?0:(double)coveredWords/words,acceptedWords==0?"null":String.format(Locale.ROOT,"%.6f",(double)coveredWords/acceptedWords),nanos/1e6);}
    }
    static void selftest(){
        var word=new PhotoPageLayout.Box(0,0,100,20);
        require(covered(word,List.of(new PhotoPageLayout.Box(0,0,95,20))),"95% threshold");
        require(!covered(word,List.of(new PhotoPageLayout.Box(0,0,94,20))),"94% threshold");
        require(!covered(word,List.of(new PhotoPageLayout.Box(0,0,50,20),new PhotoPageLayout.Box(50,0,100,20))),"split word not a hit");
        int w=640,h=420;int[] p=new int[w*h];Arrays.fill(p,0xffffffff);
        for(int y=50;y<70;y++)Arrays.fill(p,y*w+30,y*w+130,0xff000000);
        var known=new PhotoPageLayout.Box(30,50,130,70);var missing=new PhotoPageLayout.Box(30,150,130,170);
        Counts c=new Counts();c.record(p,w,h,List.of(known));c.record(p,w,h,List.of(known,missing));
        Arrays.fill(p,0xffffffff);c.record(p,w,h,List.of(known));
        require(c.pages==3&&c.accepted==2&&c.complete==1&&c.partial==1&&c.rejected==1&&c.words==4&&c.acceptedWords==3&&c.coveredWords==2,"aggregate counters");
        require(c.json().contains("\"all_page_word_box_coverage\":0.500000"),"rejection denominator");
        System.out.println("PASS: coverage threshold, split-word rejection and all-page aggregate accounting");
    }
    public static void main(String[] args)throws IOException{
        if(args.length==1&&"--selftest".equals(args[0])){selftest();return;}
        require(args.length==1,"Supply local fixture directory");Path dir=Path.of(args[0]);
        List<Path> files;try(var stream=Files.list(dir)){files=stream.filter(p->p.getFileName().toString().matches("[0-9]{2}\\.png")).sorted().toList();}
        require(!files.isEmpty()&&files.size()<=MAX_PAGES,"Fixture count");Counts counts=new Counts();
        for(Path image:files){
            require(Files.isRegularFile(image,LinkOption.NOFOLLOW_LINKS)&&Files.size(image)<=24_000_000,"Image fixture bounds");
            String stem=image.getFileName().toString().substring(0,2);Path geometry=dir.resolve(stem+".tsv");
            require(Files.isRegularFile(geometry,LinkOption.NOFOLLOW_LINKS)&&Files.size(geometry)<=64_000,"Geometry fixture bounds");
            try(var input=ImageIO.createImageInputStream(image.toFile())){
                var readers=ImageIO.getImageReaders(input);require(readers.hasNext(),"Unsupported image");var reader=readers.next();
                try{reader.setInput(input,true,true);int w=reader.getWidth(0),h=reader.getHeight(0);require(w>=64&&h>=64&&(long)w*h<=PhotoPageLayout.MAX_PIXELS,"Image dimensions");
                    List<String> rows=Files.readAllLines(geometry,StandardCharsets.UTF_8);require(!rows.isEmpty()&&rows.size()<=MAX_WORDS,"Word box count");
                    ArrayList<PhotoPageLayout.Box> boxes=new ArrayList<>();
                    for(String row:rows){String[] v=row.split("\\t",-1);require(v.length==4,"Box columns");int l=Integer.parseInt(v[0]),t=Integer.parseInt(v[1]),r=Integer.parseInt(v[2]),b=Integer.parseInt(v[3]);require(l>=0&&t>=0&&r<=w&&b<=h&&l<r&&t<b,"Box bounds");boxes.add(new PhotoPageLayout.Box(l,t,r,b));}
                    BufferedImage im=reader.read(0);counts.record(im.getRGB(0,0,w,h,null,0,w),w,h,boxes);
                }finally{reader.dispose();}
            }
        }
        System.out.println(counts.json());
    }
}
