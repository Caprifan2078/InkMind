package org.inkmind.app;

import android.app.Instrumentation;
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
        long deadline=SystemClock.elapsedRealtime()+60_000;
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
}
