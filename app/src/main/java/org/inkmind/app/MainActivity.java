package org.inkmind.app;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.graphics.Bitmap;
import android.graphics.pdf.PdfRenderer;
import android.print.PrintManager;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import android.util.Base64;
import android.webkit.*;
import com.google.mlkit.common.model.DownloadConditions;
import com.google.mlkit.common.model.RemoteModelManager;
import com.google.mlkit.vision.digitalink.recognition.*;
import org.json.*;
import java.io.*;
import java.util.ArrayList;

public class MainActivity extends Activity {
    private WebView web;
    private ValueCallback<Uri[]> chooser;
    private PermissionRequest pendingMic;
    private File pendingFile;
    private boolean exportBusy; // Accessed only from the Activity main thread.
    private final java.util.concurrent.ExecutorService exportExecutor=java.util.concurrent.Executors.newSingleThreadExecutor();
    private SpeechRecognizer speech;
    private final RecognitionGate voiceGate = new RecognitionGate();
    private final android.os.Handler voiceHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private Runnable voiceTimeout;
    private static final long VOICE_TIMEOUT_MS = 45_000;
    private final RecognitionGate recognitionGate = new RecognitionGate();
    // ML Kit callbacks run on the main thread. Retain at most one client.
    private final RecognizerCache<DigitalInkRecognizer> inkCache = new RecognizerCache<>(DigitalInkRecognizer::close);
    private final android.os.Handler inkHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private boolean foreground;
    private final Runnable idleInk = () -> {
        if (recognitionGate.activeToken()==0) clearInkCache();
    };
    private void clearInkCache(){
        inkHandler.removeCallbacks(idleInk);
        try{inkCache.clear();}catch(RuntimeException ignored){}
    }
    private void scheduleInkRelease(){
        inkHandler.removeCallbacks(idleInk);
        if(!foreground)clearInkCache();
        else inkHandler.postDelayed(idleInk,30_000);
    }
    private final java.util.concurrent.ExecutorService pdfExecutor=java.util.concurrent.Executors.newSingleThreadExecutor();
    private final java.util.concurrent.atomic.AtomicBoolean pdfBusy=new java.util.concurrent.atomic.AtomicBoolean(false);
    private static final String HOME="https://inkmind.local/index.html";
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        // Clear abandoned temporary exports from a previous process. The private
        // cache is never used as permanent lecture storage.
        exportExecutor.execute(() -> {
            File[] files=getCacheDir().listFiles((dir,name)->name.startsWith("inkmind-export-")&&name.endsWith(".tmp"));
            if(files!=null)for(File file:files)if(System.currentTimeMillis()-file.lastModified()>24L*60*60*1000)file.delete();
        });
        web=new WebView(this); setContentView(web);
        WebSettings s=web.getSettings(); s.setJavaScriptEnabled(true); s.setDomStorageEnabled(true);
        s.setAllowFileAccess(false); s.setAllowContentAccess(true); s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        web.addJavascriptInterface(new Bridge(),"InkNative");
        web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                if(HOME.equals(r.getUrl().toString()))try{return new WebResourceResponse("text/html","UTF-8",getAssets().open("index.html"));}catch(IOException e){return null;}
                return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return !HOME.equals(r.getUrl().toString());}
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView w,ValueCallback<Uri[]> cb,FileChooserParams p){
                if(chooser!=null)chooser.onReceiveValue(null); chooser=cb;
                try{startActivityForResult(p.createIntent(),101);}catch(Exception e){chooser.onReceiveValue(null);chooser=null;}return true;
            }
            @Override public void onPermissionRequest(PermissionRequest r){runOnUiThread(()->{
                if(!"inkmind.local".equals(r.getOrigin().getHost())){r.deny();return;}
                boolean audio=false;for(String x:r.getResources())if(PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(x))audio=true;
                if(!audio){r.deny();return;}if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED)r.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                else{if(pendingMic!=null)pendingMic.deny();pendingMic=r;requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},103);}
            });}
            @Override public void onPermissionRequestCanceled(PermissionRequest r){if(pendingMic==r)pendingMic=null;}
        });
        web.loadUrl(HOME);
    }
    private void callback(String fn,boolean ok,String text){runOnUiThread(()->{if(!isFinishing()&&!isDestroyed()&&web!=null)web.evaluateJavascript("window."+fn+"("+ok+","+JSONObject.quote(text==null?"":text)+")",null);});}
    private DigitalInkRecognitionModel model(String lang)throws Exception{
        DigitalInkRecognitionModelIdentifier id=DigitalInkRecognitionModelIdentifier.fromLanguageTag(lang);
        if(id==null)throw new IllegalArgumentException("Язык не поддерживается: "+lang);
        return DigitalInkRecognitionModel.builder(id).build();
    }
    private final class Bridge {
        @JavascriptInterface public void download(String lang){changeModel(lang,false);}
        private void changeModel(String lang,boolean delete){
            final long token=recognitionGate.acquire();
            if(token==0){callback("inkModelResult",false,"Движок занят. Дождитесь окончания операции.");return;}
            runOnUiThread(()->{
                if(recognitionGate.activeToken()!=token)return;
                clearInkCache();
                try{
                    DigitalInkRecognitionModel m=model(lang);
                    com.google.android.gms.tasks.Task<Void> task=delete?
                        RemoteModelManager.getInstance().deleteDownloadedModel(m):
                        RemoteModelManager.getInstance().download(m,new DownloadConditions.Builder().build());
                    task.addOnSuccessListener(x->finishModel(token,true,delete?lang+": модель удалена":"Модель готова. Теперь можно распознавать офлайн."))
                        .addOnFailureListener(e->finishModel(token,false,e.getMessage()))
                        .addOnCanceledListener(()->finishModel(token,false,"Операция отменена"));
                }catch(Exception e){finishModel(token,false,e.getMessage());}
            });
        }
        private void finishModel(long token,boolean ok,String message){
            if(recognitionGate.finish(token))callback("inkModelResult",ok,message);
        }
        @JavascriptInterface public void languages(){
            try{java.util.TreeSet<String> tags=new java.util.TreeSet<>();
                for(java.lang.reflect.Field f:DigitalInkRecognitionModelIdentifier.class.getFields()){
                    if(f.getType()!=DigitalInkRecognitionModelIdentifier.class || !java.lang.reflect.Modifier.isStatic(f.getModifiers()))continue;
                    DigitalInkRecognitionModelIdentifier id=(DigitalInkRecognitionModelIdentifier)f.get(null);
                    if(id!=null && id.getLanguageTag()!=null && !id.getLanguageTag().contains("-x-"))tags.add(id.getLanguageTag());
                }
                callback("inkLanguagesResult",true,new JSONArray(tags).toString());
            }catch(Exception e){callback("inkLanguagesResult",false,e.getMessage());}
        }
        @JavascriptInterface public void modelStatus(String lang){try{DigitalInkRecognitionModel m=model(lang);RemoteModelManager.getInstance().isModelDownloaded(m).addOnSuccessListener(ready->callback("inkModelResult",true,lang+": "+(ready?"модель доступна офлайн":"модель не загружена"))).addOnFailureListener(e->callback("inkModelResult",false,e.getMessage()));}catch(Exception e){callback("inkModelResult",false,e.getMessage());}}
        @JavascriptInterface public void deleteModel(String lang){changeModel(lang,true);}
        private void recognitionReply(String id,boolean ok,JSONArray candidates,String error){try{JSONObject obj=new JSONObject();obj.put("id",id);if(candidates!=null)obj.put("candidates",candidates);if(error!=null)obj.put("error",error);callback("inkRecognitionV2Result",ok,obj.toString());}catch(JSONException e){callback("inkRecognitionV2Result",false,"{}");}}
        private void finishRecognition(long token, String id, boolean ok, JSONArray candidates, String error) {
            runOnUiThread(()->{
                if(recognitionGate.activeToken()!=token)return;
                if(!ok)clearInkCache();
                if(recognitionGate.finish(token)){
                    if(ok)scheduleInkRelease();
                    recognitionReply(id,ok,candidates,error);
                }
            });
        }
        @JavascriptInterface public void recognizeV2(String requestId,String lang,String json,String preContext,double width,double height) {
            final long token = recognitionGate.acquire();
            if (token == 0) {
                recognitionReply(requestId, false, null, "Движок занят: предыдущий запрос ещё выполняется.");
                return;
            }
            try {
                if (json == null || json.length() > 12_000_000 || !Double.isFinite(width) || !Double.isFinite(height) || width <= 0 || height <= 0 || width > 1_000_000 || height > 1_000_000)
                    throw new IllegalArgumentException("Некорректный размер или объём рукописи");
                DigitalInkRecognitionModel m = model(lang);
                JSONArray strokes = new JSONArray(json);
                Ink.Builder ink = Ink.builder();
                int count = 0;
                if (strokes.length() > 20_000) throw new IllegalArgumentException("Слишком много штрихов");
                for (int i=0; i<strokes.length(); i++) {
                    JSONArray points=strokes.getJSONObject(i).getJSONArray("points");
                    if (points.length()==0) continue;
                    Ink.Stroke.Builder st=Ink.Stroke.builder();
                    long last=0;
                    for (int j=0; j<points.length(); j++) {
                        if (++count > 100_000) throw new IllegalArgumentException("Слишком много точек: разделите страницу");
                        JSONArray p=points.getJSONArray(j);
                        double x=p.getDouble(0), y=p.getDouble(1);
                        if (!Double.isFinite(x)||!Double.isFinite(y)||Math.abs(x)>1_000_000||Math.abs(y)>1_000_000)
                            throw new IllegalArgumentException("Некорректные координаты пера");
                        last=Math.max(last,p.getLong(2));
                        st.addPoint(Ink.Point.create((float)x,(float)y,last));
                    }
                    ink.addStroke(st.build());
                }
                if (count==0) throw new IllegalArgumentException("Нет рукописных точек");
                Ink input=ink.build();
                String ctx=preContext==null?"":preContext.substring(Math.max(0,preContext.length()-20));
                if (!ctx.isEmpty() && Character.isLowSurrogate(ctx.charAt(0))) ctx=ctx.substring(1);
                RecognitionContext context=RecognitionContext.builder().setPreContext(ctx).setWritingArea(new WritingArea((float)width,(float)height)).build();
                RemoteModelManager.getInstance().isModelDownloaded(m).addOnSuccessListener(ready -> {
                    if (!ready) {
                        finishRecognition(token,requestId,false,null,"Сначала загрузите модель выбранного языка.");
                        return;
                    }
                    if(recognitionGate.activeToken()!=token)return;
                    try {
                        inkHandler.removeCallbacks(idleInk);
                        DigitalInkRecognizer r=inkCache.get(lang,()->DigitalInkRecognition.getClient(DigitalInkRecognizerOptions.builder(m).build()));
                        r.recognize(input,context).addOnSuccessListener(result -> {
                            if(recognitionGate.activeToken()!=token)return;
                            try {
                                JSONArray a=new JSONArray();
                                for(int i=0;i<Math.min(5,result.getCandidates().size());i++)a.put(result.getCandidates().get(i).getText());
                                finishRecognition(token,requestId,true,a,null);
                            }catch(RuntimeException err){finishRecognition(token,requestId,false,null,err.getMessage());}
                        }).addOnFailureListener(err->finishRecognition(token,requestId,false,null,err.getMessage()))
                          .addOnCanceledListener(()->finishRecognition(token,requestId,false,null,"Распознавание отменено движком"));
                    }catch(Exception err){finishRecognition(token,requestId,false,null,err.getMessage());}
                }).addOnFailureListener(e -> {
                                try { r.close(); } finally { finishRecognition(token,requestId,false,null,e.getMessage()); }
                            }).addOnCanceledListener(() -> {
                                try { r.close(); } finally { finishRecognition(token,requestId,false,null,"Распознавание отменено движком"); }
                            });
                        } catch(Exception e) { r.close(); throw e; }
                    } catch(Exception e) { finishRecognition(token,requestId,false,null,e.getMessage()); }
                }).addOnFailureListener(e -> finishRecognition(token,requestId,false,null,e.getMessage()))
                  .addOnCanceledListener(() -> finishRecognition(token,requestId,false,null,"Проверка модели отменена"));
            } catch(Exception e) { finishRecognition(token,requestId,false,null,e.getMessage()); }
        }
        // Render one selected PDF page locally. No upload or external viewer required.
        @JavascriptInterface public void renderPdfPage(String b64,int pageNumber){
            if(b64==null||b64.length()>11_184_812||pageNumber<1){callback("inkPdfResult",false,"PDF: неверный номер страницы или файл больше 8 МБ");return;}
            if(!pdfBusy.compareAndSet(false,true)){callback("inkPdfResult",false,"PDF уже обрабатывается");return;}
            try{pdfExecutor.execute(()->{File temp=null;Bitmap bitmap=null;try{
                temp=File.createTempFile("inkmind-pdf-",".pdf",getCacheDir());
                try(FileOutputStream out=new FileOutputStream(temp)){out.write(Base64.decode(b64,Base64.DEFAULT));}
                try(PdfRenderer renderer=openPdf(temp)){
                    if(pageNumber>renderer.getPageCount())throw new IllegalArgumentException("В PDF "+renderer.getPageCount()+" стр.");
                    try(PdfRenderer.Page pg=renderer.openPage(pageNumber-1)){
                        double scale=Math.min(1600.0/pg.getWidth(),2000.0/pg.getHeight());
                        int w=Math.max(1,(int)Math.round(pg.getWidth()*scale)),h=Math.max(1,(int)Math.round(pg.getHeight()*scale));
                        bitmap=Bitmap.createBitmap(w,h,Bitmap.Config.ARGB_8888);bitmap.eraseColor(android.graphics.Color.WHITE);
                        pg.render(bitmap,null,null,PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY);
                        try(ByteArrayOutputStream out=new ByteArrayOutputStream()){if(!bitmap.compress(Bitmap.CompressFormat.PNG,100,out))throw new IOException("Не удалось сформировать страницу");if(out.size()>8*1024*1024)throw new IOException("Страница превышает лимит 8 МБ");callback("inkPdfResult",true,Base64.encodeToString(out.toByteArray(),Base64.NO_WRAP));}
                    }
                }
            }catch(Exception e){callback("inkPdfResult",false,"PDF: "+e.getMessage());}finally{if(bitmap!=null)bitmap.recycle();if(temp!=null)temp.delete();pdfBusy.set(false);}});}catch(Exception e){pdfBusy.set(false);callback("inkPdfResult",false,e.getMessage());}
        }
        @JavascriptInterface public void dictate(String lang){runOnUiThread(()->startVoice(lang));}
        @JavascriptInterface public void print(){runOnUiThread(()->{try{((PrintManager)getSystemService(PRINT_SERVICE)).print("InkMind",web.createPrintDocumentAdapter("InkMind"),null);}catch(Exception e){callback("inkSaveResult",false,e.getMessage());}});}
        @JavascriptInterface public void saveFile(String name,String b64,String mime) {
            runOnUiThread(() -> prepareExport(name,b64,mime));
        }
    }
    private static PdfRenderer openPdf(File file)throws IOException{
        ParcelFileDescriptor fd=ParcelFileDescriptor.open(file,ParcelFileDescriptor.MODE_READ_ONLY);
        try{return new PdfRenderer(fd);}catch(IOException|RuntimeException e){
            try{fd.close();}catch(IOException closeError){e.addSuppressed(closeError);}
            throw e;
        }
    }
    private void prepareExport(String name,String b64,String mime) {
        if (exportBusy) { callback("inkSaveResult",false,"Другой экспорт уже выполняется"); return; }
        if (b64==null || b64.length()>ExportPayload.MAX_ENCODED) { callback("inkSaveResult",false,"Файл слишком большой для экспорта в этой версии"); return; }
        exportBusy=true;
        try {
            exportExecutor.execute(() -> {
                File temp=null;
                try {
                    temp=File.createTempFile("inkmind-export-",".tmp",getCacheDir());
                    try (OutputStream out=new BufferedOutputStream(new FileOutputStream(temp))) { ExportPayload.decode(b64,out); }
                    final File ready=temp;
                    runOnUiThread(() -> {
                        if (isFinishing() || isDestroyed()) { ready.delete(); return; }
                        try {
                            pendingFile=ready;
                            Intent i=new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                                .setType(mime==null||mime.isEmpty()?"application/octet-stream":mime).putExtra(Intent.EXTRA_TITLE,name);
                            startActivityForResult(i,102);
                        } catch(Exception e) { clearExport(); callback("inkSaveResult",false,e.getMessage()); }
                    });
                } catch(Exception e) {
                    if (temp!=null) temp.delete();
                    runOnUiThread(() -> { exportBusy=false; callback("inkSaveResult",false,e.getMessage()); });
                }
            });
        } catch(Exception e) { exportBusy=false; callback("inkSaveResult",false,e.getMessage()); }
    }
    private void clearExport() {
        if (pendingFile!=null) pendingFile.delete();
        pendingFile=null; exportBusy=false;
    }
    private void finishExport(int result,Intent data) {
        File source=pendingFile;
        pendingFile=null;
        Uri uri=data==null?null:data.getData();
        if (result!=RESULT_OK || uri==null || source==null) {
            if (source!=null) source.delete(); exportBusy=false;
            callback("inkSaveResult",false,"Экспорт отменён."); return;
        }
        try {
            exportExecutor.execute(() -> {
                String failure=null;
                try (InputStream in=new BufferedInputStream(new FileInputStream(source)); OutputStream out=getContentResolver().openOutputStream(uri,"wt")) {
                    if (out==null) throw new IOException("Не удалось открыть файл");
                    byte[] buf=new byte[64*1024]; int n;
                    while ((n=in.read(buf))!=-1) {
                        if (Thread.currentThread().isInterrupted()) throw new IOException("Экспорт прерван");
                        out.write(buf,0,n);
                    }
                } catch(Exception e) { failure="Экспорт не завершён: "+e.getMessage()+". Проверьте файл назначения."; }
                finally { source.delete(); }
                final String message=failure;
                runOnUiThread(() -> { exportBusy=false; callback("inkSaveResult",message==null,message==null?"Файл сохранён.":message); });
            });
        } catch(Exception e) { source.delete(); exportBusy=false; callback("inkSaveResult",false,e.getMessage()); }
    }
    private void startVoice(String lang){
        if (voiceGate.activeToken()!=0) return;
        if(Build.VERSION.SDK_INT<31||!SpeechRecognizer.isOnDeviceRecognitionAvailable(this)){
            callback("inkVoiceResult",false,"Локальная диктовка Android недоступна. Используйте клавиатуру или запись аудио.");return;
        }
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},104);
            callback("inkVoiceResult",false,"Разрешите микрофон и нажмите диктовку снова.");return;
        }
        final long token=voiceGate.acquire();
        if(token==0)return;
        voiceTimeout=()->finishVoice(token,false,"Диктовка: превышено время ожидания. Повторите попытку.");
        voiceHandler.postDelayed(voiceTimeout,VOICE_TIMEOUT_MS);
        try{
            speech=SpeechRecognizer.createOnDeviceSpeechRecognizer(this);
            speech.setRecognitionListener(new RecognitionListener(){
                public void onReadyForSpeech(Bundle p){}public void onBeginningOfSpeech(){}public void onRmsChanged(float p){}public void onBufferReceived(byte[] p){}public void onEndOfSpeech(){}public void onPartialResults(Bundle p){}public void onEvent(int t,Bundle p){}
                public void onError(int e){finishVoice(token,false,"Диктовка: ошибка "+e+". Проверьте локальный языковой пакет.");}
                public void onResults(Bundle b){ArrayList<String> a=b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);finishVoice(token,a!=null&&!a.isEmpty(),a==null||a.isEmpty()?"Нет результата":a.get(0));}
            });
            Intent i=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
                .putExtra(RecognizerIntent.EXTRA_LANGUAGE,lang)
                .putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true);
            speech.startListening(i);
        }catch(Exception e){finishVoice(token,false,e.getMessage());}
    }
    private void releaseVoice(){
        if(voiceTimeout!=null){voiceHandler.removeCallbacks(voiceTimeout);voiceTimeout=null;}
        SpeechRecognizer old=speech;speech=null;
        if(old!=null){
            try{old.cancel();}catch(RuntimeException ignored){}
            try{old.destroy();}catch(RuntimeException ignored){}
        }
    }
    private void finishVoice(long token,boolean ok,String msg){
        if(!voiceGate.finish(token))return; // reject a result from a cancelled or previous recognizer
        releaseVoice();
        callback("inkVoiceResult",ok,msg);
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] g){super.onRequestPermissionsResult(r,p,g);if(r==103&&pendingMic!=null){if(g.length>0&&g[0]==PackageManager.PERMISSION_GRANTED)pendingMic.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});else pendingMic.deny();pendingMic=null;}}
    @Override protected void onActivityResult(int r,int c,Intent d) {
        super.onActivityResult(r,c,d);
        if(r==101&&chooser!=null){chooser.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(c,d));chooser=null;}
        if(r==102)finishExport(c,d);
    }
    @Override protected void onResume(){super.onResume();foreground=true;}
    @Override public void onTrimMemory(int level){super.onTrimMemory(level);if(level>=android.content.ComponentCallbacks2.TRIM_MEMORY_RUNNING_LOW&&recognitionGate.activeToken()==0)clearInkCache();}
    @Override protected void onPause(){foreground=false;if(recognitionGate.activeToken()==0)clearInkCache();long token=voiceGate.activeToken();if(token!=0)finishVoice(token,false,"Диктовка остановлена при сворачивании приложения.");if(web!=null)web.evaluateJavascript("window.inkJournalLock && window.inkJournalLock(); window.inkFlush && window.inkFlush()",null);super.onPause();}
    @Override protected void onDestroy(){recognitionGate.close();clearInkCache();voiceGate.close();releaseVoice();if(chooser!=null)chooser.onReceiveValue(null);if(pendingMic!=null)pendingMic.deny();if(web!=null){web.removeJavascriptInterface("InkNative");web.destroy();web=null;}clearExport();exportExecutor.shutdownNow();pdfExecutor.shutdownNow();super.onDestroy();}
}
