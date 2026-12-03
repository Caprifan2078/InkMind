const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const a=html.indexOf('// BEGIN REVIEW SAVE PLAN'),b=html.indexOf('// END REVIEW SAVE PLAN',a);
 const plan=Function(html.slice(a,b)+';return planReviewedSave')();
 const page={id:'a',text:'Исходное\nРезультат',recognitionHistory:[{raw:'raw',accepted:'Результат',previousText:'Исходное'}]};
 const field={item:{id:'a',number:1,pageRef:page,oldText:page.text},enabled:true,text:'Результат',raw:'raw'};
 let p=plan([page],[field],false);check(p.ok&&p.patches.length===0&&p.duplicates.join()==='1','Repeated exact transcript appended');
 p=plan([page],[field],true);check(p.patches.length===1&&p.patches[0].next==='Результат','Explicit replacement lost');
 p=plan([page],[{...field,raw:'different'}],false);check(p.patches.length===1,'Different recognition skipped');
 p=plan([page],[{...field,text:'Результат!'}],false);check(p.patches.length===1,'Manual correction skipped');
 p=plan([page],[{...field,item:{...field.item,oldText:'Other'}}],false);check(p.patches.length===1,'Concurrent edit ignored');
 const exact={id:'b',text:'Результат'},f={...field,item:{id:'b',number:2,pageRef:exact,oldText:exact.text}};
 check(plan([exact],[f],true).duplicates.length===1,'No-op replace generated history');
 check(plan([exact],[f],false).duplicates.length===1,'No-op append generated history');
 const before=JSON.stringify(page);const pages=Array.from({length:2000},(_,i)=>({...page,id:String(i)}));
 const fields=pages.map((p,i)=>({...field,item:{id:p.id,number:i+1,pageRef:p,oldText:p.text}}));
 p=plan(pages,fields,false);check(p.ok&&p.patches.length===0&&p.duplicates.length===2000,'Batch duplicate handling');
 fields[1999].text='[не распознано]';check(plan(pages,fields,false).reason==='unresolved','Atomic validation bypass');
 check(JSON.stringify(page)===before,'Source page mutated');
 return {cases:10,pages:2000};
}
console.log('Duplicate transcript regression passed',run(html));
