package org.inkmind.app;

import java.io.*;
import java.nio.ByteBuffer;
import java.nio.CharBuffer;
import java.nio.charset.*;

/** Portable, deliberately unencrypted UTF-8 draft; no app-specific metadata. */
public final class PhotoDraftBackup {
    public static final int MAX_CHARS=200000, MAX_BYTES=800000;
    private PhotoDraftBackup(){}
    private static void interrupted()throws InterruptedIOException{
        if(Thread.currentThread().isInterrupted())throw new InterruptedIOException("Draft operation interrupted");
    }
    private static void validate(String text)throws IOException{
        if(text==null||text.length()>MAX_CHARS||text.trim().isEmpty())throw new IOException("Empty or oversized draft");
        for(int i=0;i<text.length();i++){
            char c=text.charAt(i);
            if((c<32&&c!='\t'&&c!='\r'&&c!='\n')||c==127)throw new IOException("Unsupported control character");
            if(Character.isHighSurrogate(c)){
                if(++i>=text.length()||!Character.isLowSurrogate(text.charAt(i)))throw new IOException("Malformed Unicode");
            }else if(Character.isLowSurrogate(c))throw new IOException("Malformed Unicode");
        }
    }
    public static byte[] encode(String text)throws IOException{
        interrupted();validate(text);
        ByteBuffer b=StandardCharsets.UTF_8.newEncoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).encode(CharBuffer.wrap(text));
        if(b.remaining()>MAX_BYTES)throw new IOException("Draft byte limit");
        byte[] bytes=new byte[b.remaining()];b.get(bytes);interrupted();return bytes;
    }
    public static void verify(InputStream in,String expected)throws IOException{
        validate(expected);
        if(!expected.equals(read(in)))throw new IOException("Draft verification mismatch");
    }
    public static String read(InputStream in)throws IOException{
        if(in==null)throw new IOException("Missing draft stream");
        interrupted();ByteArrayOutputStream bytes=new ByteArrayOutputStream();byte[] buffer=new byte[8192];int n;
        while((n=in.read(buffer))!=-1){
            interrupted();if(n<=0||n>buffer.length||(long)bytes.size()+n>MAX_BYTES)throw new IOException("Draft byte limit or invalid stream");
            bytes.write(buffer,0,n);
        }
        interrupted();String text=StandardCharsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT)
            .onUnmappableCharacter(CodingErrorAction.REPORT).decode(ByteBuffer.wrap(bytes.toByteArray())).toString();
        validate(text);interrupted();return text;
    }
}
