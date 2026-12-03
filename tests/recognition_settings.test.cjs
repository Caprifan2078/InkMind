const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const slice=(a,b)=>{const i=html.indexOf(a);return i<0?'':html.slice(i,html.indexOf(b,i+a.length))};
 const code=slice('function defaultInkMode(','function nextRecognition(')+slice('function recognitionSettings(','function refreshInkLanguage(');
 const fn=Function(code+';return typeof recognitionSettings==="function"?recognitionSettings:()=>null')();
 check(fn('ru')?.mode==='careful'&&fn('ru')?.short==='RU','Russian mode missing');
 check(fn('en-US')?.mode==='lines'&&fn('en-US')?.short==='EN','English mode missing');
 for(const lang of ['ru','en-US','de','zh-Hans','sr-Latn'])for(const mode of ['lines','careful','columns','page']){
  const v=fn(lang,mode);check(v.tag===lang&&v.mode===mode&&v.label&&v.short.length<=4,'Preference lost');
 }
 check(fn('bad tag','bad')?.tag==='ru'&&fn('bad tag','bad')?.mode==='careful','Invalid setting accepted');
 check(html.includes("actions.append($('inkLanguage'),$('recognizeQuick')"),'Missing direct control');
 check(html.includes("if(!note||current()!==note||batch||drawing)return false"),'Stale settings may mutate another lecture');
 return {cases:25};
}
console.log('Recognition settings passed',run(html));
