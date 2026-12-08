package org.inkmind.app;

import java.io.*;
import java.nio.file.Files;

/** A verified copy into a user-selected document. The caller owns the source file. */
final class VerifiedExport {
    enum Outcome { VERIFIED, WRITTEN_UNVERIFIED, FAILED }
    interface Streams {
        OutputStream openWrite() throws IOException;
        InputStream openRead() throws IOException;
    }

    static Outcome perform(File source, Streams streams) {
        boolean written=false;
        try {
            if(source==null || streams==null || !source.isFile() || Files.isSymbolicLink(source.toPath())) return Outcome.FAILED;
            long expected=source.length();
            if(expected<0 || expected>ExportPayload.MAX_DECODED || Thread.currentThread().isInterrupted()) return Outcome.FAILED;
            byte[] digest;
            try(InputStream in=new BufferedInputStream(new FileInputStream(source)); OutputStream out=streams.openWrite()) {
                digest=ExportPayload.copy(in,out,expected);
            }
            written=true;
            try(InputStream in=streams.openRead()) {
                ExportPayload.verify(in,expected,digest);
            }
            if(Thread.currentThread().isInterrupted()) return Outcome.WRITTEN_UNVERIFIED;
            return Outcome.VERIFIED;
        } catch(IOException | RuntimeException e) {
            return written?Outcome.WRITTEN_UNVERIFIED:Outcome.FAILED;
        }
    }
    private VerifiedExport() {}
}
