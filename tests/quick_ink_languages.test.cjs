const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b,m)=>{if(a!==b)throw Error(m+': '+a+' != '+b);checks++};
 const a=source.indexOf('function quickInkLanguage('),b=source.indexOf('function addLanguage(',a);
 if(a<0||b<a)throw Error('Missing quick language settings');
 const make=(tag='')=>({tag,children:[],attrs:{},value:'',append(...x){this.children.push(...x)},setAttribute(k,v){this.attrs[k]=v}});
 const nodes={inkLanguage:make(),lang:{value:'ru',options:[{text:'Русский',value:'ru'},{text:'English',value:'en-US'},{text:'English UK',value:'en-GB'},{text:'Deutsch',value:'de'}]},recognitionMode:{value:'careful',options:['lines','careful','columns','page'].map(value=>({text:value,value}))}};
 let active={};let dialog,handler,applied;
 const api=Function('$','current','batch','drawing','el','Option','btn','native','ask','applyInkSettings','defaultInkMode',source.slice(a,b)+';return {quickInkLanguage,inkModeHint}')(
 id=>nodes[id],()=>active,null,null,(tag,text,cls)=>Object.assign(make(tag),{textContent:text,cls}),function(text,value){this.text=text;this.value=value},(label,onclick)=>Object.assign(make('button'),{label,onclick}),()=>true,(_,div,save)=>{dialog=div;handler=save},(note,tag,mode)=>{applied=[note,tag,mode];return note===active},(tag,stored)=>stored||(/^ru/.test(tag)?'careful':'lines'));
 eq(api.quickInkLanguage('en-GB','en'),'en-GB','Keep regional English');eq(api.quickInkLanguage('de','en'),'en-US','Default English');eq(api.quickInkLanguage('ru','ru'),'ru','Russian');
 nodes.inkLanguage.onclick();const quick=dialog.children[1],lang=dialog.children[3],mode=dialog.children[5],hint=dialog.children[6];
 eq(quick.children[0].attrs['aria-pressed'],'true','Russian selected');eq(quick.children[1].attrs['aria-pressed'],'false','English unselected');
 quick.children[1].onclick();eq(lang.value,'en-US','English one tap');eq(mode.value,'lines','English default');eq(quick.children[1].attrs['aria-pressed'],'true','English selected');eq(applied,undefined,'No mutation before Apply');
 mode.value='columns';mode.onchange();eq(hint.textContent,api.inkModeHint('columns'),'Mode explanation updates');
 lang.value='en-GB';lang.onchange();quick.children[1].onclick();eq(lang.value,'en-GB','Regional English preserved');
 handler();eq(applied[1],'en-GB','Apply selection');eq(applied[2],'columns','Explicit mode retained when switching language');
 active={};eq(handler(),false,'Stale dialog rejected');
 for(const m of ['lines','careful','columns','page'])eq(typeof api.inkModeHint(m),'string','Hint exists');
 eq(source.includes('min-height:44px;font-weight:600;white-space:normal'),true,'Touch targets');
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' quick language checks');
