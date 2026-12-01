package org.inkmind.app;

import java.io.*;
import java.util.Base64;
import java.util.UUID;

/** Bounded bridge transfer. Exactly one staged export; tokens isolate stale calls. */
final class ExportTransfer implements AutoCloseable {
    static final int CHUNK = 192 * 1024;
    static final long LIMIT = 150L * 1024 * 1024;
    private String token;
    private File file;
    private OutputStream out;
    private long expected, written;
    private boolean closed, ready;

    synchronized String begin(File dir,long size)throws IOException {
        if(closed || token!=null)throw new IOException("Другой экспорт уже выполняется или приложение закрыто");
        if(size<0 || size>LIMIT)throw new IOException("Экспорт превышает 150 МиБ");
        File staged=File.createTempFile("inkmind-export-",".tmp",dir);
        try{out=new BufferedOutputStream(new FileOutputStream(staged));}
        catch(IOException|RuntimeException e){staged.delete();throw e;}
        token=UUID.randomUUID().toString();file=staged;expected=size;written=0;ready=false;
        return token;
    }
    private void require(String id)throws IOException{
        if(id==null || !id.equals(token))throw new IOException("Экспорт устарел или отменён");
    }
    synchronized void append(String id,String encoded)throws IOException{
        require(id);
        if(ready)throw new IOException("Передача уже завершена");
        try{
            int count=(int)Math.min(CHUNK,expected-written);
            if(count<=0 || encoded==null || encoded.length()!=4*((count+2)/3))
                throw new IOException("Неверный размер блока");
            byte[] data=Base64.getDecoder().decode(encoded);
            if(data.length!=count)throw new IOException("Неверная длина данных");
            out.write(data);written+=data.length;
        }catch(IOException|RuntimeException e){reset();throw e;}
    }
    synchronized File finish(String id)throws IOException{
        require(id);
        if(ready)throw new IOException("Передача уже завершена");
        try{
            if(written!=expected)throw new IOException("Получен не весь файл");
            out.close();out=null;ready=true;return file;
        }catch(IOException|RuntimeException e){reset();throw e;}
    }
    synchronized void abort(String id){if(id!=null&&id.equals(token)&&!ready)reset();}
    synchronized void release(String id){if(id!=null&&id.equals(token))reset();}
    private void reset(){
        if(out!=null){try{out.close();}catch(IOException ignored){}}
        if(file!=null)file.delete();
        out=null;file=null;token=null;ready=false;expected=0;written=0;
    }
    @Override public synchronized void close(){closed=true;reset();}
}
