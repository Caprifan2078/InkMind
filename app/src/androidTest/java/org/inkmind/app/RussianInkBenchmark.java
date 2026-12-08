package org.inkmind.app;

import androidx.test.platform.app.InstrumentationRegistry;
import org.junit.Test;
import static org.junit.Assert.*;
import com.google.android.gms.tasks.Tasks;
import com.google.mlkit.common.model.DownloadConditions;
import com.google.mlkit.common.model.RemoteModelManager;
import com.google.mlkit.vision.digitalink.recognition.*;
import org.json.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;

public class RussianInkBenchmark {
    @Test public void testVerifiedExportOnContentProvider() throws Exception {
        org.junit.Assume.assumeTrue(android.os.Build.VERSION.SDK_INT>=29);
        android.content.Context context=InstrumentationRegistry.getInstrumentation().getTargetContext();
        android.content.ContentResolver resolver=context.getContentResolver();
        File source=File.createTempFile("verified-export-",".bin",context.getCacheDir());
        android.net.Uri uri=null;
        try {
            byte[] original=new byte[ExportPayload.CHUNK*2+17];new java.util.Random(87).nextBytes(original);
            java.nio.file.Files.write(source.toPath(),original);
            android.content.ContentValues values=new android.content.ContentValues();
            values.put(android.provider.MediaStore.MediaColumns.DISPLAY_NAME,"inkmind-test-"+java.util.UUID.randomUUID()+".bin");
            values.put(android.provider.MediaStore.MediaColumns.MIME_TYPE,"application/octet-stream");
            values.put(android.provider.MediaStore.MediaColumns.RELATIVE_PATH,android.os.Environment.DIRECTORY_DOWNLOADS+"/InkMindTests");
            values.put(android.provider.MediaStore.MediaColumns.IS_PENDING,1);
            uri=resolver.insert(android.provider.MediaStore.Downloads.getContentUri(android.provider.MediaStore.VOLUME_EXTERNAL_PRIMARY),values);
            assertNotNull(uri);
            // Existing destination is longer than source; provider must truncate or verification must refuse success.
            try(OutputStream out=resolver.openOutputStream(uri,"wt")){assertNotNull(out);out.write(new byte[original.length*2]);}
            assertEquals(VerifiedExport.Outcome.VERIFIED,MainActivity.writeVerifiedExport(resolver,uri,source));
            try(InputStream in=resolver.openInputStream(uri)){
                assertNotNull(in);byte[] actual=new byte[original.length];new DataInputStream(in).readFully(actual);
                assertArrayEquals(original,actual);assertEquals(-1,in.read());
            }
            assertArrayEquals(original,java.nio.file.Files.readAllBytes(source.toPath()));
            assertEquals(VerifiedExport.Outcome.FAILED,MainActivity.writeVerifiedExport(resolver,android.net.Uri.fromFile(source),source));
            java.nio.file.Files.write(source.toPath(),new byte[0]);
            assertEquals(VerifiedExport.Outcome.VERIFIED,MainActivity.writeVerifiedExport(resolver,uri,source));
            try(InputStream in=resolver.openInputStream(uri)){assertNotNull(in);assertEquals(-1,in.read());}
            android.net.Uri removed=uri;assertEquals(1,resolver.delete(uri,null,null));uri=null;
            assertEquals(VerifiedExport.Outcome.FAILED,MainActivity.writeVerifiedExport(resolver,removed,source));
            assertTrue(source.isFile());
        } finally {
            if(uri!=null)resolver.delete(uri,null,null);
            source.delete();
        }
    }
    @Test public void testRecognition() throws Exception { testLanguage("ru","russian"); }
    @Test public void testEnglishRecognition() throws Exception { testLanguage("en","english"); }
    private void testLanguage(String language,String prefix) throws Exception {
        verifyLocalWritingArea();
        File dir = InstrumentationRegistry.getInstrumentation().getTargetContext().getFilesDir();
        File corpus = new File(dir,prefix+"-ink.jsonl");
        File output = new File(dir,prefix+"-ink-results.jsonl");
        DigitalInkRecognitionModelIdentifier id = DigitalInkRecognitionModelIdentifier.fromLanguageTag(language.equals("en") ? "en-US" : language);
        assertNotNull(id);
        DigitalInkRecognitionModel model = DigitalInkRecognitionModel.builder(id).build();
        RemoteModelManager manager = RemoteModelManager.getInstance();
        Tasks.await(manager.download(model,new DownloadConditions.Builder().build()),10,TimeUnit.MINUTES);
        assertTrue(Tasks.await(manager.isModelDownloaded(model),60,TimeUnit.SECONDS));
        try (DigitalInkRecognizer recognizer = DigitalInkRecognition.getClient(DigitalInkRecognizerOptions.builder(model).build())) {
            if (!corpus.exists()) {
                // Transport/model smoke only. Never count this invented stroke as handwriting accuracy.
                Ink.Stroke.Builder st = Ink.Stroke.builder();
                st.addPoint(Ink.Point.create(10,10,0));
                st.addPoint(Ink.Point.create(20,40,100));
                Ink input = Ink.builder().addStroke(st.build()).build();
                // Performance only: synthetic stroke, never accuracy.
                long[] samples=new long[40];
                long cpuStart=android.os.Process.getElapsedCpuTime();
                android.os.Debug.MemoryInfo before=new android.os.Debug.MemoryInfo();
                android.os.Debug.getMemoryInfo(before);
                long coldStart=android.os.SystemClock.elapsedRealtimeNanos();
                assertNotNull(Tasks.await(recognizer.recognize(input),60,TimeUnit.SECONDS));
                long coldMs=(android.os.SystemClock.elapsedRealtimeNanos()-coldStart)/1000000;
                for(int i=0;i<samples.length;i++){
                    long start=android.os.SystemClock.elapsedRealtimeNanos();
                    assertNotNull(Tasks.await(recognizer.recognize(input),60,TimeUnit.SECONDS));
                    samples[i]=(android.os.SystemClock.elapsedRealtimeNanos()-start)/1000000;
                }
                android.os.Debug.MemoryInfo after=new android.os.Debug.MemoryInfo();
                android.os.Debug.getMemoryInfo(after);
                java.util.Arrays.sort(samples);
                JSONObject perf=new JSONObject().put("language",language).put("scope","synthetic stroke; warm recognizer; not accuracy")
                    .put("requests",samples.length).put("cold_ms",coldMs)
                    .put("warm_p50_ms",samples[19]).put("warm_p95_ms",samples[37])
                    .put("warm_max_ms",samples[39]).put("process_cpu_ms",android.os.Process.getElapsedCpuTime()-cpuStart)
                    .put("pss_before_kib",before.getTotalPss()).put("pss_after_kib",after.getTotalPss());
                try (Writer out=new OutputStreamWriter(new FileOutputStream(new File(dir,prefix+"-ink-performance.json")),StandardCharsets.UTF_8)){
                    out.write(perf.toString());
                }
                android.util.Log.i("InkBenchmark",perf.toString());
                return;
            }
            try (BufferedReader in = new BufferedReader(new InputStreamReader(new FileInputStream(corpus),StandardCharsets.UTF_8));
                 BufferedWriter out = new BufferedWriter(new OutputStreamWriter(new FileOutputStream(output),StandardCharsets.UTF_8))) {
                String line; int count=0;
                while ((line=in.readLine())!=null) {
                    JSONObject row=new JSONObject(line);
                    assertEquals(language,row.optString("language","ru"));
                    boolean hasRealTime=!row.optString("timestamp_source").startsWith("synthetic");
                    Ink ink=buildInk(row.getJSONArray("strokes"),0,hasRealTime);
                    JSONObject result=new JSONObject().put("id",row.getString("id")).put("language",language);
                    long start=android.os.SystemClock.elapsedRealtime();
                    try {
                        RecognitionContext context=RecognitionContext.builder().setPreContext(row.optString("pre_context","")).setWritingArea(new WritingArea((float)row.getDouble("width"),(float)row.getDouble("height"))).build();
                        var recognized=Tasks.await(recognizer.recognize(ink,context),60,TimeUnit.SECONDS);
                        JSONArray candidates=new JSONArray();
                        for(int i=0;i<Math.min(5,recognized.getCandidates().size());i++) candidates.put(recognized.getCandidates().get(i).getText());
                        result.put("prediction",candidates.length()==0?"":candidates.getString(0)).put("candidates",candidates);
                    } catch(Exception e) {
                        result.put("error",e.getClass().getSimpleName()+": "+e.getMessage());
                    }
                    result.put("ms",android.os.SystemClock.elapsedRealtime()-start);
                    JSONObject variants=new JSONObject();
                    // Diagnostic only: this dataset omits explicit pen-up events.
                    // Try two fixed thresholds without selecting by the answer key.
                    if ("inferred_gap_120ms".equals(row.optString("stroke_boundaries"))) {
                        for(int gap:new int[]{60,240}){
                            JSONObject variant=new JSONObject();
                            long started=android.os.SystemClock.elapsedRealtime();
                            try {
                                Ink alternative=buildInk(row.getJSONArray("strokes"),gap);
                                RecognitionContext context=RecognitionContext.builder().setPreContext(row.optString("pre_context","")).setWritingArea(new WritingArea((float)row.getDouble("width"),(float)row.getDouble("height"))).build();
                                var recognized=Tasks.await(recognizer.recognize(alternative,context),60,TimeUnit.SECONDS);
                                JSONArray candidates=new JSONArray();
                                for(int j=0;j<Math.min(5,recognized.getCandidates().size());j++)candidates.put(recognized.getCandidates().get(j).getText());
                                variant.put("prediction",candidates.length()==0?"":candidates.getString(0)).put("candidates",candidates);
                            } catch(Exception e){variant.put("error",e.getClass().getSimpleName());}
                            variant.put("ms",android.os.SystemClock.elapsedRealtime()-started);
                            variants.put("gap"+gap,variant);
                        }
                    }
                    // Measure the actual recognizer on the same source with denser geometry.
                    // This is a fixed paired experiment, not a reference-selected answer.
                    JSONObject denseResult=new JSONObject();
                    long denseStart=android.os.SystemClock.elapsedRealtime();
                    try {
                        double step=Math.max(2,Math.min(8,row.getDouble("height")/12));
                        JSONArray dense=densifiedStrokes(row.getJSONArray("strokes"),step,24000);
                        RecognitionContext context=RecognitionContext.builder().setPreContext(row.optString("pre_context","")).setWritingArea(new WritingArea((float)row.getDouble("width"),(float)row.getDouble("height"))).build();
                        var recognized=Tasks.await(recognizer.recognize(buildInk(dense,0,hasRealTime),context),60,TimeUnit.SECONDS);
                        JSONArray candidates=new JSONArray();
                        for(int j=0;j<Math.min(5,recognized.getCandidates().size());j++)candidates.put(recognized.getCandidates().get(j).getText());
                        denseResult.put("prediction",candidates.length()==0?"":candidates.getString(0)).put("candidates",candidates);
                    } catch(Exception e){denseResult.put("error",e.getClass().getSimpleName());}
                    denseResult.put("ms",android.os.SystemClock.elapsedRealtime()-denseStart);
                    variants.put("denseGeometry",denseResult);
                    // When a source lacks timing, compare explicit no-time input against
                    // the legacy synthetic clock. Do not select variants by reference.
                    if(!hasRealTime){
                        JSONObject clockResult=new JSONObject();
                        long clockStart=android.os.SystemClock.elapsedRealtime();
                        try {
                            RecognitionContext context=RecognitionContext.builder().setPreContext(row.optString("pre_context","")).setWritingArea(new WritingArea((float)row.getDouble("width"),(float)row.getDouble("height"))).build();
                            var recognized=Tasks.await(recognizer.recognize(buildInk(row.getJSONArray("strokes"),0,true),context),60,TimeUnit.SECONDS);
                            JSONArray candidates=new JSONArray();
                            for(int k=0;k<Math.min(5,recognized.getCandidates().size());k++)candidates.put(recognized.getCandidates().get(k).getText());
                            clockResult.put("prediction",candidates.length()==0?"":candidates.getString(0)).put("candidates",candidates);
                        } catch(Exception e){clockResult.put("error",e.getClass().getSimpleName());}
                        clockResult.put("ms",android.os.SystemClock.elapsedRealtime()-clockStart);
                        variants.put("placeholderClock",clockResult);
                    }
                    // Paired experiment on Russian human traces: mirror the production
                    // localLineInk/primaryInkInput geometry, without answer-based selection.
                    if ("ru".equals(language)) {
                        JSONObject localResult=new JSONObject();
                        long localStart=android.os.SystemClock.elapsedRealtime();
                        try {
                            JSONObject local=localWritingArea(row.getJSONArray("strokes"),row.getDouble("height"));
                            RecognitionContext context=RecognitionContext.builder().setPreContext(row.optString("pre_context",""))
                                .setWritingArea(new WritingArea((float)local.getDouble("width"),(float)local.getDouble("height"))).build();
                            var recognized=Tasks.await(recognizer.recognize(buildInk(local.getJSONArray("strokes"),0,hasRealTime),context),60,TimeUnit.SECONDS);
                            JSONArray candidates=new JSONArray();
                            for(int k=0;k<Math.min(5,recognized.getCandidates().size());k++) candidates.put(recognized.getCandidates().get(k).getText());
                            localResult.put("prediction",candidates.length()==0?"":candidates.getString(0)).put("candidates",candidates);
                        } catch(Exception e){localResult.put("error",e.getClass().getSimpleName());}
                        localResult.put("ms",android.os.SystemClock.elapsedRealtime()-localStart);
                        variants.put("localWritingArea",localResult);
                    }
                    result.put("variants",variants);
                    out.write(result.toString());out.newLine();out.flush();count++;
                }
                assertTrue("Empty corpus",count>0);
            }
        }
    }
    private JSONObject localWritingArea(JSONArray strokes,double estimatedHeight) throws JSONException {
        double xmin=Double.POSITIVE_INFINITY,ymin=Double.POSITIVE_INFINITY,xmax=Double.NEGATIVE_INFINITY,ymax=Double.NEGATIVE_INFINITY;
        for(int i=0;i<strokes.length();i++){
            JSONArray points=strokes.getJSONArray(i);
            for(int j=0;j<points.length();j++){
                JSONArray p=points.getJSONArray(j);
                double x=p.getDouble(0),y=p.getDouble(1);
                if(!Double.isFinite(x)||!Double.isFinite(y))throw new JSONException("Invalid coordinate");
                xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);ymin=Math.min(ymin,y);ymax=Math.max(ymax,y);
            }
        }
        if(!Double.isFinite(xmin))throw new JSONException("Empty writing area");
        double pad=Math.max(2,Math.min(12,(ymax-ymin)*.07));
        double w=Math.max(8,xmax-xmin+2*pad),h=Math.max(Math.max(8,ymax-ymin+2*pad),estimatedHeight);
        if(w>1000000||h>1000000)throw new JSONException("Writing area too large");
        JSONArray result=new JSONArray();
        for(int i=0;i<strokes.length();i++){
            JSONArray points=strokes.getJSONArray(i),output=new JSONArray();
            for(int j=0;j<points.length();j++){
                JSONArray p=points.getJSONArray(j),point=new JSONArray().put(p.getDouble(0)-xmin+pad).put(p.getDouble(1)-ymin+pad);
                for(int k=2;k<p.length();k++)point.put(p.get(k));
                output.put(point);
            }
            result.put(output);
        }
        return new JSONObject().put("width",w).put("height",h).put("strokes",result);
    }
    private void verifyLocalWritingArea() throws JSONException {
        JSONArray points=new JSONArray("[[[100,240,1000,0.4],[140,260,1020,0.6]],[[120,232,1030,0.5]]]");
        String before=points.toString();
        JSONObject local=localWritingArea(points,50);
        assertEquals(44.0,local.getDouble("width"),0.000001);
        assertEquals(50.0,local.getDouble("height"),0.000001);
        JSONArray p=local.getJSONArray("strokes").getJSONArray(0).getJSONArray(0);
        assertEquals(2.0,p.getDouble(0),0.000001);
        assertEquals(10.0,p.getDouble(1),0.000001);
        assertEquals(1000L,p.getLong(2));
        assertEquals(0.4,p.getDouble(3),0.000001);
        assertEquals(before,points.toString());
    }
    private JSONArray densifiedStrokes(JSONArray strokes,double step,int limit) throws JSONException {
        JSONArray result=new JSONArray();int count=0;
        for(int i=0;i<strokes.length();i++){
            JSONArray input=strokes.getJSONArray(i),output=new JSONArray();
            if(input.length()==0)throw new JSONException("Empty stroke");
            output.put(input.getJSONArray(0));if(++count>limit)throw new JSONException("Point budget");
            for(int j=1;j<input.length();j++){
                JSONArray a=input.getJSONArray(j-1),b=input.getJSONArray(j);
                double dx=b.getDouble(0)-a.getDouble(0),dy=b.getDouble(1)-a.getDouble(1);
                long ta=a.getLong(2),tb=b.getLong(2);
                if(tb<ta)throw new JSONException("Nonmonotonic timestamps");
                int parts=Math.min(32,Math.max(1,(int)Math.ceil(Math.hypot(dx,dy)/step)));
                if(count+parts>limit)throw new JSONException("Point budget");
                for(int k=1;k<parts;k++){
                    double t=(double)k/parts;
                    output.put(new JSONArray().put(a.getDouble(0)+dx*t).put(a.getDouble(1)+dy*t).put(Math.round(ta+(tb-ta)*t)));
                }
                output.put(b);count+=parts;
            }
            result.put(output);
        }
        return result;
    }
    private Ink buildInk(JSONArray strokes,int gap) throws JSONException {return buildInk(strokes,gap,true);}
    private Ink buildInk(JSONArray strokes,int gap,boolean measuredTime) throws JSONException {
        Ink.Builder ink=Ink.builder();
        Ink.Stroke.Builder st=null;
        float previousX=0,previousY=0;
        long previousTime=0;
        for(int i=0;i<strokes.length();i++){
            JSONArray points=strokes.getJSONArray(i);
            for(int j=0;j<points.length();j++){
                JSONArray p=points.getJSONArray(j);
                float x=(float)p.getDouble(0),y=(float)p.getDouble(1);
                long t=p.getLong(2);
                boolean boundary=st==null||(gap==0?j==0:(t-previousTime>=gap&&Math.hypot(x-previousX,y-previousY)>=3));
                if(boundary){if(st!=null)ink.addStroke(st.build());st=Ink.Stroke.builder();}
                st.addPoint(measuredTime?Ink.Point.create(x,y,t):Ink.Point.create(x,y));previousX=x;previousY=y;previousTime=t;
            }
        }
        if(st!=null)ink.addStroke(st.build());
        return ink.build();
    }
    // Exercise the real JavaScript bridge, not just a standalone ML Kit client.
    private String evaluate(android.app.Instrumentation inst,android.webkit.WebView web,String script) throws Exception {
        java.util.concurrent.CountDownLatch latch=new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<String> result=new java.util.concurrent.atomic.AtomicReference<>();
        inst.runOnMainSync(()->web.evaluateJavascript(script,value->{result.set(value);latch.countDown();}));
        assertTrue("WebView JS callback timed out",latch.await(10,TimeUnit.SECONDS));
        return result.get();
    }

    private Object cachedClient(android.app.Instrumentation inst,MainActivity activity) throws Exception {
        java.lang.reflect.Field field=MainActivity.class.getDeclaredField("recognitionClients");
        field.setAccessible(true);
        RecognitionClientCache<?> cache=(RecognitionClientCache<?>)field.get(activity);
        java.util.concurrent.atomic.AtomicReference<Object> result=new java.util.concurrent.atomic.AtomicReference<>();
        inst.runOnMainSync(()->result.set(cache.get("ru")));
        return result.get();
    }

    @Test public void testNativeBridgeAndWarmClient() throws Exception {
        android.app.Instrumentation inst=InstrumentationRegistry.getInstrumentation();
        var id=DigitalInkRecognitionModelIdentifier.fromLanguageTag("ru");
        assertNotNull(id);
        var model=DigitalInkRecognitionModel.builder(id).build();
        Tasks.await(RemoteModelManager.getInstance().download(model,new DownloadConditions.Builder().build()),10,TimeUnit.MINUTES);
        MainActivity activity=(MainActivity)inst.startActivitySync(new android.content.Intent(inst.getTargetContext(),MainActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            java.util.concurrent.atomic.AtomicReference<android.webkit.WebView> view=new java.util.concurrent.atomic.AtomicReference<>();
            inst.runOnMainSync(()->{
                android.view.ViewGroup root=activity.findViewById(android.R.id.content);
                view.set((android.webkit.WebView)root.getChildAt(0));
            });
            android.webkit.WebView web=view.get();
            assertNotNull(web);
            long deadline=android.os.SystemClock.elapsedRealtime()+30000;
            while(!"true".equals(evaluate(inst,web,"Boolean(window.InkNative && window.inkRecognitionV2Result && document.readyState==='complete')"))){
                assertTrue("InkMind editor did not start",android.os.SystemClock.elapsedRealtime()<deadline);
                Thread.sleep(100);
            }
            evaluate(inst,web,"window.inkRecognitionV2Result=(ok,msg)=>{window.__inkBenchReply={ok,msg:JSON.parse(msg)}};true");
            JSONArray strokes=new JSONArray();
            for(int i=0;i<24;i++){
                JSONArray points=new JSONArray();
                for(int j=0;j<20;j++)points.put(new JSONArray().put(i*19+j*.7).put(20+Math.sin(j*.35)*12).put(1760000000000L+i*200+j*8));
                strokes.put(new JSONObject().put("tool","pen").put("points",points));
            }
            Object first=null;
            long[] elapsed=new long[12];
            for(int i=0;i<elapsed.length;i++){
                String req="bridge-"+i;
                String script="window.__inkBenchReply=null;window.InkNative.recognizeV2("+JSONObject.quote(req)+",\"ru\","+JSONObject.quote(strokes.toString())+",\"\",500,60);true";
                long start=android.os.SystemClock.elapsedRealtime();
                evaluate(inst,web,script);
                JSONObject reply=null;
                long end=start+30000;
                while(android.os.SystemClock.elapsedRealtime()<end){
                    Object decoded=new JSONTokener(evaluate(inst,web,"JSON.stringify(window.__inkBenchReply||null)")).nextValue();
                    if(decoded instanceof String && !"null".equals(decoded)){reply=new JSONObject((String)decoded);break;}
                    Thread.sleep(25);
                }
                assertNotNull("Native bridge response timed out",reply);
                assertTrue(reply.toString(),reply.getBoolean("ok"));
                assertEquals(req,reply.getJSONObject("msg").getString("id"));
                assertTrue(reply.getJSONObject("msg").has("candidates"));
                Object cached=cachedClient(inst,activity);
                assertNotNull(cached);
                if(i==0)first=cached;else assertSame("Native client recreated unnecessarily",first,cached);
                elapsed[i]=android.os.SystemClock.elapsedRealtime()-start;
            }
            JSONObject report=new JSONObject().put("scope","12 real bridge requests; synthetic multi-stroke lines, not accuracy")
                .put("requests",elapsed.length).put("cold_bridge_ms",elapsed[0]).put("reused_requests",elapsed.length-1)
                .put("elapsed_ms",new JSONArray(elapsed));
            try(Writer writer=new OutputStreamWriter(new FileOutputStream(new File(inst.getTargetContext().getFilesDir(),"russian-ink-bridge.json")),StandardCharsets.UTF_8)){
                writer.write(report.toString());
            }
            android.util.Log.i("InkBenchmark",report.toString());
        } finally {inst.runOnMainSync(activity::finish);}
    }

    /** Reject uniform/blank content independently of status/navigation bars. */
    private int[] screenshotContrast(android.graphics.Bitmap bitmap, android.graphics.Rect area) {
        int left=Math.max(0,area.left),top=Math.max(0,area.top);
        int right=Math.min(bitmap.getWidth(),area.right),bottom=Math.min(bitmap.getHeight(),area.bottom);
        int[] bins=new int[16];int total=0;
        for(int y=top;y<bottom;y+=3)for(int x=left;x<right;x+=3){
            int p=bitmap.getPixel(x,y);
            int luma=(77*android.graphics.Color.red(p)+150*android.graphics.Color.green(p)+29*android.graphics.Color.blue(p))>>8;
            bins[luma>>4]++;total++;
        }
        int populated=0,dominant=0,low=16,high=-1;
        for(int i=0;i<bins.length;i++){
            dominant=Math.max(dominant,bins[i]);
            if(bins[i]>=Math.max(3,total/2000)){populated++;low=Math.min(low,i);high=i;}
        }
        return new int[]{total,dominant,populated,high-low};
    }

    private boolean hasRenderedContent(int[] stats){
        return stats[0]>100 && stats[0]-stats[1]>=Math.max(20,stats[0]/100) && stats[2]>=3 && stats[3]>=4;
    }

    private android.graphics.Bitmap captureReview(android.app.Instrumentation inst,MainActivity activity,
            android.webkit.WebView web,JSONObject report) throws Exception {
        java.util.concurrent.CountDownLatch visual=new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<android.graphics.Rect> bounds=new java.util.concurrent.atomic.AtomicReference<>();
        inst.runOnMainSync(()->{
            int[] xy=new int[2];web.getLocationOnScreen(xy);
            bounds.set(new android.graphics.Rect(xy[0],xy[1],xy[0]+web.getWidth(),xy[1]+web.getHeight()));
            web.postVisualStateCallback(42,new android.webkit.WebView.VisualStateCallback(){
                @Override public void onComplete(long requestId){web.invalidate();visual.countDown();}
            });
        });
        assertTrue("WebView did not submit visual state",visual.await(10,TimeUnit.SECONDS));
        long until=android.os.SystemClock.elapsedRealtime()+5000;
        android.graphics.Bitmap last=null;
        while(android.os.SystemClock.elapsedRealtime()<until){
            inst.waitForIdleSync();Thread.sleep(150);
            android.graphics.Bitmap current=inst.getUiAutomation().takeScreenshot();
            if(current==null)continue;
            if(last!=null)last.recycle();last=current;
            int[] stats=screenshotContrast(current,bounds.get());
            if(hasRenderedContent(stats)){
                report.put("screenshotMethod","display").put("contrast",new JSONArray(stats));
                return current;
            }
        }
        // Keep a failed display frame as evidence. PixelCopy captures the actual
        // Activity window surface, not a reconstruction or a mock HTML image.
        if(last!=null){
            try(FileOutputStream out=new FileOutputStream(new File(inst.getTargetContext().getFilesDir(),"ink-review-ui-blank.png"))){
                last.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out);
            }finally{last.recycle();}
        }
        java.util.concurrent.atomic.AtomicReference<android.graphics.Bitmap> target=new java.util.concurrent.atomic.AtomicReference<>();
        java.util.concurrent.atomic.AtomicInteger copyResult=new java.util.concurrent.atomic.AtomicInteger(-1);
        java.util.concurrent.CountDownLatch copy=new java.util.concurrent.CountDownLatch(1);
        inst.runOnMainSync(()->{
            android.view.View decor=activity.getWindow().getDecorView();
            int w=decor.getWidth(),h=decor.getHeight();
            if(w<=0||h<=0||((long)w*h)>8000000){copy.countDown();return;}
            android.graphics.Bitmap bitmap=android.graphics.Bitmap.createBitmap(w,h,android.graphics.Bitmap.Config.ARGB_8888);
            target.set(bitmap);
            try{android.view.PixelCopy.request(activity.getWindow(),bitmap,result->{copyResult.set(result);copy.countDown();},
                new android.os.Handler(android.os.Looper.getMainLooper()));}
            catch(Exception e){copy.countDown();}
        });
        assertTrue("PixelCopy callback missing",copy.await(10,TimeUnit.SECONDS));
        android.graphics.Bitmap window=target.get();
        if(window==null||copyResult.get()!=android.view.PixelCopy.SUCCESS){
            if(window!=null)window.recycle();
            throw new AssertionError("Display capture blank; PixelCopy error "+copyResult.get());
        }
        int[] stats=screenshotContrast(window,new android.graphics.Rect(0,0,window.getWidth(),window.getHeight()));
        report.put("screenshotMethod","window_pixelcopy").put("contrast",new JSONArray(stats));
        if(!hasRenderedContent(stats)){
            try(FileOutputStream out=new FileOutputStream(new File(inst.getTargetContext().getFilesDir(),"ink-review-ui-blank.png"))){
                window.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out);
            }finally{window.recycle();}
            throw new AssertionError("Both Android display and window capture lack visible content");
        }
        return window;
    }

    @Test public void testReviewUiPreservesEdits() throws Exception {
        android.app.Instrumentation inst=InstrumentationRegistry.getInstrumentation();
        MainActivity activity=(MainActivity)inst.startActivitySync(new android.content.Intent(inst.getTargetContext(),MainActivity.class)
            .addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK));
        try {
            java.util.concurrent.atomic.AtomicReference<android.webkit.WebView> view=new java.util.concurrent.atomic.AtomicReference<>();
            inst.runOnMainSync(()->{
                android.view.ViewGroup root=activity.findViewById(android.R.id.content);
                view.set((android.webkit.WebView)root.getChildAt(0));
            });
            android.webkit.WebView web=view.get();assertNotNull(web);
            long deadline=android.os.SystemClock.elapsedRealtime()+30000;
            while(!"true".equals(evaluate(inst,web,"Boolean(typeof showReview==='function' && typeof state!=='undefined' && state && document.readyState==='complete')"))){
                assertTrue("Editor did not start",android.os.SystemClock.elapsedRealtime()<deadline);Thread.sleep(100);
            }
            // Exercise the new layout mode in the actual WebView, not only in Node.
            String columnFixture="(()=>{const p=(x,y)=>({tool:'pen',points:[[x,y,0],[x+10,y+20,10]]});"
                +"const strokes=[p(20,0),p(440,0),p(20,45),p(440,45),p(60,0),p(480,0),p(60,45),p(480,45)];"
                +"const lines=segmentInk(strokes,'columns',800);if(lines.length!==4||lines.map(l=>l.column).join(',')!=='1,1,2,2')return false;"
                +"lines[1].candidates=['левая колонка'];return recognitionContext(lines,2)===''&&new Set(lines.flatMap(l=>l.strokes)).size===strokes.length&&Boolean(document.querySelector('#recognitionMode option[value=columns]'))})()";
            assertEquals("true",evaluate(inst,web,columnFixture));
            // Fresh libraries intentionally have no sample lecture. Create an
            // in-memory test lecture without invoking persistence or changing first-run UX.
            assertEquals("true",evaluate(inst,web,"(()=>{if(!current()){const f=state.folders[0];if(!f)return false;const n=note(f.id,'UI test fixture');state.notes.push(n);ni=n.id;fi=f.id;pi=0;render();setView('write')}return Boolean(current()&&curPage())})()"));
            // Exercise the long outline in the real WebView without persisting fixture notes.
            String outlineFixture="(()=>{const n=current();if(!n)return false;const oldPages=n.pages,oldPi=pi;"
                +"try{n.pages=Array.from({length:1001},(_,i)=>({id:'outline-fixture-'+i,label:i===900?'Финал':'',text:'Экономический\\n анализ '+i,bookmark:i%100===0}));pi=900;showOutline();"
                +"const c=document.getElementById('modalContent'),count=c.querySelector('#folioPageCount'),prev=c.querySelector('#folioPagePrev'),next=c.querySelector('#folioPageNext'),q=c.querySelector('#folioSearch'),only=c.querySelector('input[type=checkbox]');"
                +"if(!count||!prev||!next||!q||!only||c.querySelectorAll('.folio-item').length!==100||count.textContent!=='901–1000 из 1001'||!c.querySelector('.folio-item.active'))return false;"
                +"next.click();if(c.querySelectorAll('.folio-item').length!==1||!next.disabled||prev.disabled)return false;"
                +"prev.click();if(c.querySelectorAll('.folio-item').length!==100)return false;"
                +"q.value='экономический анализ';q.dispatchEvent(new Event('input',{bubbles:true}));if(count.textContent!=='1–100 из 1001'||!prev.disabled)return false;"
                +"only.checked=true;only.dispatchEvent(new Event('change',{bubbles:true}));if(c.querySelectorAll('.folio-item').length!==11||getComputedStyle(count.parentElement).display!=='none')return false;"
                +"q.value='не найдено';q.dispatchEvent(new Event('input',{bubbles:true}));return c.querySelectorAll('.folio-item').length===0&&c.textContent.includes('Ничего не найдено');"
                +"}finally{document.getElementById('modal').close();n.pages=oldPages;pi=oldPi}})()";
            assertEquals("true",evaluate(inst,web,outlineFixture));
            // Actual WebView canvas pixels: stationary tap, marker opacity and horizontal arrowhead.
            String inkPixels="(()=>{const c=document.createElement('canvas');c.width=180;c.height=100;const x=c.getContext('2d');"
                +"const tap={tool:'pen',color:'#123456',width:4,points:[[15,15,1,.8],[15,15,2,0]]};"
                +"stroke(x,tap);if(x.getImageData(15,15,1,1).data[3]<200)return false;"
                +"x.clearRect(0,0,180,100);stroke(x,{...tap,tool:'marker'});const alpha=x.getImageData(15,15,1,1).data[3];if(alpha<60||alpha>90)return false;"
                +"x.clearRect(0,0,180,100);const arrow=shapeAt([30,50],[150,50],'arrow');drawObject(x,arrow);"
                +"if(x.getImageData(60,50,1,1).data[3]<100)return false;"
                +"const wing=x.getImageData(133,42,16,6).data;if(!wing.some((v,i)=>i%4===3&&v>50))return false;"
                +"const samples=[{tool:'pen',width:2,points:[[30,20],[30,40]]},{tool:'marker',width:2,points:[[100,20],[100,40]]}];"
                +"return InkGeometry.erasePath(samples,[[0,30],[60,30]],false).length===1&&InkGeometry.erasePath(samples,[[0,30],[150,30]],true)[0]===samples[0]})()";
            assertEquals("true",evaluate(inst,web,inkPixels));
            // Check actual rendered toolbar contrast, hit areas and paper presets.
            String compactUi="(()=>{const pen=document.querySelector('[data-tool=pen]'),tab=document.getElementById('writeTab');"
                +"if(!pen.classList.contains('tool-icon')||!tab.classList.contains('tool-icon')||!pen.getAttribute('aria-label'))return false;"
                +"const r=pen.getBoundingClientRect();if(r.width<40||r.height<40||getComputedStyle(pen,'::before').maskImage==='none')return false;"
                +"const dark=document.body.classList.contains('dark');document.body.classList.add('dark');"
                +"const color=getComputedStyle(tab).color,bg=getComputedStyle(tab).backgroundColor;document.body.classList.toggle('dark',dark);"
                +"return color!==bg&&['graph','practice','wide','music'].every(v=>document.querySelector('#paper option[value='+v+']'))&&document.getElementById('zoomRange').max==='1000'})()";
            assertEquals("true",evaluate(inst,web,compactUi));
            String notebookToolbar="(()=>{const core=document.querySelector('.writing-core'),actions=document.querySelector('.writing-actions'),extra=document.getElementById('writingExtra'),more=document.getElementById('moreInk');"
                +"if(!core||!actions||!extra||!more||core.children.length!==7||actions.children.length!==5||extra.children.length!==9)return false;"
                +"const width=document.documentElement.clientWidth;for(const b of [...core.children,...actions.children]){const r=b.getBoundingClientRect();if(r.width<40||r.height<40||r.left<0||r.right>width+1)return false}"
                +"if(getComputedStyle(extra).display!=='none')return false;"
                +"more.click();try{return more.getAttribute('aria-expanded')==='true'&&getComputedStyle(extra).display!=='none'&&Array.from(extra.children).every(b=>b.getBoundingClientRect().width>=40)}finally{more.click()}})()";
            assertEquals("true",evaluate(inst,web,notebookToolbar));
            String languageSettings="(()=>{const b=document.getElementById('inkLanguage'),expected=recognitionSettings(document.getElementById('lang').value,document.getElementById('recognitionMode').value);"
                +"if(b.textContent!==expected.short||!b.getAttribute('aria-label').includes(expected.tag))return false;"
                +"b.click();try{const c=document.getElementById('modalContent'),selects=c.querySelectorAll('select');return selects.length===2&&selects[0].value===expected.tag&&selects[1].value===expected.mode}finally{document.getElementById('modal').close()}})()";
            assertEquals("true",evaluate(inst,web,languageSettings));
            String mobileFit="(()=>{if(innerWidth>700||innerHeight<560)return true;const bar=document.querySelector('.pagebar'),sheet=canvas.parentElement;"
                +"return bar.getBoundingClientRect().bottom<=innerHeight+2&&sheet.getBoundingClientRect().height>=150})()";
            assertEquals("true",evaluate(inst,web,mobileFit));
            // Preserve a real emulator capture of the editor, not just the review dialog.
            android.graphics.Bitmap editorFrame=inst.getUiAutomation().takeScreenshot();
            if(editorFrame!=null){
                try(FileOutputStream out=new FileOutputStream(new File(inst.getTargetContext().getFilesDir(),"ink-editor-ui.png"))){
                    assertTrue(editorFrame.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out));
                }finally{editorFrame.recycle();}
            }
            String directRecognition="(()=>{const panel=document.getElementById('inkRecognitionStatus'),message=document.getElementById('inkRecognitionMessage');"
                +"try{recognitionButtons(true);reportInkProgress('Строка 2 из 4');status('Аудиозапись сохранена');"
                +"return !panel.hidden&&message.textContent==='Строка 2 из 4'&&document.getElementById('inkRecognitionStop').getBoundingClientRect().height>=40;"
                +"}finally{recognitionButtons(false)}})()";
            assertEquals("true",evaluate(inst,web,directRecognition));
            String zoomDetail="(()=>{const z=zoom,q=qualityMode,box=canvas.parentElement,l=box.scrollLeft,t=box.scrollTop;"
                +"try{qualityMode='auto';setZoom(10);box.scrollLeft=0;box.scrollTop=0;drawDetail();"
                +"const c=detailCanvas;if(!c||c.hidden||c.width*c.height>2000000||getComputedStyle(c).pointerEvents!=='none')return false;"
                +"if(c.getContext('2d').getImageData(0,0,1,1).data[3]!==255)return false;"
                +"qualityMode='economy';drawDetail();return c.hidden&&c.width===1&&c.height===1;"
                +"}finally{qualityMode=q;setZoom(z);box.scrollLeft=l;box.scrollTop=t;draw()}})()";
            assertEquals("true",evaluate(inst,web,zoomDetail));
            String centeredZoom="(()=>{const z=zoom,box=canvas.parentElement,l=box.scrollLeft,t=box.scrollTop;"
                +"try{setZoom(2);box.scrollLeft=20;box.scrollTop=20;const v={left:box.scrollLeft,top:box.scrollTop,width:box.clientWidth,height:box.clientHeight},plan=zoomPlan(2,2.5,v);"
                +"document.getElementById('zoomIn').click();if(Math.abs(zoom-2.5)>1e-8)return false;"
                +"if(Math.abs(box.scrollLeft-Math.min(plan.left,box.scrollWidth-box.clientWidth))>2||Math.abs(box.scrollTop-Math.min(plan.top,box.scrollHeight-box.clientHeight))>2)return false;"
                +"document.getElementById('zoomOut').click();return Math.abs(zoom-2)<1e-8;"
                +"}finally{setZoom(z);box.scrollLeft=l;box.scrollTop=t}})()";
            assertEquals("true",evaluate(inst,web,centeredZoom));
            String sheetFocus="(()=>{const p=curPage(),saved=snapshot(p),oldUndo=undo.slice(),oldRedo=redo.slice(),oldFocus=document.body.classList.contains('focus');"
                +"try{const v=planSheetExpansion({width:800,height:1000,strokes:[{points:[[20,30,123,.4]]}],objects:[{x:10,y:15}]},'left',400);"
                +"if(!v||v.strokes[0].points[0][0]!==420||v.objects[0].x!==410)return false;"
                +"if(!oldFocus)document.getElementById('focus').click();"
                +"const tabs=document.querySelector('.worktabs'),pen=document.querySelector('[data-tool=pen]');"
                +"return document.body.classList.contains('focus')&&getComputedStyle(tabs).display==='none'&&pen.getBoundingClientRect().width>=40&&canvas.getBoundingClientRect().width>0;"
                +"}finally{if(document.body.classList.contains('focus')!==oldFocus)document.getElementById('focus').click();restoreSnapshot(saved);undo=oldUndo;redo=oldRedo;draw();historyButtons()}})()";
            assertEquals("true",evaluate(inst,web,sheetFocus));
            // Controlled UI fixture; deliberately not an accuracy test or personal note.
            String script="(()=>{const make=(candidates)=>({candidates,strokes:[{tool:'pen',color:'#223366',width:2,points:[[15,20,0,.5],[28,10,5,.5],[40,30,10,.5],[50,15,20,.5]]}],width:60,height:40});"
                +"const lines=[make(['Первая строка','Первая строчка']),make(['Цена 15 рублей','Цена 150 рублей']),make(['Третья строка','Третья строчка'])];"
                +"showReview({items:[{id:'review-fixture',number:1,lines}],note:'not-a-real-note',total:3,started:performance.now(),lang:'ru',rules:[]});"
                +"const content=document.getElementById('modalContent'),area=content.querySelector('textarea');"
                +"const select=content.querySelector('select[data-ink-review-line=\"1\"]');"
                +"if(!area||!select)return false;"
                +"const priority=content.querySelector('.review-priority button'),originals=content.querySelectorAll('details[data-ink-original]'),before=area.value;"
                +"if(!priority||originals.length!==3)return false;priority.click();if(!originals[1].open||area.value!==before)return false;originals[1].open=false;"
                +"const actions=content.querySelector('.review-actions');if(!actions||actions.children.length!==2||!actions.children[0].disabled||getComputedStyle(actions.children[0]).display!=='none'||actions.children[1].getBoundingClientRect().height<40)return false;"
                +"const partial=omitUnrecognizedLines('Цена 150 рублей\\n[не распознано]\\nКонец');if(partial.removed!==1||partial.text!=='Цена 150 рублей\\nКонец')return false;"
                +"if(getComputedStyle(content.querySelector('.ink-transcript-review')).overflowY!=='visible')return false;"
                +"area.value='Моя первая правка\\nЦена 15 рублей\\nМоя третья правка';area.dispatchEvent(new Event('input',{bubbles:true}));"
                +"select.value='1';select.dispatchEvent(new Event('change',{bubbles:true}));"
                +"if(area.value!=='Моя первая правка\\nЦена 150 рублей\\nМоя третья правка')return false;"
                +"if(lines[1].choice!==1)return false;"
                +"area.blur();content.querySelectorAll('details').forEach(x=>{if(x.querySelector('select'))x.open=true});"
                +"const original=content.querySelector('details[data-ink-original]');if(!original)return false;original.open=true;"
                +"window.__reviewUiTest={textPreserved:true,selected:lines[1].choice};return true})()";
            assertEquals("true",evaluate(inst,web,script));
            // Opening details schedules canvas creation; wait for its actual rendered DOM.
            deadline=android.os.SystemClock.elapsedRealtime()+5000;
            while(!"true".equals(evaluate(inst,web,"Boolean(document.querySelector('#modalContent details[data-ink-original] canvas'))"))){
                assertTrue("Original preview not rendered",android.os.SystemClock.elapsedRealtime()<deadline);Thread.sleep(50);
            }
            String metrics="JSON.stringify((()=>{const dialog=document.getElementById('modal'),r=dialog.getBoundingClientRect(),c=dialog.querySelector('canvas'),s=dialog.querySelector('select[data-ink-review-line=\"1\"]'),label=dialog.querySelector('.review-check'),check=label.querySelector('input'),lr=label.getBoundingClientRect(),cr=check.getBoundingClientRect(),css=getComputedStyle(label);return {textPreserved:window.__reviewUiTest.textPreserved,selected:window.__reviewUiTest.selected,viewport:innerWidth,dialogWidth:r.width,dialogHeight:r.height,screenFit:r.left>=-1&&r.right<=innerWidth+1&&r.top>=-1&&r.bottom<=innerHeight+1,canvasWidth:c.width,canvasHeight:c.height,selection:s.value,checkWidth:cr.width,checkHeight:cr.height,labelHeight:lr.height,labelDisplay:css.display,horizontalFit:dialog.scrollWidth<=dialog.clientWidth+1}})())";
            Object raw=new JSONTokener(evaluate(inst,web,metrics)).nextValue();
            assertTrue(raw instanceof String);JSONObject report=new JSONObject((String)raw);
            assertTrue("Dialog extends outside viewport",report.getBoolean("screenFit"));
            assertTrue(report.getInt("canvasWidth")>1&&report.getInt("canvasHeight")>1);
            assertEquals("1",report.getString("selection"));
            assertEquals("flex",report.getString("labelDisplay"));
            assertTrue("Checkbox stretched",report.getDouble("checkWidth")<=24 && report.getDouble("checkWidth")>=16);
            assertTrue("Touch target too small",report.getDouble("labelHeight")>=44);
            assertTrue("Review horizontal overflow",report.getBoolean("horizontalFit"));
            android.graphics.Bitmap screenshot=captureReview(inst,activity,web,report);
            assertNotNull("Screenshot unavailable",screenshot);
            try(FileOutputStream out=new FileOutputStream(new File(inst.getTargetContext().getFilesDir(),"ink-review-ui.png"))){
                assertTrue(screenshot.compress(android.graphics.Bitmap.CompressFormat.PNG,100,out));
            }finally{screenshot.recycle();}
            try(Writer writer=new OutputStreamWriter(new FileOutputStream(new File(inst.getTargetContext().getFilesDir(),"ink-review-ui.json")),StandardCharsets.UTF_8)){
                writer.write(report.toString());
            }
            evaluate(inst,web,"document.getElementById('modal').close();true");
            // All-failed page still exposes its original ink and manual recovery.
            String recovery="(()=>{const line={candidates:[],error:'Тестовый отказ',strokes:[{tool:'pen',points:[[10,10,0],[20,25,10]],color:'#223366',width:2}],width:50,height:40};"
                +"showReview({items:[{id:'failed-fixture',number:1,lines:[line]}],note:'not-a-real-note',total:1,started:performance.now(),lang:'ru',rules:[]});"
                +"const content=document.getElementById('modalContent'),area=content.querySelector('textarea'),check=content.querySelector('.reviewcard input[type=checkbox]');"
                +"return Boolean(area&&area.value==='[не распознано]'&&check&&!check.checked&&content.querySelector('details[data-ink-original]')&&content.querySelector('[role=alert]'))})()";
            assertEquals("true",evaluate(inst,web,recovery));
            evaluate(inst,web,"document.getElementById('modal').close();true");
        } finally {inst.runOnMainSync(activity::finish);}
    }

}
