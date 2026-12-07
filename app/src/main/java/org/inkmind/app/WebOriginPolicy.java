package org.inkmind.app;

import java.net.URI;

/** Strict boundary for the synthetic local WebView origin and user-selected content URIs. */
public final class WebOriginPolicy {
    private WebOriginPolicy() {}
    public static boolean microphoneOrigin(String value){
        if(value==null||value.length()>256)return false;
        try{
            URI uri=new URI(value);
            String path=uri.getRawPath();
            return "https".equals(uri.getScheme())&&"inkmind.local".equals(uri.getHost())
                &&(uri.getPort()==-1||uri.getPort()==443)&&uri.getRawUserInfo()==null
                &&(path==null||path.isEmpty()||"/".equals(path))
                &&uri.getRawQuery()==null&&uri.getRawFragment()==null;
        }catch(java.net.URISyntaxException e){return false;}
    }
    public static boolean selectedContent(String scheme,String authority){
        return "content".equals(scheme)&&authority!=null&&!authority.isEmpty();
    }
}
