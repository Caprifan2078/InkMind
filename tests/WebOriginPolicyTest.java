package org.inkmind.app;

public final class WebOriginPolicyTest {
    private static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args){
        int checks=0;
        for(String s:new String[]{"https://inkmind.local","https://inkmind.local/","https://inkmind.local:443","https://inkmind.local:443/"}){check(WebOriginPolicy.microphoneOrigin(s));checks++;}
        for(String s:new String[]{null,"","http://inkmind.local","https://inkmind.local:444","https://user@inkmind.local","https://inkmind.local/path","https://inkmind.local?x=1","https://inkmind.local/#x","https://inkmind.local.evil.example","https://inkmind.local@evil.example","https://inkmind.local./","https://%69nkmind.local","file://inkmind.local","data:text/html,hello","https://inkmind.local\\@evil.example","https://inkmind.local:99999/"}){check(!WebOriginPolicy.microphoneOrigin(s));checks++;}
        for(int i=0;i<1000;i++){
            check(!WebOriginPolicy.microphoneOrigin("http://inkmind.local:"+(1000+i)));checks++;
            check(!WebOriginPolicy.microphoneOrigin("https://inkmind.local."+i+".example"));checks++;
            check(!WebOriginPolicy.microphoneOrigin("https://inkmind.local/"+i));checks++;
        }
        check(WebOriginPolicy.selectedContent("content","com.android.providers.media.documents"));checks++;
        for(String scheme:new String[]{null,"file","http","https","data","javascript","CONTENT"}){check(!WebOriginPolicy.selectedContent(scheme,"provider"));checks++;}
        check(!WebOriginPolicy.selectedContent("content",null));checks++;
        check(!WebOriginPolicy.selectedContent("content",""));checks++;
        System.out.println("PASS: "+checks+" origin and selected-content policy checks");
    }
}
