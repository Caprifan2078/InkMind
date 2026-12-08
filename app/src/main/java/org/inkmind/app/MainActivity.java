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
    private boolean voiceBusy;
    private long voiceGeneration;
    private String pendingVoiceLanguage;
    private Runnable voiceTimeout;
    private final RecognitionGate recognitionGate = new RecognitionGate();
    private final RecognitionClientCache<DigitalInkRecognizer> recognitionClients = new RecognitionClientCache<>();
    private final android.os.Handler recognitionHandler = new android.os.Handler(android.os.Looper.getMainLooper());
    private final Runnable expireRecognizer = () -> {
        if (!recognitionGate.isBusy()) recognitionClients.clear();
    };
    private void scheduleRecognizerExpiry() {
        recognitionHandler.removeCallbacks(expireRecognizer);
        recognitionHandler.postDelayed(expireRecognizer, 15000L);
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
                if(HOME.equals(r.getUrl().toString()))try{return new WebResourceResponse("text/html","UTF-8",getAssets().open("index.html"));}catch(IOException e){return new WebResourceResponse("text/plain","UTF-8",404,"Not Found",java.util.Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));}
                return new WebResourceResponse("text/plain","UTF-8",new ByteArrayInputStream(new byte[0]));
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return !HOME.equals(r.getUrl().toString());}
        });
        web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onShowFileChooser(WebView w,ValueCallback<Uri[]> cb,FileChooserParams p){
                if(chooser!=null){cb.onReceiveValue(null);return true;} chooser=cb;
                try{startActivityForResult(p.createIntent(),101);}catch(Exception e){chooser.onReceiveValue(null);chooser=null;}return true;
            }
            @Override public void onPermissionRequest(PermissionRequest r){runOnUiThread(()->{
                if(isFinishing()||isDestroyed()||r.getOrigin()==null||!WebOriginPolicy.microphoneOrigin(r.getOrigin().toString())){r.deny();return;}
                boolean audio=false;for(String x:r.getResources())if(PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(x))audio=true;
                if(!audio){r.deny();return;}if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)==PackageManager.PERMISSION_GRANTED)r.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});
                else{if(pendingMic!=null)pendingMic.deny();pendingMic=r;requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},103);}
            });}
            @Override public void onPermissionRequestCanceled(PermissionRequest r){if(pendingMic==r)pendingMic=null;}
        });
        web.loadUrl(HOME);
    }
    private void callback(String fn,boolean ok,String text){runOnUiThread(()->{if(!isFinishing()&&web!=null)web.evaluateJavascript("window."+fn+"("+ok+","+JSONObject.quote(text==null?"":text)+")",null);});}
    private DigitalInkRecognitionModel model(String lang)throws Exception{
        DigitalInkRecognitionModelIdentifier id=DigitalInkRecognitionModelIdentifier.fromLanguageTag(lang);
        if(id==null)throw new IllegalArgumentException("Язык не поддерживается: "+lang);
        return DigitalInkRecognitionModel.builder(id).build();
    }
    private final class Bridge {
        @JavascriptInterface public void openPhotoLine(){runOnUiThread(()->{if(!isFinishing()&&!isDestroyed()&&!recognitionGate.isBusy()&&!exportBusy)startActivity(new Intent(MainActivity.this,PhotoLineActivity.class));});}
        @JavascriptInterface public String readPhotoDraft(){return PhotoLineActivity.readReviewedDraft(MainActivity.this);}
        // First recognition may require a language pack. Never upload ink.
        private void modelPrepared(String id, boolean ok, String error) {
            try {
                JSONObject result = new JSONObject(); result.put("id", id);
                if (!ok) result.put("error", error == null ? "Модель недоступна" : error);
                callback("inkModelPrepareResult", ok, result.toString());
            } catch (JSONException e) { callback("inkModelPrepareResult", false, "{}"); }
        }
        
        // Explicit user actions only. Bound the text passed through Binder.
        @JavascriptInterface public void textAction(String text, boolean share) {
            if(text==null||text.trim().isEmpty()||text.length()>200000){
                callback("inkTextActionResult",false,"Выберите текст до 200 000 символов.");
                return;
            }
            runOnUiThread(()->{
                if(isFinishing()||isDestroyed())return;
                try{
                    if(share){
                        Intent send=new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT,text);
                        startActivity(Intent.createChooser(send,"Поделиться текстом"));
                        callback("inkTextActionResult",true,"Открыто меню отправки.");
                    }else{
                        android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
                        if(clipboard==null)throw new IllegalStateException("Буфер обмена недоступен");
                        clipboard.setPrimaryClip(android.content.ClipData.newPlainText("InkMind",text));
                        callback("inkTextActionResult",true,"Текст скопирован.");
                    }
                }catch(Exception e){callback("inkTextActionResult",false,"Не удалось выполнить действие. Попробуйте меньший фрагмент.");}
            });
        }

        @JavascriptInterface public void prepareModel(String requestId, String lang) {
            try {
                DigitalInkRecognitionModel m = model(lang);
                RemoteModelManager manager = RemoteModelManager.getInstance();
                manager.isModelDownloaded(m).addOnSuccessListener(ready -> {
                    if (ready) { modelPrepared(requestId, true, null); return; }
                    try {
                        manager.download(m, new DownloadConditions.Builder().build())
                            .addOnSuccessListener(x -> modelPrepared(requestId, true, null))
                            .addOnFailureListener(e -> modelPrepared(requestId, false, "Не удалось загрузить модель " + lang + ": " + e.getMessage()))
                            .addOnCanceledListener(() -> modelPrepared(requestId, false, "Загрузка модели отменена"));
                    } catch (Exception e) { modelPrepared(requestId, false, e.getMessage()); }
                }).addOnFailureListener(e -> modelPrepared(requestId, false, "Проверка модели: " + e.getMessage()))
                  .addOnCanceledListener(() -> modelPrepared(requestId, false, "Проверка модели отменена"));
            } catch (Exception e) { modelPrepared(requestId, false, e.getMessage()); }
        }
        @JavascriptInterface public void download(String lang){try{DigitalInkRecognitionModel m=model(lang);RemoteModelManager.getInstance().download(m,new DownloadConditions.Builder().build()).addOnSuccessListener(x->callback("inkModelResult",true,"Модель готова. Теперь можно распознавать офлайн.")).addOnFailureListener(e->callback("inkModelResult",false,"Загрузка: "+e.getMessage()));}catch(Exception e){callback("inkModelResult",false,e.getMessage());}}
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
        @JavascriptInterface public void deleteModel(String lang){runOnUiThread(()->{
            final long token=recognitionGate.acquire();
            if(token==0){callback("inkModelResult",false,"Дождитесь окончания распознавания.");return;}
            recognitionHandler.removeCallbacks(expireRecognizer);
            recognitionClients.clear();
            try{RemoteModelManager.getInstance().deleteDownloadedModel(model(lang))
                .addOnCompleteListener(t->{recognitionGate.finish(token);callback("inkModelResult",t.isSuccessful(),t.isSuccessful()?lang+": модель удалена":"Не удалось удалить модель");});
            }catch(Exception e){recognitionGate.finish(token);callback("inkModelResult",false,e.getMessage());}
        });}
        private void recognitionReply(String id,boolean ok,JSONArray candidates,String error){try{JSONObject obj=new JSONObject();obj.put("id",id);if(candidates!=null)obj.put("candidates",candidates);if(error!=null)obj.put("error",error);callback("inkRecognitionV2Result",ok,obj.toString());}catch(JSONException e){callback("inkRecognitionV2Result",false,"{}");}}
        private void finishRecognition(long token, String id, boolean ok, JSONArray candidates, String error) {
            if (recognitionGate.finish(token)) {
                scheduleRecognizerExpiry();
                recognitionReply(id, ok, candidates, error);
            }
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
                InkTimeline timeline = new InkTimeline();
                if (strokes.length() > 20_000) throw new IllegalArgumentException("Слишком много штрихов");
                for (int i=0; i<strokes.length(); i++) {
                    JSONArray points=strokes.getJSONObject(i).getJSONArray("points");
                    if (points.length()==0) continue;
                    Ink.Stroke.Builder st=Ink.Stroke.builder();
                    for (int j=0; j<points.length(); j++) {
                        if (++count > 100_000) throw new IllegalArgumentException("Слишком много точек: разделите страницу");
                        JSONArray p=points.getJSONArray(j);
                        double x=p.getDouble(0), y=p.getDouble(1);
                        if (!Double.isFinite(x)||!Double.isFinite(y)||Math.abs(x)>1_000_000||Math.abs(y)>1_000_000)
                            throw new IllegalArgumentException("Некорректные координаты пера");
                        st.addPoint(Ink.Point.create((float)x,(float)y,timeline.add(p.getLong(2))));
                    }
                    ink.addStroke(st.build());
                }
                if (count==0) throw new IllegalArgumentException("Нет рукописных точек");
                Ink input=ink.build();
                String ctx=preContext==null?"":preContext.substring(Math.max(0,preContext.length()-20));
                if (!ctx.isEmpty() && Character.isLowSurrogate(ctx.charAt(0))) ctx=ctx.substring(1);
                RecognitionContext context=RecognitionContext.builder().setPreContext(ctx).setWritingArea(new WritingArea((float)width,(float)height)).build();
                runOnUiThread(() -> {
                    if (!recognitionGate.isActive(token)) return;
                    recognitionHandler.removeCallbacks(expireRecognizer);
                    DigitalInkRecognizer cached = recognitionClients.get(lang);
                    if (cached != null) {
                        runRecognition(token,requestId,cached,input,context);
                        return;
                    }
                    try { RemoteModelManager.getInstance().isModelDownloaded(m).addOnSuccessListener(ready -> {
                        if (!recognitionGate.isActive(token)) return;
                        if (!ready) {
                            finishRecognition(token,requestId,false,null,"Сначала загрузите модель выбранного языка.");
                            return;
                        }
                        try {
                            DigitalInkRecognizer r = recognitionClients.getOrCreate(lang,
                                () -> DigitalInkRecognition.getClient(DigitalInkRecognizerOptions.builder(m).build()));
                            runRecognition(token,requestId,r,input,context);
                        } catch(Exception e) { finishRecognition(token,requestId,false,null,e.getMessage()); }
                    }).addOnFailureListener(e -> finishRecognition(token,requestId,false,null,e.getMessage()))
                      .addOnCanceledListener(() -> finishRecognition(token,requestId,false,null,"Проверка модели отменена"));
                    } catch(Exception e) { finishRecognition(token,requestId,false,null,e.getMessage()); }
                });
            } catch(Exception e) { finishRecognition(token,requestId,false,null,e.getMessage()); }
        }
        private void runRecognition(long token,String requestId,DigitalInkRecognizer client,Ink input,RecognitionContext context) {
            if (!recognitionGate.isActive(token)) return;
            try {
                client.recognize(input,context).addOnSuccessListener(result -> {
                    if (!recognitionGate.isActive(token)) return;
                    JSONArray candidates = new JSONArray();
                    try {
                        for (int i=0;i<Math.min(5,result.getCandidates().size());i++)
                            candidates.put(result.getCandidates().get(i).getText());
                        finishRecognition(token,requestId,true,candidates,null);
                    } catch (Exception e) {
                        recognitionClients.clear();
                        finishRecognition(token,requestId,false,null,e.getMessage());
                    }
                }).addOnFailureListener(e -> {
                    if (!recognitionGate.isActive(token)) return;
                    recognitionClients.clear();
                    finishRecognition(token,requestId,false,null,e.getMessage());
                }).addOnCanceledListener(() -> {
                    if (!recognitionGate.isActive(token)) return;
                    recognitionClients.clear();
                    finishRecognition(token,requestId,false,null,"Распознавание отменено движком");
                });
            } catch (Exception e) {
                recognitionClients.clear();
                finishRecognition(token,requestId,false,null,e.getMessage());
            }
        }
        // Render one selected PDF page locally. No upload or external viewer required.
        @JavascriptInterface public void renderPdfPage(String b64,int pageNumber){
            if(b64==null||b64.length()>11_184_812||pageNumber<1){callback("inkPdfResult",false,"PDF: неверный номер страницы или файл больше 8 МБ");return;}
            if(!pdfBusy.compareAndSet(false,true)){callback("inkPdfResult",false,"PDF уже обрабатывается");return;}
            try{pdfExecutor.execute(()->{File temp=null;Bitmap bitmap=null;try{
                temp=File.createTempFile("inkmind-pdf-",".pdf",getCacheDir());
                try(FileOutputStream out=new FileOutputStream(temp)){out.write(Base64.decode(b64,Base64.DEFAULT));}
                try(ParcelFileDescriptor fd=ParcelFileDescriptor.open(temp,ParcelFileDescriptor.MODE_READ_ONLY);PdfRenderer renderer=new PdfRenderer(fd)){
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
        @JavascriptInterface public void stopDictation(){runOnUiThread(()->stopVoice());}
        @JavascriptInterface public void print(){runOnUiThread(()->{try{((PrintManager)getSystemService(PRINT_SERVICE)).print("InkMind",web.createPrintDocumentAdapter("InkMind"),null);}catch(Exception e){callback("inkSaveResult",false,e.getMessage());}});}
        @JavascriptInterface public void saveFile(String name,String b64,String mime) {
            runOnUiThread(() -> prepareExport(name,b64,mime));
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
    static VerifiedExport.Outcome writeVerifiedExport(android.content.ContentResolver resolver,Uri uri,File source) {
        if(resolver==null || uri==null || !WebOriginPolicy.selectedContent(uri.getScheme(),uri.getAuthority())) return VerifiedExport.Outcome.FAILED;
        return VerifiedExport.perform(source,new VerifiedExport.Streams(){
            public OutputStream openWrite()throws IOException{return resolver.openOutputStream(uri,"wt");}
            public InputStream openRead()throws IOException{return resolver.openInputStream(uri);}
        });
    }
    private void finishExport(int result,Intent data) {
        File source=pendingFile;
        pendingFile=null;
        Uri uri=data==null?null:data.getData();
        if (result!=RESULT_OK || uri==null || source==null || !WebOriginPolicy.selectedContent(uri.getScheme(),uri.getAuthority())) {
            if (source!=null) source.delete(); exportBusy=false;
            callback("inkSaveResult",false,"Экспорт отменён."); return;
        }
        try {
            exportExecutor.execute(() -> {
                final VerifiedExport.Outcome outcome;
                try { outcome=writeVerifiedExport(getContentResolver(),uri,source); }
                finally { source.delete(); }
                final String message=outcome==VerifiedExport.Outcome.VERIFIED?null:outcome==VerifiedExport.Outcome.WRITTEN_UNVERIFIED?"Файл записан, но проверка содержимого не пройдена. Проверьте копию или выберите другое место.":"Экспорт не завершён. Файл назначения может быть неполным.";
                runOnUiThread(() -> { exportBusy=false; callback("inkSaveResult",message==null,message==null?"Файл сохранён и проверен.":message); });
            });
        } catch(Exception e) { source.delete(); exportBusy=false; callback("inkSaveResult",false,e.getMessage()); }
    }
    private void startVoice(String lang){
        if(voiceBusy || pendingVoiceLanguage!=null)return;
        if(Build.VERSION.SDK_INT<31||!SpeechRecognizer.isOnDeviceRecognitionAvailable(this)){callback("inkVoiceResult",false,"Локальная диктовка Android недоступна. Используйте клавиатуру или запись аудио.");return;}
        if(checkSelfPermission(Manifest.permission.RECORD_AUDIO)!=PackageManager.PERMISSION_GRANTED){
            pendingVoiceLanguage=lang;
            try{requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO},104);}
            catch(Exception e){pendingVoiceLanguage=null;callback("inkVoiceResult",false,"Не удалось запросить разрешение микрофона.");}
            return;
        }
        final long generation=++voiceGeneration;
        voiceBusy=true;
        try{
            speech=SpeechRecognizer.createOnDeviceSpeechRecognizer(this);
            speech.setRecognitionListener(new RecognitionListener(){
                public void onReadyForSpeech(Bundle p){}public void onBeginningOfSpeech(){}public void onRmsChanged(float p){}public void onBufferReceived(byte[] p){}public void onEndOfSpeech(){}public void onPartialResults(Bundle p){}public void onEvent(int t,Bundle p){}
                public void onError(int e){finishVoice(generation,false,"Диктовка: ошибка "+e+". Проверьте локальный языковой пакет.");}
                public void onResults(Bundle b){ArrayList<String> a=b.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);finishVoice(generation,a!=null&&!a.isEmpty(),a==null||a.isEmpty()?"Нет результата":a.get(0));}
            });
            Intent i=new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL,RecognizerIntent.LANGUAGE_MODEL_FREE_FORM).putExtra(RecognizerIntent.EXTRA_LANGUAGE,lang).putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE,true);
            armVoiceTimeout(generation,90000L);
            speech.startListening(i);
        }catch(Exception e){finishVoice(generation,false,e.getMessage());}
    }
    private void armVoiceTimeout(long generation,long ms){
        if(voiceTimeout!=null)recognitionHandler.removeCallbacks(voiceTimeout);
        voiceTimeout=()->finishVoice(generation,false,"Диктовка: превышено время ожидания. Повторите попытку.");
        recognitionHandler.postDelayed(voiceTimeout,ms);
    }
    private void stopVoice(){
        if(pendingVoiceLanguage!=null){pendingVoiceLanguage=null;callback("inkVoiceResult",false,"Диктовка отменена.");return;}
        if(!voiceBusy||speech==null)return;
        try{speech.stopListening();armVoiceTimeout(voiceGeneration,15000L);}catch(Exception e){finishVoice(voiceGeneration,false,e.getMessage());}
    }
    private void finishVoice(long generation,boolean ok,String msg){
        if(!voiceBusy||generation!=voiceGeneration)return;
        voiceBusy=false;++voiceGeneration;
        if(voiceTimeout!=null){recognitionHandler.removeCallbacks(voiceTimeout);voiceTimeout=null;}
        SpeechRecognizer old=speech;speech=null;
        if(old!=null)try{old.destroy();}catch(Exception ignored){}
        callback("inkVoiceResult",ok,msg==null?"Диктовка недоступна":msg);
    }
    @Override public void onRequestPermissionsResult(int r,String[] p,int[] g){
        super.onRequestPermissionsResult(r,p,g);
        if(r==103&&pendingMic!=null){if(g.length>0&&g[0]==PackageManager.PERMISSION_GRANTED)pendingMic.grant(new String[]{PermissionRequest.RESOURCE_AUDIO_CAPTURE});else pendingMic.deny();pendingMic=null;}
        if(r==104&&pendingVoiceLanguage!=null){String lang=pendingVoiceLanguage;pendingVoiceLanguage=null;if(g.length>0&&g[0]==PackageManager.PERMISSION_GRANTED)startVoice(lang);else callback("inkVoiceResult",false,"Нет разрешения на микрофон.");}
    }
    @Override protected void onActivityResult(int r,int c,Intent d) {
        super.onActivityResult(r,c,d);
        if(r==101&&chooser!=null){
            ValueCallback<Uri[]> callback=chooser;chooser=null;
            Uri[] uris=null;
            try{
                uris=WebChromeClient.FileChooserParams.parseResult(c,d);
                if(uris!=null)for(Uri uri:uris)if(uri==null||!WebOriginPolicy.selectedContent(uri.getScheme(),uri.getAuthority())){uris=null;break;}
            }catch(RuntimeException e){uris=null;}
            callback.onReceiveValue(uris);
        }
        if(r==102)finishExport(c,d);
    }
    @Override protected void onPause(){if(web!=null)web.evaluateJavascript("window.inkJournalLock && window.inkJournalLock(); window.inkFlush && window.inkFlush()",null);super.onPause();}
    @Override protected void onStop(){if(!recognitionGate.isBusy()){recognitionHandler.removeCallbacks(expireRecognizer);recognitionClients.clear();}super.onStop();}
    @Override protected void onDestroy(){recognitionGate.close();recognitionHandler.removeCallbacks(expireRecognizer);recognitionClients.clear();if(voiceTimeout!=null)recognitionHandler.removeCallbacks(voiceTimeout);pendingVoiceLanguage=null;voiceBusy=false;++voiceGeneration;if(speech!=null)speech.destroy();if(chooser!=null)chooser.onReceiveValue(null);if(pendingMic!=null)pendingMic.deny();if(web!=null){web.removeJavascriptInterface("InkNative");web.destroy();web=null;}clearExport();exportExecutor.shutdownNow();pdfExecutor.shutdownNow();super.onDestroy();}
}
