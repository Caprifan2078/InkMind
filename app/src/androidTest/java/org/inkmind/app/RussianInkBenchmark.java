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
    @Test public void testRecognition() throws Exception {
        File dir = InstrumentationRegistry.getInstrumentation().getTargetContext().getFilesDir();
        File corpus = new File(dir,"russian-ink.jsonl");
        File output = new File(dir,"russian-ink-results.jsonl");
        DigitalInkRecognitionModelIdentifier id = DigitalInkRecognitionModelIdentifier.fromLanguageTag("ru");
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
                JSONObject perf=new JSONObject().put("scope","synthetic stroke; warm recognizer; not accuracy")
                    .put("requests",samples.length).put("cold_ms",coldMs)
                    .put("warm_p50_ms",samples[19]).put("warm_p95_ms",samples[37])
                    .put("warm_max_ms",samples[39]).put("process_cpu_ms",android.os.Process.getElapsedCpuTime()-cpuStart)
                    .put("pss_before_kib",before.getTotalPss()).put("pss_after_kib",after.getTotalPss());
                try (Writer out=new OutputStreamWriter(new FileOutputStream(new File(dir,"russian-ink-performance.json")),StandardCharsets.UTF_8)){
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
                    JSONObject result=new JSONObject().put("id",row.getString("id"));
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
}
