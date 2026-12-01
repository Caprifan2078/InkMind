package org.inkmind.app;
import java.util.Objects;
import java.util.function.Consumer;
import java.util.function.Supplier;

/** A single owned resource, accessed on the owner's thread only. */
final class RecognizerCache<T> {
    private final Consumer<T> dispose;
    private T value;
    private String key;
    RecognizerCache(Consumer<T> dispose){this.dispose=Objects.requireNonNull(dispose);}
    T get(String requested,Supplier<T> create){
        Objects.requireNonNull(requested);
        if(value!=null&&requested.equals(key))return value;
        clear();
        T next=Objects.requireNonNull(create.get());
        key=requested;value=next;
        return next;
    }
    void clear(){
        T old=value;value=null;key=null;
        if(old!=null)dispose.accept(old);
    }
}
