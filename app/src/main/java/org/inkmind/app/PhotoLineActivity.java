package org.inkmind.app;

import android.app.Activity;
import android.content.*;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.*;
import android.view.ViewGroup;
import java.io.*;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Opt-in single-line OCR. Files are selected by the user; no photo is uploaded. */
public final class PhotoLineActivity extends Activity {
    private static final int PICK_MODEL=401, PICK_LINE=402, SAVE_DRAFT=403, LOAD_DRAFT=404;
    private static final long IMAGE_LIMIT=16L*1024*1024;
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    // Shared across Activity instances: closing a screen does not cancel native inference.
    private static final java.util.concurrent.Semaphore OPERATION=new java.util.concurrent.Semaphore(1);
    private static final String DRAFT_KEY="photo-reviewed-draft-v1";
    // Match Activity.getLocalClassName(): the isolated application ID differs from the Java namespace.
    static String draftPreferencesName(Context context){
        String prefix=context.getPackageName()+".",className=PhotoLineActivity.class.getName();
        return className.startsWith(prefix)?className.substring(prefix.length()):className;
    }
    static String readReviewedDraft(Context context){
        try{
            String text=context.getSharedPreferences(draftPreferencesName(context),MODE_PRIVATE).getString(DRAFT_KEY,"");
            return text!=null&&text.length()<=200000?text:"";
        }catch(ClassCastException e){return "";}
    }
    private final Handler draftHandler=new Handler(Looper.getMainLooper());
    private final Runnable draftSave=this::saveDraft;
    private boolean draftDirty;
    private Button modelButton, photoButton, copyButton, deleteButton, linkButton, clearButton, cancelButton, backupButton, restoreButton;
    private PhotoOcrCancellation activeCancel;
    private TextView status;
    private EditText result;
    private boolean busy, closed;
    private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
    File modelFile(){return new File(getFilesDir(),"photo-medium-v1.onnx");}
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        ScrollView scroll=new ScrollView(this);
        LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);
        layout.setPadding(dp(18),dp(18),dp(18),dp(24));scroll.addView(layout);
        TextView title=new TextView(this);title.setText("Фото OCR · эксперимент");title.setTextSize(24);layout.addView(title);
        TextView help=new TextView(this);help.setText("Офлайн-распознавание до 8 отдельных слов или заранее обрезанных горизонтальных строк за раз. Не выбирайте целую страницу. Проверьте порядок строк после распознавания. Модель Medium: 62,8 МБ, импортируется один раз из файла. Перед использованием проверьте текст. Черновик хранится локально в памяти приложения без отдельного шифрования.");help.setTextSize(16);layout.addView(help);
        linkButton=button(layout,"Копировать ссылку на модель",()->copy("https://huggingface.co/metrika-labs/PP-OCRv6_medium_rec_cyrillic_onnx/resolve/4f35024ef590b24c12101abfa5184c7fbb5f7299/inference.onnx","Ссылка скопирована"));
        modelButton=button(layout,"Выбрать файл модели ONNX",()->pick(PICK_MODEL,"*/*"));
        deleteButton=button(layout,"Удалить локальную модель",()->new android.app.AlertDialog.Builder(this).setMessage("Удалить только веса OCR? Конспекты останутся.").setNegativeButton("Отмена",null).setPositiveButton("Удалить",(d,w)->{
            if(busy||!OPERATION.tryAcquire()){message("Предыдущая операция ещё выполняется.");return;}
            try{
                File f=modelFile();if(!f.exists()||f.delete())message("Модель удалена.");else message("Не удалось удалить модель.");
            }finally{OPERATION.release();controls(false);}
        }).show());
        photoButton=button(layout,"Выбрать 1–8 изображений строк",()->pick(PICK_LINE,"image/*"));
        status=new TextView(this);status.setTextSize(15);status.setAccessibilityLiveRegion(android.view.View.ACCESSIBILITY_LIVE_REGION_POLITE);layout.addView(status);
        cancelButton=button(layout,"Остановить распознавание",()->{
            if(activeCancel!=null&&busy&&!activeCancel.isCancelled()){
                boolean stopped=activeCancel.cancel();cancelButton.setEnabled(false);
                message(stopped?"Остановка… Дождитесь завершения текущей операции.":"Атомарное сохранение модели уже началось. Дождитесь завершения.");
            }
        });cancelButton.setVisibility(android.view.View.GONE);
        result=new EditText(this);result.setMinLines(4);result.setGravity(android.view.Gravity.TOP);result.setHint("Проверьте распознанный текст");result.setInputType(android.text.InputType.TYPE_CLASS_TEXT|android.text.InputType.TYPE_TEXT_FLAG_MULTI_LINE);result.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(200000)});layout.addView(result,new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,ViewGroup.LayoutParams.WRAP_CONTENT));
        // Do not put up to 200k characters in the Activity Binder state.
        result.setSaveEnabled(false);
        result.setText(readReviewedDraft(this));
        result.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){
                draftDirty=true;draftHandler.removeCallbacks(draftSave);draftHandler.postDelayed(draftSave,500);
            }
            public void afterTextChanged(Editable s){}
        });
        copyButton=button(layout,"Копировать проверенный текст",()->{String value=result.getText().toString().trim();if(value.isEmpty()){message("Нет текста.");return;}copy(value,"Текст скопирован. Вставьте его в конспект.");});
        backupButton=button(layout,"Сохранить черновик в TXT",()->{
            if(result.getText().toString().trim().isEmpty()){message("Нет текста для копии.");return;}
            new android.app.AlertDialog.Builder(this).setMessage("Текст будет сохранён в выбранный файл без шифрования. Выберите безопасное место и сохраните файл отдельно от приложения.").setNegativeButton("Отмена",null).setPositiveButton("Выбрать файл",(d,w)->pick(SAVE_DRAFT,"text/plain")).show();
        });
        restoreButton=button(layout,"Восстановить черновик из TXT",()->new android.app.AlertDialog.Builder(this).setMessage("Корректный файл заменит текущий черновик. При ошибке черновик останется. Конспекты не изменятся.").setNegativeButton("Отмена",null).setPositiveButton("Выбрать файл",(d,w)->pick(LOAD_DRAFT,"text/plain")).show());
        clearButton=button(layout,"Очистить черновик",()->new android.app.AlertDialog.Builder(this).setMessage("Удалить только черновик Фото OCR? Конспекты не изменятся.").setNegativeButton("Отмена",null).setPositiveButton("Очистить",(d,w)->{if(!busy&&!closed){result.setText("");saveDraft();message("Черновик очищен.");}}).show());
        button(layout,"Вернуться к тетради",this::finish);
        TextView transfer=new TextView(this);transfer.setText("В тетради откройте «Импорт текста с фотографии» → «Взять черновик Photo Lab». Буфер обмена не нужен.");transfer.setTextSize(14);layout.addView(transfer);
        setContentView(scroll);
        worker.execute(()->{if(OPERATION.tryAcquire())try{cleanupAbandoned();}finally{OPERATION.release();}});
        controls(false);message(modelFile().isFile()?"Файл модели найден. SHA-256 проверяется при запуске.":"Сначала импортируйте проверенную модель.");
    }
    private Button button(LinearLayout layout,String label,Runnable action){
        Button b=new Button(this);b.setText(label);b.setAllCaps(false);b.setMinHeight(dp(48));b.setOnClickListener(v->action.run());layout.addView(b,new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,ViewGroup.LayoutParams.WRAP_CONTENT));return b;
    }
    private void controls(boolean value){
        busy=value;linkButton.setEnabled(!value);modelButton.setEnabled(!value);deleteButton.setEnabled(!value&&modelFile().isFile());
        cancelButton.setVisibility(value&&activeCancel!=null?android.view.View.VISIBLE:android.view.View.GONE);
        cancelButton.setEnabled(value&&activeCancel!=null&&!activeCancel.isCancelled());
        photoButton.setEnabled(!value&&modelFile().isFile());copyButton.setEnabled(!value);clearButton.setEnabled(!value);backupButton.setEnabled(!value);restoreButton.setEnabled(!value);result.setEnabled(!value);
    }
    private void message(String text){status.setText(text);}
    private void copy(String text,String message){
        ClipboardManager clipboard=(ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
        if(clipboard==null){message("Буфер обмена недоступен.");return;}
        clipboard.setPrimaryClip(ClipData.newPlainText("InkMind",text));message(message);
    }
    private void pick(int request,String type){
        if(busy)return;
        try{
            Intent intent=new Intent(request==SAVE_DRAFT?Intent.ACTION_CREATE_DOCUMENT:Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType(type);
            if(request==SAVE_DRAFT)intent.putExtra(Intent.EXTRA_TITLE,"InkMind-Photo-Draft.txt");
            if(request==PICK_LINE)intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE,true);
            startActivityForResult(intent,request);
        }
        catch(ActivityNotFoundException e){message("Нет приложения для выбора файла.");}
    }
    static List<Uri> selectedUris(Intent data,boolean multiple){
        if(data==null)throw new IllegalArgumentException("No selection");
        int limit=multiple?PhotoLineEngine.MAX_BATCH:1;
        ArrayList<Uri> items=new ArrayList<>();
        ClipData clip=data.getClipData();
        if(clip!=null){
            if(clip.getItemCount()<1||clip.getItemCount()>limit)throw new IllegalArgumentException("Selection limit");
            for(int i=0;i<clip.getItemCount();i++)items.add(clip.getItemAt(i).getUri());
        }else items.add(data.getData());
        HashSet<Uri> unique=new HashSet<>();
        for(Uri uri:items)if(uri==null||!"content".equals(uri.getScheme())||!unique.add(uri))throw new IllegalArgumentException("Invalid or repeated URI");
        return Collections.unmodifiableList(items);
    }
    @Override protected void onActivityResult(int request,int code,Intent data){
        super.onActivityResult(request,code,data);
        if(closed||busy||code!=RESULT_OK||(request!=PICK_MODEL&&request!=PICK_LINE&&request!=SAVE_DRAFT&&request!=LOAD_DRAFT))return;
        final List<Uri> uris;
        try{uris=selectedUris(data,request==PICK_LINE);}catch(IllegalArgumentException e){message(request==PICK_LINE?"Выберите от 1 до 8 разных изображений через системное меню.":"Выберите один файл через системное меню.");return;}
        if(request==SAVE_DRAFT||request==LOAD_DRAFT){draftTransfer(request,uris.get(0));return;}
        if(request==PICK_LINE&&result.length()>0){
            new android.app.AlertDialog.Builder(this).setMessage("Заменить текущий текст новым результатом? При ошибке черновик останется.").setNegativeButton("Отмена",null).setPositiveButton("Распознать",(d,w)->startWork(request,uris)).show();
        }else startWork(request,uris);
    }
    private void draftTransfer(int request,Uri uri){
        if(busy||closed)return;
        final boolean export=request==SAVE_DRAFT;
        final String snapshot=result.getText().toString();
        controls(true);message(export?"Сохранение копии…":"Проверка файла…");
        worker.execute(()->{
            String restored=null;boolean success=false;
            try{
                if(export){
                    byte[] bytes=PhotoDraftBackup.encode(snapshot);
                    try(OutputStream out=getContentResolver().openOutputStream(uri,"wt")){
                        if(out==null)throw new IOException("Missing output");
                        out.write(bytes);out.flush();
                    }
                    try(InputStream in=getContentResolver().openInputStream(uri)){PhotoDraftBackup.verify(in,snapshot);}
                }else{
                    try(InputStream in=getContentResolver().openInputStream(uri)){restored=PhotoDraftBackup.read(in);}
                }
                success=true;
            }catch(IOException|RuntimeException|OutOfMemoryError ignored){}
            final String loaded=restored;final boolean ok=success;
            runOnUiThread(()->{
                if(closed||isFinishing()||isDestroyed())return;
                controls(false);
                if(!ok){message(export?"Не удалось подтвердить копию. Файл может быть неполным или недоступным для чтения. Черновик сохранён.":"Не удалось прочитать TXT. Проверьте UTF-8 и размер. Черновик сохранён.");return;}
                if(export){message("Копия TXT сохранена и прочитана обратно без изменений. Храните её отдельно от приложения.");return;}
                if(!snapshot.equals(result.getText().toString())){message("Черновик изменился. Повторите восстановление.");return;}
                result.setText(loaded);saveDraft();message("Черновик восстановлен. Конспекты не изменены.");
            });
        });
    }
    private void startWork(int request,List<Uri> uris){
        if(busy||closed)return;
        final PhotoOcrCancellation cancellation=new PhotoOcrCancellation();
        cancelButton.setText(request==PICK_MODEL?"Отменить импорт модели":"Остановить распознавание");
        activeCancel=cancellation;
        controls(true);message(request==PICK_MODEL?"Проверка и импорт модели…":"Проверка модели и распознавание 0 / "+uris.size()+"…");
        worker.execute(()->{
            String text=null,error=null;
            if(cancellation!=null)cancellation.attach();
            boolean acquired=OPERATION.tryAcquire();
            try{
                if(cancellation!=null&&cancellation.isCancelled())throw new InterruptedIOException();
                if(!acquired)throw new IllegalStateException("OCR operation already active");
                cleanupAbandoned();
                if(request==PICK_MODEL){
                    try(InputStream in=getContentResolver().openInputStream(uris.get(0))){
                        final int[] last={-5};
                        PhotoModelStore.install(in,modelFile(),PhotoModelStore.MEDIUM_SIZE,PhotoModelStore.MEDIUM_SHA,cancellation,bytes->{
                            int percent=(int)(100L*bytes/PhotoModelStore.MEDIUM_SIZE);
                            if(percent<100&&percent-last[0]<5)return;
                            last[0]=percent;
                            runOnUiThread(()->{if(!closed&&!isFinishing()&&busy&&activeCancel==cancellation&&!cancellation.isCancelled())
                                message(percent==100?"100% · проверка и сохранение модели…":"Импорт модели: "+percent+"%");});
                        });
                    }
                }else{
                    List<String> lines=PhotoLineEngine.recognizeBatch(modelFile(),uris.size(),i->readImage(uris.get(i)),done->runOnUiThread(()->{
                        if(!closed&&!isFinishing()&&busy&&!cancellation.isCancelled())message("Распознавание "+done+" / "+uris.size()+"…");
                    }));
                    text=String.join("\n",lines);
                }
            }catch(OutOfMemoryError|LinkageError e){error="Недостаточно памяти или несовместимый движок. Попробуйте меньший фрагмент.";}
            catch(Exception e){error=!acquired?"Предыдущая операция ещё выполняется. Повторите позже.":request==PICK_MODEL?"Не удалось импортировать. Проверьте точную версию модели и свободное место.":"Не удалось распознать все строки. Черновик сохранён. Проверьте модель, размеры и ориентацию изображений.";}
            finally{try{if(cancellation!=null)cancellation.detach();}finally{if(acquired)OPERATION.release();}}
            String value=text,problem=error;
            runOnUiThread(()->{
                if(closed||isFinishing()||isDestroyed())return;
                activeCancel=null;controls(false);
                if(cancellation!=null&&cancellation.isCancelled()){message(request==PICK_MODEL?"Импорт отменён. Предыдущая модель и черновик сохранены.":"Распознавание остановлено. Черновик не изменён.");return;}
                if(problem!=null){message(problem);return;}
                if(request==PICK_MODEL){message("Модель проверена и сохранена. Доступно офлайн.");return;}
                if(value==null||value.trim().isEmpty()){message("Модель не вернула текст. Попробуйте другой фрагмент.");return;}
                result.setText(value);saveDraft();message("Готово. Сверьте текст и порядок строк с оригиналом.");
            });
        });
    }
    // Only the two private temporary-file namespaces owned by this feature.
    private void cleanupAbandoned(){
        File[] images=getCacheDir().listFiles((dir,name)->name.startsWith("photo-line-")&&name.endsWith(".img"));
        if(images!=null)for(File f:images)f.delete();
        File[] models=getFilesDir().listFiles((dir,name)->name.startsWith("photo-model-")&&name.endsWith(".part"));
        if(models!=null)for(File f:models)f.delete();
    }
    private Bitmap readImage(Uri uri)throws IOException{
        File temp=File.createTempFile("photo-line-",".img",getCacheDir());
        try{
            try(InputStream in=getContentResolver().openInputStream(uri);OutputStream out=new FileOutputStream(temp)){
                if(in==null)throw new IOException("Missing image");
                byte[] buffer=new byte[64*1024];long bytes=0;int n;
                while((n=in.read(buffer))!=-1){
                    if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
                    if(n==0|| (bytes+=n)>IMAGE_LIMIT)throw new IOException("Image limit");
                    out.write(buffer,0,n);
                }
            }
            if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
            return decodeLineFile(temp);
        }finally{temp.delete();}
    }
    static Bitmap decodeLineFile(File file)throws IOException{
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
        BitmapFactory.Options bounds=new BitmapFactory.Options();bounds.inJustDecodeBounds=true;
        BitmapFactory.decodeFile(file.getAbsolutePath(),bounds);
        int orientation=1;
        // BitmapFactory returns raw JPEG pixels; avoid applying EXIF twice to other codecs.
        if("image/jpeg".equals(bounds.outMimeType)){
            try{
                android.media.ExifInterface exif=new android.media.ExifInterface(file.getAbsolutePath());
                orientation=exif.getAttributeInt(android.media.ExifInterface.TAG_ORIENTATION,1);
            }catch(IOException|RuntimeException ignored){}
        }
        boolean swap=PhotoJpegOrientation.swapsAxes(orientation);
        PhotoLineInput.resizedWidth(swap?bounds.outHeight:bounds.outWidth,swap?bounds.outWidth:bounds.outHeight);
        BitmapFactory.Options options=new BitmapFactory.Options();options.inPreferredConfig=Bitmap.Config.ARGB_8888;options.inSampleSize=1;
        while(((bounds.outWidth+(long)options.inSampleSize-1)/options.inSampleSize)*((bounds.outHeight+(long)options.inSampleSize-1)/options.inSampleSize)>4_000_000L){
            options.inSampleSize*=2;
        }
        Bitmap bitmap=BitmapFactory.decodeFile(file.getAbsolutePath(),options);
        if(bitmap==null)throw new IOException("Invalid image");
        boolean keep=false;
        try{
            if((long)bitmap.getWidth()*bitmap.getHeight()>4_000_000L||Thread.currentThread().isInterrupted())throw new IOException("Image limit or interrupted decode");
            if(orientation>=2&&orientation<=8){
                android.graphics.Matrix matrix=new android.graphics.Matrix();matrix.setValues(PhotoJpegOrientation.matrix(orientation));
                Bitmap corrected=Bitmap.createBitmap(bitmap,0,0,bitmap.getWidth(),bitmap.getHeight(),matrix,false);
                if(corrected!=bitmap){bitmap.recycle();bitmap=corrected;}
            }
            PhotoLineInput.resizedWidth(bitmap.getWidth(),bitmap.getHeight());
            if(Thread.currentThread().isInterrupted())throw new InterruptedIOException();
            keep=true;return bitmap;
        }finally{if(!keep)bitmap.recycle();}
    }
    private void saveDraft(){
        draftHandler.removeCallbacks(draftSave);
        if(!draftDirty||result==null)return;
        String text=result.getText().toString();
        SharedPreferences.Editor edit=getPreferences(MODE_PRIVATE).edit();
        if(text.isEmpty())edit.remove(DRAFT_KEY);else edit.putString(DRAFT_KEY,text);
        edit.apply();draftDirty=false;
    }
    @Override protected void onPause(){saveDraft();super.onPause();}
    @Override protected void onDestroy(){saveDraft();closed=true;if(activeCancel!=null){activeCancel.cancel();worker.shutdown();}else worker.shutdownNow();super.onDestroy();}
}
