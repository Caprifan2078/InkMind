const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 const a=source.indexOf('// BEGIN TRAINING REVIEW GUARD'),b=source.indexOf('// END TRAINING REVIEW GUARD',a);
 if(a<0||b<=a)throw Error('Missing production guard');
 const {trainingPreviewGate,bindTrainingVerification}=Function(source.slice(a,b)+';return {trainingPreviewGate,bindTrainingVerification}')();
 let releases=[],active=0,maxActive=0;const gate=trainingPreviewGate();
 const owners=Array.from({length:100},(_,i)=>({id:i}));
 for(const owner of owners){gate.open(owner,()=>{active--;releases.push(owner.id);gate.close(owner)});active++;maxActive=Math.max(maxActive,active)}
 eq(active,1);eq(maxActive,1);eq(releases.length,99);
 gate.close(owners[0]);gate.dispose();eq(active,0);eq(releases.length,100);gate.dispose();eq(releases.length,100);
 let duplicate=0;for(let i=0;i<1000;i++)eq(gate.open(owners[i%100],()=>duplicate++),false);gate.dispose();eq(duplicate,0);
 const fresh=trainingPreviewGate();eq(fresh.open(owners[0],()=>duplicate++),true);eq(fresh.open(owners[0],()=>duplicate+=10),true);fresh.dispose();eq(duplicate,1);
 const entries=Array.from({length:100},()=>({input:{value:''}})),settings=[{}, {}, {}],consent={checked:true},progress={};
 bindTrainingVerification(entries,settings,consent,progress);eq(consent.checked,false);eq(progress.textContent.includes('0 из 100'),true);
 entries[0].input.value='мама';consent.checked=true;entries[0].input.oninput();eq(consent.checked,false);eq(progress.textContent.includes('1 из 100'),true);
 entries[1].input.value=' ';consent.checked=true;entries[1].input.oninput();eq(progress.textContent.includes('1 из 100'),true);eq(consent.checked,false);
 for(const setting of settings){consent.checked=true;setting.onchange();eq(consent.checked,false);consent.checked=true;setting.oninput();eq(consent.checked,false)}
 eq(source.includes('if(!previewGate.open(show,release)){release();return}'),true);eq(source.includes("()=>previewGate.dispose(),{once:true}"),true);
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' training preview and verification checks');

function originalPreviewRegression(source){
 const start=source.indexOf('// BEGIN ORIGINAL REVIEW PREVIEW'),end=source.indexOf('// END ORIGINAL REVIEW PREVIEW',start);
 if(start<0||end<=start)throw Error('Missing original preview module');
 let checks=0,allocated=0,peak=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 const details=[],canvases=[],listeners=[];
 const host={querySelectorAll:()=>details.filter(d=>d.attached&&d.open)};
 const modal={open:true,addEventListener:(event,fn)=>listeners.push(fn)};
 const $=id=>id==='modal'?modal:host;
 function el(tag){
  const n={tag,dataset:{},style:{},children:[],open:false,attached:true,append(...x){for(const v of x){v.parent=this;this.children.push(v)}},remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)},setAttribute(){},closest(){return this.attached?host:null}};
  if(tag==='details')details.push(n);
  if(tag==='canvas'){canvases.push(n);n.getContext=()=>({setTransform(){},fillRect(){}});allocated++;peak=Math.max(peak,canvases.filter(c=>c.width!==1||c.height!==1).length)}
  return n;
 }
 const api=Function('$','el','localLineInk','stroke',source.slice(start,end)+';return {reviewOriginalLine,releaseReviewOriginal}')($,el,()=>({width:200,height:40,strokes:[]}),()=>{});
 const views=Array.from({length:100},(_,i)=>api.reviewOriginalLine({},i+1));
 const live=()=>canvases.filter(c=>c.width!==1||c.height!==1).length;
 for(const v of views){v.open=true;v.ontoggle();eq(live(),1)}
 eq(allocated,100);eq(peak,1);
 modal.open=false;listeners.forEach(f=>f());eq(live(),0);
 for(let i=0;i<1000;i++){const v=views[i%100];v.open=true;v.ontoggle();eq(v.open,false)}
 eq(allocated,100);
 modal.open=true;for(const v of views)v.attached=false;
 for(const v of views){v.open=true;v.ontoggle();eq(v.open,false)}
 eq(allocated,100);
 const fresh=api.reviewOriginalLine({},101);fresh.open=true;fresh.ontoggle();eq(live(),1);
 api.releaseReviewOriginal();eq(live(),0);eq(fresh.open,false);
 eq(source.includes("let d=$('modal');releaseReviewOriginal();"),true);
 return checks;
}
console.log('PASS: '+originalPreviewRegression(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' original review canvas lifecycle checks');

function trainingExportResultRegression(source){
 const a=source.indexOf(" div.append(btn('Экспорт PNG + штрихи + эталон (ZIP)'"),b=source.indexOf(" $('modal').addEventListener('close',()=>previewGate.dispose()",a);
 if(a<0||b<=a)throw Error('Missing production export callbacks');
 let checks=0,accepted=false,zipClick,save,statuses=[],writes=0,downloads=0,alerts=0;
 const eq=(x,y)=>{if(x!==y)throw Error(JSON.stringify({actual:x,expected:y}));checks++};
 const consent={checked:true},entries=[{input:{value:' образец '},line:{}}],language={value:'ru'},style={value:'print'},writer={value:' author '};
 const download=()=>{downloads++;if(!accepted)statuses.push('download refused');return accepted};
 const status=x=>statuses.push(x),localStorage={setItem(){writes++}},div={append(){}},btn=(label,fn)=>{zipClick=fn;return {}},ask=(title,d,fn)=>{save=fn};
 Function('div','btn','ask','consent','entries','language','style','writer','verifiedInkSample','uid','zip','visualInkEntries','renderVisualInk','download','status','alert','localStorage','Blob',source.slice(a,b))(div,btn,ask,consent,entries,language,style,writer,()=>({text:'образец'}),()=>1,()=>({}),()=>[],()=>{},download,status,()=>alerts++,localStorage,class{constructor(){this.size=10}});
 for(let i=0;i<100;i++){statuses=[];accepted=false;zipClick();eq(statuses.join(','),'download refused');statuses=[];eq(save(),false);eq(statuses.join(','),'download refused');eq(writes,0)}
 accepted=true;statuses=[];zipClick();eq(statuses.length,1);eq(statuses[0].startsWith('Подготовлены PNG'),true);statuses=[];eq(save(),true);eq(writes,1);eq(statuses[0].startsWith('Подготовлено проверенных строк'),true);
 consent.checked=false;const before=downloads;zipClick();eq(save(),false);eq(downloads,before);eq(alerts,1);
 return checks;
}
console.log('PASS: '+trainingExportResultRegression(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' training export result checks');
