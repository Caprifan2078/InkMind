package org.inkmind.app;

/** A single OCR request; cancellation remains visible until its UI callback is consumed. */
public final class PhotoOcrCancellation {
    private boolean cancelled;
    private Thread worker;
    public synchronized boolean isCancelled(){return cancelled;}
    public synchronized void attach(){
        if(worker!=null)throw new IllegalStateException("OCR request already attached");
        worker=Thread.currentThread();
        if(cancelled)worker.interrupt();
    }
    public synchronized void cancel(){
        cancelled=true;
        if(worker!=null)worker.interrupt();
    }
    public synchronized void detach(){
        if(worker!=Thread.currentThread())throw new IllegalStateException("Wrong OCR worker");
        worker=null;
        // Clear only this request's cooperative interrupt before the executor reuses the thread.
        if(cancelled)Thread.interrupted();
    }
}
