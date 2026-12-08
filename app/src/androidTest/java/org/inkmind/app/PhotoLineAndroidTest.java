package org.inkmind.app;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Context;
import android.content.ContentValues;
import android.content.ContentResolver;
import android.provider.MediaStore;
import android.content.ClipData;
import android.net.Uri;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry;
import androidx.test.runner.lifecycle.Stage;
import androidx.test.platform.app.InstrumentationRegistry;
import org.json.*;
import org.junit.Test;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.text.Normalizer;
import java.util.ArrayList;
import java.util.Collections;
import java.util.Locale;
import java.util.List;
import static org.junit.Assert.*;

public class PhotoLineAndroidTest {
    private static String normalize(String s){
        String value=Normalizer.normalize(s,Normalizer.Form.NFC).toLowerCase(Locale.ROOT);
        StringBuilder out=new StringBuilder();boolean pending=false;
        for(int i=0;i<value.length();){
            int cp=value.codePointAt(i);i+=Character.charCount(cp);
            if(Character.isWhitespace(cp)||Character.isSpaceChar(cp)||cp==0x85){pending=out.length()>0;continue;}
            if(pending){out.append(' ');pending=false;}
            out.appendCodePoint(cp);
        }
        return out.toString();
    }
    private static int distance(String a,String b){
        int[] x=a.codePoints().toArray(),y=b.codePoints().toArray(),v=new int[x.length+1];
        for(int i=0;i<v.length;i++)v[i]=i;
        for(int j=1;j<=y.length;j++){
            int old=v[0];v[0]=j;
            for(int i=1;i<=x.length;i++){int previous=v[i];v[i]=Math.min(Math.min(v[i]+1,v[i-1]+1),old+(x[i-1]==y[j-1]?0:1));old=previous;}
        }
        return v[x.length];
    }
    private static Button findButton(View view,String label){
        if(view instanceof Button&&label.contentEquals(((Button)view).getText()))return (Button)view;
        if(view instanceof ViewGroup){ViewGroup group=(ViewGroup)view;for(int i=0;i<group.getChildCount();i++){Button b=findButton(group.getChildAt(i),label);if(b!=null)return b;}}
        return null;
    }
    private static EditText findEditor(View view){
        if(view instanceof EditText)return (EditText)view;
        if(view instanceof ViewGroup){ViewGroup group=(ViewGroup)view;for(int i=0;i<group.getChildCount();i++){EditText found=findEditor(group.getChildAt(i));if(found!=null)return found;}}
        return null;
    }
    private static Activity resumedPhoto(Instrumentation inst,Activity excluded){
        final Activity[] current=new Activity[1];
        long until=SystemClock.elapsedRealtime()+10000;
        while(SystemClock.elapsedRealtime()<until){
            inst.runOnMainSync(()->{
                for(Activity candidate:ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED)){
                    if(candidate instanceof PhotoLineActivity&&candidate!=excluded){current[0]=candidate;break;}
                }
            });
            if(current[0]!=null)return current[0];
            SystemClock.sleep(50);
        }
        throw new AssertionError("Recreated Photo Lab did not resume");
    }
    @Test public void reviewedDraftSurvivesRecreationAndReopen()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();
        Context context=inst.getTargetContext();
        Intent intent=new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        final String text="Проверенный черновик 😀\nСтрока № 2";
        Activity first=inst.startActivitySync(intent), active=first;
        try{
            inst.runOnMainSync(()->{
                EditText editor=findEditor(first.getWindow().getDecorView());assertNotNull(editor);
                editor.setText(text);
                // Recreate immediately: exercises onPause flush before the debounce.
                first.recreate();
            });
            active=resumedPhoto(inst,first);
            assertEquals(text,PhotoLineActivity.readReviewedDraft(context));
            Activity recreated=active;
            inst.runOnMainSync(()->assertEquals(text,findEditor(recreated.getWindow().getDecorView()).getText().toString()));
            inst.runOnMainSync(recreated::finish);
            inst.waitForIdleSync();
            active=inst.startActivitySync(intent);
            Activity reopened=active;
            inst.runOnMainSync(()->{
                assertEquals(text,findEditor(reopened.getWindow().getDecorView()).getText().toString());
                Button clear=findButton(reopened.getWindow().getDecorView(),"Очистить черновик");
                assertNotNull(clear);assertTrue(clear.performClick());
            });
            inst.waitForIdleSync();
            // The dialog has its own window; use the actual focused dialog button via UI automation.
            // Back cancels the confirmation; the draft must remain.
            inst.sendKeyDownUpSync(android.view.KeyEvent.KEYCODE_BACK);
            inst.waitForIdleSync();
            inst.runOnMainSync(()->{
                EditText editor=findEditor(reopened.getWindow().getDecorView());
                assertEquals(text,editor.getText().toString());
                editor.setText("");
            });
            inst.runOnMainSync(reopened::finish);inst.waitForIdleSync();
            active=inst.startActivitySync(intent);
            Activity cleared=active;
            assertEquals("",PhotoLineActivity.readReviewedDraft(context));
            inst.runOnMainSync(()->assertEquals("",findEditor(cleared.getWindow().getDecorView()).getText().toString()));
        }finally{
            Activity last=active;
            inst.runOnMainSync(()->{
                EditText editor=findEditor(last.getWindow().getDecorView());
                if(editor!=null)editor.setText("");
                last.finish();
            });
        }
    }
    @Test public void photoSelectionBoundsAndOrder(){
        Uri first=Uri.parse("content://qa/1"),second=Uri.parse("content://qa/2");
        assertEquals(first,PhotoLineActivity.selectedUris(new Intent().setData(first),false).get(0));
        ClipData clip=ClipData.newRawUri("QA",first);clip.addItem(new ClipData.Item(second));
        Intent multi=new Intent();multi.setClipData(clip);
        List<Uri> ordered=PhotoLineActivity.selectedUris(multi,true);
        assertEquals(2,ordered.size());assertEquals(first,ordered.get(0));assertEquals(second,ordered.get(1));
        try{PhotoLineActivity.selectedUris(multi,false);fail("Multiple model URIs accepted");}catch(IllegalArgumentException expected){}
        clip.addItem(new ClipData.Item(first));
        try{PhotoLineActivity.selectedUris(multi,true);fail("Duplicate URI accepted");}catch(IllegalArgumentException expected){}
        try{PhotoLineActivity.selectedUris(new Intent().setData(Uri.parse("file:///tmp/x")),true);fail("File URI accepted");}catch(IllegalArgumentException expected){}
        ClipData many=ClipData.newRawUri("QA",first);
        for(int i=2;i<=8;i++)many.addItem(new ClipData.Item(Uri.parse("content://qa/"+i)));
        Intent manyIntent=new Intent();manyIntent.setClipData(many);
        assertEquals(8,PhotoLineActivity.selectedUris(manyIntent,true).size());
        many.addItem(new ClipData.Item(Uri.parse("content://qa/9")));
        try{PhotoLineActivity.selectedUris(manyIntent,true);fail("Oversized selection accepted");}catch(IllegalArgumentException expected){}
    }
    private static Uri mediaFixture(Context context,File file)throws IOException{
        ContentValues values=new ContentValues();
        values.put(MediaStore.Images.Media.DISPLAY_NAME,"inkmind-photo-qa-"+System.nanoTime()+".png");
        values.put(MediaStore.Images.Media.MIME_TYPE,"image/png");
        values.put(MediaStore.Images.Media.IS_PENDING,1);
        Uri uri=context.getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,values);
        if(uri==null)throw new IOException("MediaStore insert failed");
        try{
            try(InputStream in=new FileInputStream(file);OutputStream out=context.getContentResolver().openOutputStream(uri)){
                if(out==null)throw new IOException("MediaStore write failed");
                byte[] buffer=new byte[8192];int n;while((n=in.read(buffer))!=-1)out.write(buffer,0,n);
            }
            ContentValues ready=new ContentValues();ready.put(MediaStore.Images.Media.IS_PENDING,0);
            if(context.getContentResolver().update(uri,ready,null,null)!=1)throw new IOException("MediaStore publish failed");
            return uri;
        }catch(IOException|RuntimeException e){context.getContentResolver().delete(uri,null,null);throw e;}
    }
    private static void waitReady(Instrumentation inst,Activity activity)throws Exception{
        long end=SystemClock.elapsedRealtime()+30000;
        while(SystemClock.elapsedRealtime()<end){
            boolean[] ready={false};
            inst.runOnMainSync(()->{EditText editor=findEditor(activity.getWindow().getDecorView());ready[0]=editor!=null&&editor.isEnabled();});
            if(ready[0])return;
            SystemClock.sleep(50);
        }
        fail("Photo Lab never returned to ready state");
    }
    @Test public void realContentUriRecognitionAndCancellation()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();Context context=inst.getTargetContext();
        File dir=new File(context.getFilesDir(),"photo-smoke");
        JSONArray rows=new JSONArray(new String(Files.readAllBytes(new File(dir,"manifest.json").toPath()),StandardCharsets.UTF_8));
        Uri first=null,second=null;Activity activity=null;
        try{
            first=mediaFixture(context,new File(dir,rows.getJSONObject(0).getString("file")));
            second=mediaFixture(context,new File(dir,rows.getJSONObject(1).getString("file")));
            ClipData clip=ClipData.newRawUri("QA",first);clip.addItem(new ClipData.Item(second));
            Intent picked=new Intent();picked.setClipData(clip);
            activity=inst.startActivitySync(new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            PhotoLineActivity screen=(PhotoLineActivity)activity;
            inst.runOnMainSync(()->{
                EditText editor=findEditor(screen.getWindow().getDecorView());editor.setText("");
                // Real provider URI, delivered through the Activity result callback; not DocumentsUI.
                screen.onActivityResult(402,Activity.RESULT_OK,picked);
                Button stop=findButton(screen.getWindow().getDecorView(),"Остановить распознавание");
                assertNotNull(stop);assertTrue(stop.isEnabled());assertTrue(stop.performClick());
                assertFalse(editor.isEnabled());
            });
            waitReady(inst,screen);
            inst.runOnMainSync(()->assertEquals("",findEditor(screen.getWindow().getDecorView()).getText().toString()));
            inst.runOnMainSync(()->screen.onActivityResult(402,Activity.RESULT_OK,picked));
            waitReady(inst,screen);
            String expected=normalize(rows.getJSONObject(0).getString("python")+" "+rows.getJSONObject(1).getString("python"));
            inst.runOnMainSync(()->{
                String actual=findEditor(screen.getWindow().getDecorView()).getText().toString();
                assertTrue("Expected two recognized lines",actual.contains("\n"));
                assertEquals(expected,normalize(actual));
            });
        }finally{
            if(activity!=null){Activity close=activity;inst.runOnMainSync(()->{EditText editor=findEditor(close.getWindow().getDecorView());if(editor!=null)editor.setText("");close.finish();});inst.waitForIdleSync();}
            if(first!=null)context.getContentResolver().delete(first,null,null);
            if(second!=null)context.getContentResolver().delete(second,null,null);
        }
    }
    private static String js(Instrumentation inst,android.webkit.WebView view,String script)throws Exception{
        java.util.concurrent.CountDownLatch done=new java.util.concurrent.CountDownLatch(1);
        java.util.concurrent.atomic.AtomicReference<String> value=new java.util.concurrent.atomic.AtomicReference<>();
        inst.runOnMainSync(()->view.evaluateJavascript(script,v->{value.set(v);done.countDown();}));
        assertTrue("WebView callback timeout",done.await(10,java.util.concurrent.TimeUnit.SECONDS));
        return value.get();
    }
    @Test public void previousVersionDraftRemainsReadable()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();Context context=inst.getTargetContext();
        Activity photo=inst.startActivitySync(new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try{
            inst.runOnMainSync(()->{
                assertEquals("org.inkmind.app.PhotoLineActivity",photo.getLocalClassName());
                assertEquals(photo.getLocalClassName(),PhotoLineActivity.draftPreferencesName(context));
                assertTrue(photo.getPreferences(Context.MODE_PRIVATE).edit().putString("photo-reviewed-draft-v1","Старый черновик 😀").commit());
            });
            assertEquals("Старый черновик 😀",PhotoLineActivity.readReviewedDraft(context));
        }finally{
            inst.runOnMainSync(()->{
                photo.getPreferences(Context.MODE_PRIVATE).edit().remove("photo-reviewed-draft-v1").commit();
                photo.finish();
            });inst.waitForIdleSync();
        }
    }
    @Test public void nativeDraftBridgeImportsIntoActualEditor()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();Context context=inst.getTargetContext();
        String draft="Проверено 😀\n\";window.qaUnexpected=true;//";
        Activity photo=inst.startActivitySync(new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        inst.runOnMainSync(()->{EditText editor=findEditor(photo.getWindow().getDecorView());assertNotNull(editor);editor.setText(draft);photo.finish();});
        inst.waitForIdleSync();
        assertEquals(draft,PhotoLineActivity.readReviewedDraft(context));
        Activity main=inst.startActivitySync(new Intent(context,MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try{
            java.util.concurrent.atomic.AtomicReference<android.webkit.WebView> view=new java.util.concurrent.atomic.AtomicReference<>();
            inst.runOnMainSync(()->{ViewGroup root=main.findViewById(android.R.id.content);view.set((android.webkit.WebView)root.getChildAt(0));});
            android.webkit.WebView web=view.get();assertNotNull(web);
            long end=SystemClock.elapsedRealtime()+30000;
            while(!"true".equals(js(inst,web,"Boolean(typeof state!=='undefined'&&state&&typeof importPhotoReport==='function'&&typeof window.InkNative?.readPhotoDraft==='function'&&document.readyState==='complete')"))){
                assertTrue("Editor not ready",SystemClock.elapsedRealtime()<end);Thread.sleep(100);
            }
            assertEquals(draft,new JSONTokener(js(inst,web,"window.InkNative.readPhotoDraft()")).nextValue());
            String setup="(()=>{const f=state.folders[0];if(!f)return false;const n=note(f.id,'Photo draft QA');state.notes.push(n);ni=n.id;fi=f.id;pi=0;curPage().text='Исходный текст';render();window.qaInk=JSON.stringify(curPage().strokes);importPhotoReport();const b=[...document.querySelectorAll('#modalContent button')].find(x=>x.textContent==='Взять черновик Photo Lab');if(!b)return false;b.click();return document.querySelector('#modalContent textarea').value==="+JSONObject.quote(draft)+"})()";
            assertEquals("true",js(inst,web,setup));
            assertEquals("true",js(inst,web,"(()=>{document.getElementById('modalOk').click();return curPage().text==="+JSONObject.quote("Исходный текст\n\n"+draft)+"&&JSON.stringify(curPage().strokes)===window.qaInk&&!window.qaUnexpected})()"));
            assertEquals(draft,PhotoLineActivity.readReviewedDraft(context));
        }finally{
            inst.runOnMainSync(main::finish);inst.waitForIdleSync();
            context.getSharedPreferences(PhotoLineActivity.draftPreferencesName(context),Context.MODE_PRIVATE).edit().remove("photo-reviewed-draft-v1").commit();
        }
    }
    @Test public void cancelledModelImportKeepsExistingModelAndDraft()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();Context context=inst.getTargetContext();
        File model=new File(context.getFilesDir(),"photo-medium-v1.onnx");
        assertTrue(PhotoModelStore.valid(model,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA));
        File dir=new File(context.getFilesDir(),"photo-smoke");
        JSONArray rows=new JSONArray(new String(Files.readAllBytes(new File(dir,"manifest.json").toPath()),StandardCharsets.UTF_8));
        Uri uri=mediaFixture(context,new File(dir,rows.getJSONObject(0).getString("file")));
        Activity activity=null;
        try{
            activity=inst.startActivitySync(new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            PhotoLineActivity screen=(PhotoLineActivity)activity;
            inst.runOnMainSync(()->{
                EditText editor=findEditor(screen.getWindow().getDecorView());editor.setText("Сохранить черновик");
                screen.onActivityResult(401,Activity.RESULT_OK,new Intent().setData(uri));
                Button cancel=findButton(screen.getWindow().getDecorView(),"Отменить импорт модели");
                assertNotNull(cancel);assertTrue(cancel.isEnabled());assertTrue(cancel.performClick());
                assertFalse(editor.isEnabled());
            });
            waitReady(inst,screen);
            inst.runOnMainSync(()->assertEquals("Сохранить черновик",findEditor(screen.getWindow().getDecorView()).getText().toString()));
            assertTrue(PhotoModelStore.valid(model,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA));
        }finally{
            if(activity!=null){Activity close=activity;inst.runOnMainSync(()->{EditText editor=findEditor(close.getWindow().getDecorView());if(editor!=null)editor.setText("");close.finish();});inst.waitForIdleSync();}
            context.getContentResolver().delete(uri,null,null);
        }
    }
    @Test public void portableDraftBackupUsesRealProviderAndRejectsBadUtf8()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();Context context=inst.getTargetContext();
        ContentResolver resolver=context.getContentResolver();
        ContentValues values=new ContentValues();
        values.put(MediaStore.Downloads.DISPLAY_NAME,"inkmind-draft-qa-"+System.nanoTime()+".txt");
        values.put(MediaStore.Downloads.MIME_TYPE,"text/plain");
        Uri uri=resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI,values);assertNotNull(uri);
        Activity activity=null;
        String original="  Проверено 😀\nстрока 2  ";
        try{
            activity=inst.startActivitySync(new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            PhotoLineActivity screen=(PhotoLineActivity)activity;
            inst.runOnMainSync(()->{
                EditText editor=findEditor(screen.getWindow().getDecorView());editor.setText(original);
                screen.onActivityResult(403,Activity.RESULT_OK,new Intent().setData(uri));
                assertFalse(editor.isEnabled());
            });
            waitReady(inst,screen);
            try(InputStream in=resolver.openInputStream(uri)){assertEquals(original,PhotoDraftBackup.read(in));}
            inst.runOnMainSync(()->{
                findEditor(screen.getWindow().getDecorView()).setText("Другой черновик");
                screen.onActivityResult(404,Activity.RESULT_OK,new Intent().setData(uri));
            });
            waitReady(inst,screen);
            inst.runOnMainSync(()->assertEquals(original,findEditor(screen.getWindow().getDecorView()).getText().toString()));
            try(OutputStream out=resolver.openOutputStream(uri,"wt")){assertNotNull(out);out.write(new byte[]{(byte)0xc3,0x28});}
            inst.runOnMainSync(()->screen.onActivityResult(404,Activity.RESULT_OK,new Intent().setData(uri)));
            waitReady(inst,screen);
            inst.runOnMainSync(()->assertEquals(original,findEditor(screen.getWindow().getDecorView()).getText().toString()));
            assertEquals(original,PhotoLineActivity.readReviewedDraft(context));
        }finally{
            if(activity!=null){Activity close=activity;inst.runOnMainSync(()->{EditText editor=findEditor(close.getWindow().getDecorView());if(editor!=null)editor.setText("");close.finish();});inst.waitForIdleSync();}
            resolver.delete(uri,null,null);
        }
    }
    @Test public void jpegExifRotationsAndMirrorsDecodeCorrectly()throws Exception{
        Context context=InstrumentationRegistry.getInstrumentation().getTargetContext();
        int[][] corners={{1,2,3,4},{2,1,4,3},{4,3,2,1},{3,4,1,2},{1,3,2,4},{3,1,4,2},{4,2,3,1},{2,4,1,3}};
        for(int o=1;o<=8;o++){
            int w=o>=5?80:240,h=o>=5?240:80;
            File file=File.createTempFile("photo-exif-",".jpg",context.getCacheDir());
            Bitmap raw=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);
            try{
                int[] pixels=new int[w*h];
                for(int y=0;y<h;y++)for(int x=0;x<w;x++){
                    int gray=32+64*((x>=w/2?1:0)+(y>=h/2?2:0));
                    pixels[y*w+x]=android.graphics.Color.rgb(gray,gray,gray);
                }
                raw.setPixels(pixels,0,w,0,0,w,h);
                try(OutputStream out=new FileOutputStream(file)){assertTrue(raw.compress(Bitmap.CompressFormat.JPEG,95,out));}
                android.media.ExifInterface exif=new android.media.ExifInterface(file.getAbsolutePath());
                exif.setAttribute(android.media.ExifInterface.TAG_ORIENTATION,Integer.toString(o));exif.saveAttributes();
                Bitmap decoded=PhotoLineActivity.decodeLineFile(file);
                try{
                    assertEquals(240,decoded.getWidth());assertEquals(80,decoded.getHeight());
                    int[] actual={decoded.getPixel(10,10),decoded.getPixel(230,10),decoded.getPixel(10,70),decoded.getPixel(230,70)};
                    for(int i=0;i<4;i++)assertTrue("EXIF "+o+" corner "+i,Math.abs(android.graphics.Color.red(actual[i])-(32+64*(corners[o-1][i]-1)))<=12);
                }finally{decoded.recycle();}
            }finally{raw.recycle();file.delete();}
        }
    }
    @Test public void actualOfflineRecognitionAndNativeScreen()throws Exception{
        Instrumentation inst=InstrumentationRegistry.getInstrumentation();
        Context context=inst.getTargetContext();
        File dir=new File(context.getFilesDir(),"photo-smoke");
        File model=new File(context.getFilesDir(),"photo-medium-v1.onnx");
        assertTrue("Pinned model missing",PhotoModelStore.valid(model,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA));
        // Exercise the real Android filesystem and atomic install path.
        File installed=new File(dir,"verified-import.onnx");
        try{
            try(InputStream in=new FileInputStream(model)){
                PhotoModelStore.install(in,installed,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA);
            }
            assertTrue(PhotoModelStore.valid(installed,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA));
            try{
                PhotoModelStore.install(new ByteArrayInputStream(new byte[64]),installed,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA);
                fail("Truncated model accepted on Android");
            }catch(IOException expected){}
            assertTrue(PhotoModelStore.valid(installed,PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA));
        }finally{installed.delete();}
        assertEquals("org.inkmind.app.photoexperimental",context.getPackageName());

        // Open the actual opt-in screen and verify available controls in Android.
        Activity activity=inst.startActivitySync(new Intent(context,PhotoLineActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        try{
            inst.runOnMainSync(()->{
                Button pick=findButton(activity.getWindow().getDecorView(),"Выбрать 1–8 изображений строк");
                assertNotNull(pick);assertTrue(pick.isEnabled());
                assertNotNull(findButton(activity.getWindow().getDecorView(),"Копировать проверенный текст"));
            });
        }finally{inst.runOnMainSync(activity::finish);}
        JSONArray rows=new JSONArray(new String(Files.readAllBytes(new File(dir,"manifest.json").toPath()),StandardCharsets.UTF_8));
        assertEquals(24,rows.length());
        assertEquals("ё тест мир",normalize("  Ё\u00a0ТЕСТ\u0085МИР\n"));
        int nativeExact=0,pythonExact=0,nativeErrors=0,pythonErrors=0,referenceChars=0,agreement=0,empty=0,improved=0,regressed=0;
        ArrayList<Long> timings=new ArrayList<>();
        ArrayList<String> coldOutputs=new ArrayList<>();
        long peakPss=0;
        for(int i=0;i<rows.length();i++){
            JSONObject row=rows.getJSONObject(i);
            String filename=row.getString("file");
            assertTrue(filename.matches("[0-9]{2}\\.png"));
            Bitmap bitmap=BitmapFactory.decodeFile(new File(dir,filename).getAbsolutePath());
            assertNotNull(bitmap);
            String result;
            long start=SystemClock.elapsedRealtime();
            try{result=normalize(PhotoLineEngine.recognize(model,bitmap));}finally{bitmap.recycle();}
            timings.add(SystemClock.elapsedRealtime()-start);coldOutputs.add(result);
            android.os.Debug.MemoryInfo memory=new android.os.Debug.MemoryInfo();android.os.Debug.getMemoryInfo(memory);
            peakPss=Math.max(peakPss,memory.getTotalPss());
            String reference=normalize(row.getString("reference")),python=normalize(row.getString("python"));
            int a=distance(reference,result),b=distance(reference,python);
            referenceChars+=reference.codePointCount(0,reference.length());nativeErrors+=a;pythonErrors+=b;
            if(a==0)nativeExact++;if(b==0)pythonExact++;
            if(result.equals(python))agreement++;if(result.isEmpty())empty++;
            if(a<b)improved++;if(a>b)regressed++;
        }
        // Same 24 crops, three bounded batches. Includes session open/verification
        // and decode time; cold baseline above includes inference but not decode.
        ArrayList<Long> batchTimes=new ArrayList<>();
        long coldTotal=0,batchTotal=0,batchPss=0;
        for(long time:timings)coldTotal+=time;
        for(int startIndex=0;startIndex<rows.length();startIndex+=8){
            final int base=startIndex;final int[] completed={0};
            long started=SystemClock.elapsedRealtime();
            List<String> batch=PhotoLineEngine.recognizeBatch(model,8,index->{
                String filename=rows.getJSONObject(base+index).getString("file");
                assertTrue(filename.matches("[0-9]{2}\\.png"));
                return BitmapFactory.decodeFile(new File(dir,filename).getAbsolutePath());
            },done->{assertEquals(completed[0]+1,done);completed[0]=done;});
            long elapsed=SystemClock.elapsedRealtime()-started;
            batchTimes.add(elapsed);batchTotal+=elapsed;
            assertEquals(8,completed[0]);assertEquals(8,batch.size());
            for(int i=0;i<batch.size();i++)assertTrue("Batch output differs at crop "+(base+i),normalize(batch.get(i)).equals(coldOutputs.get(base+i)));
            android.os.Debug.MemoryInfo memory=new android.os.Debug.MemoryInfo();android.os.Debug.getMemoryInfo(memory);
            batchPss=Math.max(batchPss,memory.getTotalPss());
        }
        try{PhotoLineEngine.recognizeBatch(model,9,i->null,null);fail("Oversized batch accepted");}catch(IllegalArgumentException expected){}
        try{PhotoLineEngine.recognizeBatch(model,2,i->{
            if(i==1)return null;
            return BitmapFactory.decodeFile(new File(dir,rows.getJSONObject(0).getString("file")).getAbsolutePath());
        },null);fail("Missing second crop accepted");}catch(IOException expected){}
        assertTrue("All mobile predictions empty",empty<rows.length());
        assertTrue(referenceChars>0);
        ArrayList<Long> sorted=new ArrayList<>(timings);Collections.sort(sorted);
        JSONObject report=new JSONObject();
        report.put("samples",rows.length());report.put("android_exact",nativeExact);report.put("python_exact",pythonExact);
        report.put("android_character_errors",nativeErrors);report.put("python_character_errors",pythonErrors);report.put("reference_characters",referenceChars);
        report.put("android_cer",(double)nativeErrors/referenceChars);report.put("python_cer",(double)pythonErrors/referenceChars);
        report.put("agreement",agreement);report.put("android_empty",empty);report.put("android_improved",improved);report.put("android_regressed",regressed);
        report.put("p50_ms",(sorted.get(11)+sorted.get(12))/2.0);report.put("p95_ms",sorted.get(22));
        report.put("post_inference_max_sampled_pss_kib",peakPss);
        report.put("latencies_ms",new JSONArray(timings));
        report.put("batch_latency_ms",new JSONArray(batchTimes));report.put("batch_total_ms",batchTotal);report.put("cold_total_ms",coldTotal);
        report.put("batch_average_ms_per_crop",batchTotal/24.0);report.put("cold_average_ms_per_crop",coldTotal/24.0);
        report.put("batch_output_agreement",24);report.put("batch_post_sampled_pss_kib",batchPss);
        report.put("scope","Android emulator, cold per-crop model hash and session creation included; batch includes image decode and one model verification/session per 8 crops; PSS sampled after inference, not peak memory; not physical device");
        File output=new File(dir,"aggregate.json");
        Files.write(output.toPath(),report.toString().getBytes(StandardCharsets.UTF_8));
        android.util.Log.i("InkMindPhotoQA",report.toString());
    }
}
