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
    @Test public void testRecognition() throws Exception { testLanguage("ru","russian"); }
    @Test public void testEnglishRecognition() throws Exception { testLanguage("en","english"); }
    private void testLanguage(String language,String prefix) throws Exception {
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
                    Ink.Builder ink=Ink.builder();
                    JSONArray strokes=row.getJSONArray("strokes");
                    for(int i=0;i<strokes.length();i++){
                        JSONArray points=strokes.getJSONArray(i);
                        Ink.Stroke.Builder st=Ink.Stroke.builder();
                        for(int j=0;j<points.length();j++){
                            JSONArray p=points.getJSONArray(j);
                            st.addPoint(Ink.Point.create((float)p.getDouble(0),(float)p.getDouble(1),p.getLong(2)));
                        }
                        ink.addStroke(st.build());
                    }
                    JSONObject result=new JSONObject().put("id",row.getString("id")).put("language",language);
                    long start=android.os.SystemClock.elapsedRealtime();
                    try {
                        RecognitionContext context=RecognitionContext.builder().setPreContext(row.optString("pre_context","")).setWritingArea(new WritingArea((float)row.getDouble("width"),(float)row.getDouble("height"))).build();
                        var recognized=Tasks.await(recognizer.recognize(ink.build(),context),60,TimeUnit.SECONDS);
                        result.put("prediction",recognized.getCandidates().isEmpty()?"":recognized.getCandidates().get(0).getText());
                    } catch(Exception e) {
                        result.put("error",e.getClass().getSimpleName()+": "+e.getMessage());
                    }
                    result.put("ms",android.os.SystemClock.elapsedRealtime()-start);
                    out.write(result.toString());out.newLine();out.flush();count++;
                }
                assertTrue("Empty corpus",count>0);
            }
        }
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

}
