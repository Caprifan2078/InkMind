package org.inkmind.app;

import android.app.Instrumentation;
import java.io.File;
import android.content.Intent;
import android.os.SystemClock;
import android.view.ViewGroup;
import android.webkit.WebView;
import androidx.test.platform.app.InstrumentationRegistry;
import org.junit.Test;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import static org.junit.Assert.*;

/** Real Android WebView and IndexedDB, not a JS mock. Run the two phases in
 * separate instrumentation processes on an isolated emulator. */
public final class StorageSmokeTest {
    private static final String FIXTURE="InkMind QA 0.26.1: Русский текст — English text 123.";
    private final Instrumentation inst=InstrumentationRegistry.getInstrumentation();

    private MainActivity launch(){
        Intent intent=new Intent(inst.getTargetContext(),MainActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        MainActivity activity=(MainActivity)inst.startActivitySync(intent);
        inst.waitForIdleSync();
        return activity;
    }
    private String evaluate(MainActivity activity,String script)throws Exception{
        AtomicReference<String> result=new AtomicReference<>();
        CountDownLatch done=new CountDownLatch(1);
        inst.runOnMainSync(()->{
            WebView web=(WebView)((ViewGroup)activity.findViewById(android.R.id.content)).getChildAt(0);
            web.evaluateJavascript(script,value->{result.set(value);done.countDown();});
        });
        assertTrue("WebView JS callback timed out",done.await(15,TimeUnit.SECONDS));
        return result.get();
    }
    private void await(MainActivity activity,String js)throws Exception{
        await(activity,js,60_000);
    }
    private void await(MainActivity activity,String js,long timeout)throws Exception{
        long deadline=SystemClock.elapsedRealtime()+timeout;
        String last="";
        do{
            last=evaluate(activity,js);
            if("true".equals(last))return;
            SystemClock.sleep(250);
        }while(SystemClock.elapsedRealtime()<deadline);
        fail("WebView condition failed: "+js+"; last="+last);
    }
    private void ready(MainActivity activity)throws Exception{
        await(activity,"typeof current==='function' && typeof curPage==='function' && !!current() && !!curPage() && typeof window.inkFlush==='function' && document.getElementById('saveState').textContent.includes('Сохранено')");
    }
    @Test public void writeFixture()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            assertEquals("true",evaluate(activity,"window.isSecureContext && !!window.crypto.subtle && !!window.indexedDB && !!window.InkNative"));
            assertEquals("true",evaluate(activity,"(()=>{let t=document.getElementById('transcript');t.value='"+FIXTURE+"';t.dispatchEvent(new Event('input',{bubbles:true}));window.inkFlush();return curPage().text===t.value})()"));
            await(activity,"document.getElementById('saveState').textContent.includes('Сохранено')");
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void readFixture()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            assertEquals("true",evaluate(activity,"curPage().text==='"+FIXTURE+"' && document.getElementById('transcript').value===curPage().text"));
            // Exercise the actual Java bridge with malformed input; verify it
            // replies with the request ID instead of freezing the editor.
            evaluate(activity,"window.__qaInk=null;window.inkRecognitionV2Result=(ok,msg)=>{window.__qaInk={ok,msg:JSON.parse(msg)}};InkNative.recognizeV2('bad-test','ru','[]','',0,100);true");
            await(activity,"!!window.__qaInk && window.__qaInk.ok===false && window.__qaInk.msg.id==='bad-test'");
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void prepareModels()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            for(String lang:new String[]{"ru","en-US"}){
                evaluate(activity,"window.__qaModel=null;window.inkModelResult=(ok,msg)=>{window.__qaModel={ok,msg}};InkNative.download('"+lang+"');true");
                await(activity,"!!window.__qaModel",180_000);
                assertEquals("Model download: "+evaluate(activity,"window.__qaModel.msg"),"true",evaluate(activity,"window.__qaModel.ok===true"));
            }
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void recognizeOffline()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            // Synthetic H/Н geometry tests the actual SDK, not human handwriting accuracy.
            String ink="[{points:[[20,10,0],[20,70,100]]},{points:[[60,10,200],[60,70,300]]},{points:[[20,40,400],[60,40,500]]}]";
            for(String lang:new String[]{"ru","en-US","ru"}){
                for(int i=0;i<3;i++){
                    String id=lang+"-"+i;
                    long start=SystemClock.elapsedRealtime();
                    evaluate(activity,"window.__qaInk=null;window.inkRecognitionV2Result=(ok,msg)=>{window.__qaInk={ok,msg:JSON.parse(msg)}};InkNative.recognizeV2('"+id+"','"+lang+"',JSON.stringify("+ink+"),'',100,100);true");
                    await(activity,"!!window.__qaInk && window.__qaInk.msg.id==='"+id+"'",90_000);
                    assertEquals("SDK: "+evaluate(activity,"JSON.stringify(window.__qaInk)"),"true",evaluate(activity,"window.__qaInk.ok===true && window.__qaInk.msg.candidates.some(s=>typeof s==='string'&&s.trim().length>0)"));
                    android.util.Log.i("InkMindQA","MLKIT "+lang+" attempt="+i+" elapsed_ms="+(SystemClock.elapsedRealtime()-start));
                }
            }
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void exportBridge()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            assertEquals("true",evaluate(activity,"(()=>{let a=InkNative.beginExport(3);if(!a)return false;let busy=InkNative.beginExport(3);InkNative.abortExport(a);let b=InkNative.beginExport(3);let stale=InkNative.appendExport(a,'YWJj');let good=InkNative.appendExport(b,'YWJj');InkNative.abortExport(b);return !busy&&!!b&&!!stale&&!good})()"));
            assertEquals("true",evaluate(activity,"(()=>{let a=InkNative.beginExport(6);let err=InkNative.completeExport(a,'broken.txt','text/plain');let b=InkNative.beginExport(0);InkNative.abortExport(b);return !!err&&!!b})()"));
            // Intercept the system file picker, allowing the real JS -> Java
            // streaming path to complete while testing user cancellation.
            android.content.IntentFilter filter=new android.content.IntentFilter(Intent.ACTION_CREATE_DOCUMENT);
            filter.addCategory(Intent.CATEGORY_OPENABLE);filter.addDataType("application/octet-stream");
            Instrumentation.ActivityMonitor monitor=inst.addMonitor(filter,new Instrumentation.ActivityResult(android.app.Activity.RESULT_CANCELED,null),true);
            try{
                evaluate(activity,"window.__qaExport=null;let originalSave=window.inkSaveResult;window.inkSaveResult=(ok,msg)=>{originalSave(ok,msg);window.__qaExport={ok,msg}};download(new Blob([new Uint8Array(1024*1024+17)],{type:'application/octet-stream'}),'qa.bin');true");
                await(activity,"!!window.__qaExport && window.__qaExport.ok===false && !nativeExportBusy");
                assertTrue("Document picker not reached",monitor.getHits()>0);
                assertEquals("true",evaluate(activity,"(()=>{let id=InkNative.beginExport(0);InkNative.abortExport(id);return !!id})()"));
            }finally{inst.removeMonitor(monitor);}
            File[] files=activity.getCacheDir().listFiles((dir,name)->name.startsWith("inkmind-export-"));
            assertNotNull(files);assertEquals(0,files.length);
        }finally{inst.runOnMainSync(activity::finish);}
    }
    // Identical human input, three paths; the reference never reaches JS or ML Kit.
    @Test public void humanCorpus()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            evaluate(activity,"window.__qaOriginalInk=window.inkRecognitionV2Result;true");
            try(java.io.BufferedReader reader=new java.io.BufferedReader(new java.io.InputStreamReader(
                    inst.getContext().getAssets().open("human-benchmark.jsonl"),java.nio.charset.StandardCharsets.UTF_8))){
                String line;int n=0;
                boolean large="true".equals(androidx.test.platform.app.InstrumentationRegistry.getArguments().getString("large"));
                while((line=reader.readLine())!=null){
                    org.json.JSONObject row=new org.json.JSONObject(line);
                    // Alternate the order to reduce systematic warm-up effects.
                    String[] modes=n%2==0?new String[]{"direct","editor-page","editor-lines","editor-single","editor-smart"}:
                        new String[]{"editor-smart","editor-single","editor-lines","editor-page","direct"};
                    if(large)modes=n%2==0?new String[]{"direct","editor-single","editor-smart"}:new String[]{"editor-smart","editor-single","direct"};
                    for(String mode:modes) benchmarkOne(activity,row,mode);
                    n++;
                }
                assertTrue("No corpus examples",n>0);
                android.util.Log.i("InkMindHuman","COUNT "+n);
            }
        }finally{inst.runOnMainSync(activity::finish);}
    }
    private void benchmarkOne(MainActivity activity,org.json.JSONObject row,String mode)throws Exception{
        String id=row.getString("id"),lang=row.getString("language");
        String payload=row.getJSONArray("strokes").toString();
        String idQ=org.json.JSONObject.quote(id),langQ=org.json.JSONObject.quote(lang);
        long start=SystemClock.elapsedRealtime();
        String q;
        if(mode.equals("direct")){
            q="window.__qaInk=null;window.inkRecognitionV2Result=(ok,msg)=>{window.__qaInk={ok,msg:JSON.parse(msg)}};InkNative.recognizeV2("
                +idQ+","+langQ+","+org.json.JSONObject.quote(payload)+",'',"+row.getDouble("width")+","+row.getDouble("height")+");true";
        }else{
            String segment=mode.equals("editor-page")?"page":mode.equals("editor-single")?"single":mode.equals("editor-smart")?"smart":"lines";
            q="window.inkRecognitionV2Result=window.__qaOriginalInk;window.__qaInk=null;"+
                "(()=>{const sample={id:"+idQ+",language:"+langQ+",width:"+row.getDouble("width")+
                ",strokes:"+payload+".map(s=>({tool:'pen',points:s.points}))};"+
                "batch=CorpusCore.makeBatch(sample,'"+segment+"',segmentInk,done=>{window.__qaInk={ok:true,msg:{id:sample.id,lines:done.items[0].lines.map(l=>({candidates:l.candidates||[]}))}}},()=>{window.__qaInk={ok:false,msg:{id:sample.id,lines:[]}}});"+
                "recognitionButtons(true);nextRecognition();return true})()";
        }
        assertEquals("start "+mode,"true",evaluate(activity,q));
        long deadline=start+90_000;
        while(!"true".equals(evaluate(activity,"!!window.__qaInk && window.__qaInk.msg.id==="+idQ))){
            if(SystemClock.elapsedRealtime()>deadline)fail("Human benchmark timeout: "+id+" "+mode);
            SystemClock.sleep(20);
        }
        long elapsed=SystemClock.elapsedRealtime()-start;
        String raw=evaluate(activity,"JSON.stringify(window.__qaInk)");
        org.json.JSONObject response=new org.json.JSONObject(new org.json.JSONArray("["+raw+"]").getString(0));
        org.json.JSONObject msg=response.getJSONObject("msg");
        org.json.JSONArray lines=msg.optJSONArray("lines");
        if(mode.equals("direct")){
            org.json.JSONArray candidates=msg.optJSONArray("candidates");
            lines=new org.json.JSONArray().put(new org.json.JSONObject().put("candidates",candidates==null?new org.json.JSONArray():candidates));
        }
        if(lines==null)lines=new org.json.JSONArray();
        StringBuilder prediction=new StringBuilder();int failures=0;
        for(int i=0;i<lines.length();i++){
            org.json.JSONArray c=lines.getJSONObject(i).optJSONArray("candidates");
            if(i>0)prediction.append('\n');
            if(c==null||c.length()==0||c.optString(0,"").trim().isEmpty())failures++;
            else prediction.append(c.optString(0,""));
        }
        boolean ok=response.optBoolean("ok")&&lines.length()>0&&failures==0;
        String ref=normalizeBenchmark(row.getString("reference")),pred=normalizeBenchmark(prediction.toString());
        String[] rw=ref.isEmpty()?new String[0]:ref.split(" "),pw=pred.isEmpty()?new String[0]:pred.split(" ");
        int chars=charDistance(ref,pred);
        int words=distance(rw,pw);
        org.json.JSONObject report=new org.json.JSONObject();
        report.put("id",id);report.put("language",lang);report.put("writer",row.getString("writer"));
        report.put("source",row.getString("source"));report.put("kind",row.getString("kind"));report.put("mode",mode);report.put("cohort",row.optString("cohort","regression"));report.put("expected_lines",row.optInt("expected_lines",1));
        report.put("ok",ok);report.put("char_errors",chars);report.put("chars",ref.codePointCount(0,ref.length()));
        report.put("word_errors",words);report.put("words",rw.length);report.put("exact",ref.equals(pred));
        report.put("casefold_char_errors",charDistance(ref.toLowerCase(java.util.Locale.ROOT),pred.toLowerCase(java.util.Locale.ROOT)));
        report.put("lines",lines.length());report.put("failed_lines",failures);
        // Oracle only for a single returned line: how often can a person select
        // the correct candidate? Never use the reference for actual selection.
        if(lines.length()==1){
            org.json.JSONArray c=lines.getJSONObject(0).optJSONArray("candidates");
            int best=chars;boolean exact=ref.equals(pred);
            if(c!=null)for(int j=0;j<c.length();j++){
                String candidate=normalizeBenchmark(c.optString(j,""));
                best=Math.min(best,charDistance(ref,candidate));exact|=ref.equals(candidate);
            }
            report.put("oracle_char_errors",best);report.put("oracle_exact",exact);
        }
        report.put("ms",elapsed);
        android.util.Log.i("InkMindHuman","RESULT "+report.toString());
    }
    private static int charDistance(String a,String b){
        return distance(a.codePoints().boxed().toArray(Integer[]::new),b.codePoints().boxed().toArray(Integer[]::new));
    }
    private static String normalizeBenchmark(String text){
        return java.text.Normalizer.normalize(text,java.text.Normalizer.Form.NFC).replaceAll("[\\s\\p{Z}]+"," ").trim();
    }
    private static int distance(Object[] a,Object[] b){
        int[] prev=new int[b.length+1],next=new int[b.length+1];
        for(int j=0;j<=b.length;j++)prev[j]=j;
        for(int i=1;i<=a.length;i++){
            next[0]=i;
            for(int j=1;j<=b.length;j++)next[j]=Math.min(Math.min(next[j-1]+1,prev[j]+1),prev[j-1]+(a[i-1].equals(b[j-1])?0:1));
            int[] tmp=prev;prev=next;next=tmp;
        }return prev[b.length];
    }
    @Test public void recognitionReview()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            String fixture="window.__qaReview=(failed)=>{let p=curPage();let s={tool:'pen',points:[[100,100,0],[120,130,10],[160,90,20]]};showReview({note:current().id,lang:'ru',correct:false,items:[{id:p.id,number:1,pageRef:p,oldText:p.text,lines:[{strokes:[s],candidates:failed?[]:['превет','привет'],error:failed?'Нет результата':null}]}]});return true};window.__qaBefore=curPage().text;window.__qaReview(false)";
            assertEquals("true",evaluate(activity,fixture));
            assertEquals("true",evaluate(activity,"document.querySelector('.review-line button').click();(()=>{let c=document.querySelector('.review-ink');let p=c.getContext('2d').getImageData(0,0,c.width,c.height).data;return c.width>32&&c.width<=1000&&c.height<=240&&p.some((v,i)=>i%4===0&&v<100)})()"));
            assertEquals("true",evaluate(activity,"(()=>{let s=document.querySelector('.reviewcard select');s.value='1';s.dispatchEvent(new Event('change'));return document.querySelector('.reviewcard textarea').value==='привет'&&curPage().text===window.__qaBefore})()"));
            assertEquals("true",evaluate(activity,"$('cancelModal').click();curPage().text===window.__qaBefore"));
            assertEquals("true",evaluate(activity,"window.__qaReview(true);document.querySelector('.reviewcard textarea').value===''"));
            assertEquals("true",evaluate(activity,"document.querySelector('.review-line button').click();!!document.querySelector('.review-ink')"));
            assertEquals("true",evaluate(activity,"$('modalOk').click();$('modal').open&&curPage().text===window.__qaBefore"));
            assertEquals("true",evaluate(activity,"document.querySelector('.reviewcard textarea').value='исправлено вручную';document.querySelector('.reviewcard textarea').dispatchEvent(new Event('input'));$('modalOk').click();curPage().text.endsWith('исправлено вручную')&&curPage().recognitionHistory.at(-1).raw===''&&curPage().recognitionHistory.at(-1).failedLines===1"));
            await(activity,"document.getElementById('saveState').textContent.includes('Сохранено')");
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void normalizedSingleLine()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            assertEquals("true",evaluate(activity,"(()=>{let s=[{tool:'pen',points:[[10,20,100,.2],[20,40,120,.7]]},{tool:'pen',points:[[35,15,140,.9],[50,35,180,.1]]}];let original=JSON.stringify(s);let n=normalizeRecognitionLine(s);let moved=s.map(st=>({tool:st.tool,points:st.points.map(p=>[p[0]*2+500,p[1]*2+900,p[2]+5000,p[3]])}));let m=normalizeRecognitionLine(moved);return JSON.stringify(n)===JSON.stringify(m)&&JSON.stringify(s)===original&&n.height===120&&n.strokes[0].points[0][2]===0&&n.strokes[1].points[1][2]===80&&n.strokes[0].points[0][3]===.2&&segmentInk(s,'single',800).length===1})()"));
            assertEquals("true",evaluate(activity,"(()=>{let s=[{tool:'pen',points:[[0,0,0],[3200,0,1]]}];let n=normalizeRecognitionLine(s);return Number.isFinite(n.height)&&n.height>0&&n.width<=1000000})()"));
            assertEquals("true",evaluate(activity,"$('recognitionMode').value='single';$('recognitionMode').dispatchEvent(new Event('change'));render();$('recognitionMode').value==='single'&&current().recognitionMode==='single'"));
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void smartLineSegmentation()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            assertEquals("true",evaluate(activity,"(()=>{let s=(x,y)=>({tool:'pen',points:[[x,y,0],[x+40,y+40,20]]});let a=[s(10,20),s(60,20),s(10,100),s(60,100)];let before=JSON.stringify(a),r=segmentInk(a,'smart',800);return r.length===2&&r.every(x=>x.normalize&&x.strokes.length===2)&&r[0].strokes[0]===a[0]&&JSON.stringify(a)===before})()"));
            assertEquals("true",evaluate(activity,"(()=>{let a=[{tool:'pen',points:[[0,40,0],[100,70,10]]},{tool:'pen',points:[[30,0,20]]}];let r=segmentInk(a,'smart',800);return r.length===1&&r[0].strokes.length===2})()"));
            assertEquals("true",evaluate(activity,"$('recognitionMode').value='smart';$('recognitionMode').dispatchEvent(new Event('change'));render();$('recognitionMode').value==='smart'"));
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void selectedRecognition()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            // The editor is real Android WebView. Stub only the first inference
            // dispatch so this test can inspect the batch before native execution.
            assertEquals("true",evaluate(activity,"(()=>{let p=curPage(),mk=(x,y,tool='pen')=>({tool,color:'#233b30',width:2,points:[[x,y,1,.5],[x+10,y+20,2,.5]]});let a=mk(10,20),b=mk(60,20),c=mk(10,20,'marker');p.strokes=[a,b,c];p.text='Старый конспект';tool='select';inkSelection=makeSelection([a,c],[]);refreshSelection();window.__qaSelected=a;window.__qaOther=b;window.__qaMarker=c;return !$('recognizeSelection').disabled})()"));
            assertEquals("true",evaluate(activity,"(()=>{let real=nextRecognition;try{nextRecognition=()=>{};$('recognizeSelection').click();return !!batch&&batch.items.length===1&&batch.items[0].partial&&batch.items[0].sourceRefs.length===1&&batch.items[0].sourceRefs[0]===window.__qaSelected&&batch.items[0].lines.length===1&&batch.items[0].lines[0].strokes.length===1&&batch.items[0].lines[0].strokes[0]!==window.__qaSelected&&$('recognizeSelection').disabled}finally{nextRecognition=real}})()"));
            assertEquals("true",evaluate(activity,"(()=>{let d=batch;batch=null;recognitionButtons(false);let p=curPage();let item=d.items[0];p.strokes=[window.__qaSelected,window.__qaMarker];if(recognitionSourceChanged(item))return false;p.strokes=[window.__qaOther,window.__qaMarker];if(!recognitionSourceChanged(item))return false;p.strokes=[window.__qaSelected,window.__qaOther,window.__qaMarker];item.lines[0].candidates=['Новая строка'];d.correct=false;showReview(d);return document.querySelector('.reviewcard strong').textContent.includes('выделенный')&&!document.querySelector('#modalContent input[type=checkbox]')})()"));
            assertEquals("true",evaluate(activity,"$('modalOk').click();curPage().text==='Старый конспект\\nНовая строка'&&curPage().strokes.length===3"));
            assertEquals("true",evaluate(activity,"(()=>{tool='select';inkSelection=makeSelection([window.__qaMarker],[]);refreshSelection();return $('recognizeSelection').disabled})()"));
            // Full render during a selection gesture must discard the preview.
            assertEquals("true",evaluate(activity,"(()=>{drawing={id:99,selection:'move',start:[0,0],end:[10,10]};render();return drawing===null&&inkSelection===null})()"));
            await(activity,"document.getElementById('saveState').textContent.includes('Сохранено')");
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void reviewMergeSafety()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            String fixture="(()=>{let p=curPage(),s={tool:'pen',points:[[10,10,0],[30,40,1]]};p.text='Старый текст';showReview({note:current().id,lang:'ru',correct:false,items:[{id:p.id,number:1,pageRef:p,oldText:p.text,lines:[{strokes:[s],candidates:['первая','другая']},{strokes:[s],candidates:['превет','привет']}]}]});return true})()";
            assertEquals("true",evaluate(activity,fixture));
            assertEquals("true",evaluate(activity,"(()=>{let a=document.querySelector('.reviewcard textarea');a.value='ручная правка\\nпревет';a.dispatchEvent(new Event('input'));let s=document.querySelectorAll('.reviewcard select')[1];s.value='1';s.dispatchEvent(new Event('change'));return a.value==='ручная правка\\nпривет'})()"));
            assertEquals("true",evaluate(activity,"(()=>{let s=document.querySelectorAll('.reviewcard select')[0];s.value='1';s.dispatchEvent(new Event('change'));return s.value==='0'&&document.querySelector('.reviewcard textarea').value==='ручная правка\\nпривет'})()"));
            assertEquals("true",evaluate(activity,"$('modalOk').click();curPage().text==='Старый текст\\nручная правка\\nпривет'&&recognitionPreviousText(curPage())==='Старый текст'"));
            assertEquals("true",evaluate(activity,"$('originalRecognition').click();!!document.querySelector('.restore-recognition')"));
            assertEquals("true",evaluate(activity,"(()=>{let old=window.confirm;try{window.confirm=()=>true;document.querySelector('.restore-recognition').click();return curPage().text==='Старый текст'&&curPage().recognitionHistory.at(-1).accepted==='ручная правка\\nпривет'}finally{window.confirm=old}})()"));
            assertEquals("true",evaluate(activity,"curPage().text+=' добавление';$('originalRecognition').click();!document.querySelector('.restore-recognition')"));
            evaluate(activity,"$('cancelModal').click();true");
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void personalDictionaryReview()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            String fixture="window.__qaLearn=()=>{let p=curPage(),s={tool:'pen',points:[[10,10,0],[30,40,1]]};showReview({note:current().id,lang:'ru',correct:false,items:[{id:p.id,number:1,pageRef:p,oldText:p.text,lines:[{strokes:[s],candidates:['инфарматика 2026']}]}]});let a=document.querySelector('.reviewcard textarea');a.value='информатика 2026';a.dispatchEvent(new Event('input'));document.querySelector('.review-learning button').click();return !!document.querySelector('.learn-rule input')};state.dictionary='';window.__qaLearn()";
            assertEquals("true",evaluate(activity,fixture));
            assertEquals("true",evaluate(activity,"$('modalOk').click();state.dictionary===''"));
            assertEquals("true",evaluate(activity,"window.__qaLearn();document.querySelector('.learn-rule input').click();$('modalOk').click();new Map(parseDictionary(state.dictionary)).get('инфарматика')==='информатика'"));
            assertEquals("true",evaluate(activity,"state.dictionary='';window.__qaLearn();document.querySelector('.learn-rule input').click();document.querySelector('.reviewcard textarea').value='информатика 2027';$('modalOk').click();state.dictionary===''"));
            assertEquals("true",evaluate(activity,"window.__qaLearn();document.querySelector('.learn-rule input').click();$('cancelModal').click();state.dictionary===''"));
            assertEquals("true",evaluate(activity,"window.__qaLearn();document.querySelector('.learn-rule input').click();$('modalOk').click();correctText('инфарматика 2026',dictionaryRules('ru',true,false)).text==='информатика 2026'"));
            await(activity,"document.getElementById('saveState').textContent.includes('Сохранено')");
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void personalDictionaryPersisted()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            assertEquals("true",evaluate(activity,"new Map(parseDictionary(state.dictionary)).get('инфарматика')==='информатика'"));
        }finally{inst.runOnMainSync(activity::finish);}
    }
    @Test public void oversizedInkReview()throws Exception{
        MainActivity activity=launch();
        try{
            ready(activity);
            // Real editor pipeline; only the oversized request is deliberately
            // rejected in JS. No native model is needed for this boundary test.
            assertEquals("true",evaluate(activity,"(()=>{let p=curPage(),s={tool:'pen',points:[[10,10,0],[20,20,1]]};let big={tool:'pen',points:Array.from({length:100001},(_,i)=>[i%100,Math.floor(i/100),i])};window.__qaOversized=null;batch={note:current().id,lang:'ru',items:[{id:p.id,number:1,pageRef:p,oldText:p.text,lines:[{strokes:[s],width:800,height:100,candidates:['сохранено']},{strokes:[big],width:800,height:1200}]}],index:0,line:1,total:2,completed:1,started:performance.now(),onDone:d=>window.__qaOversized=d};recognitionButtons(true);nextRecognition();return true})()"));
            await(activity,"!!window.__qaOversized");
            assertEquals("true",evaluate(activity,"(()=>{let d=window.__qaOversized;return !batch&&d.items[0].lines[0].candidates[0]==='сохранено'&&d.items[0].lines[1].candidates.length===0&&d.items[0].lines[1].error.includes('Слишком много точек')&&d.completed===2})()"));
        }finally{inst.runOnMainSync(activity::finish);}
    }
}
