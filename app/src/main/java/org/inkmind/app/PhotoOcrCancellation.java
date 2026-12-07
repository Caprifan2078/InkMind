package org.inkmind.app;

/** A single photo operation, with a non-cancellable atomic commit point for model installation. */
public final class PhotoOcrCancellation {
    private boolean cancelled, committing;
    private Thread worker;
    public synchronized boolean isCancelled(){return cancelled;}
    public synchronized void attach(){
        if(worker!=null)throw new IllegalStateException("Photo operation already attached");
        worker=Thread.currentThread();
        if(cancelled)worker.interrupt();
    }
    public synchronized boolean cancel(){
        if(committing)return false;
        cancelled=true;
        if(worker!=null)worker.interrupt();
        return true;
    }
    /** Must be called by the attached worker immediately before the atomic file replacement. */
    public synchronized boolean beginCommit(){
        if(worker!=Thread.currentThread()||committing)throw new IllegalStateException("Invalid commit point");
        if(cancelled||Thread.currentThread().isInterrupted())return false;
        committing=true;
        return true;
    }
    public synchronized void detach(){
        if(worker!=Thread.currentThread())throw new IllegalStateException("Wrong photo worker");
        worker=null;
        if(cancelled)Thread.interrupted();
    }
}
