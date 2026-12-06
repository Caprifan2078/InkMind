const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing source');return source.slice(x,y)}
 function el(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],append(...items){for(const item of items){if(typeof item==='object'){item.parent=this;}this.children.push(item)}},replaceChildren(...items){this.children=[];this.append(...items)},remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)},closest(){return null},setAttribute(k,v){this[k]=v}}}
 const btn=(text,fn)=>({...el('button',text),onclick:fn});
 const document={createTextNode:text=>({tag:'#text',textContent:text})};
 const api=Function('el','btn','document',range('// BEGIN INK WORD REVIEW','// END INK WORD REVIEW')+range('function renderInkWordReview(','// BEGIN VERIFIED INK EXPORT')+';return {inkReviewMarks,inkReviewIssues,renderInkWordReview}')(el,btn,document);
 const original='Цена 150 рублей', lines=[{candidates:[original,'Цена 15 рублей']},{candidates:['итог','вывод']}];
 eq(api.inkReviewIssues(original+'\nитог',lines).length,1);
 eq(api.inkReviewIssues(original,lines).length,0);
 eq(api.inkReviewIssues(original+'\nитог\nновая',lines).length,0);
 const english=[{candidates:['brown fox','black fox']},{candidates:['last']}];
 eq(api.inkReviewMarks('brown fox\nlast',english,[]).length,1);
 eq(api.inkReviewMarks('brown fox',english,[]).length,0);
 eq(api.inkReviewMarks('brown fox',english,[['brown','green']]).length,1);
 const many=Array.from({length:600},()=>({candidates:[original,'Цена 15 рублей']}));
 const area={value:many.map(()=>original).join('\n')},holder=el('div');
 api.renderInkWordReview(holder,area,many,[],()=>{});
 const warning=holder.children.find(x=>x.tag==='details');
 eq(warning.children.filter(x=>x.tag==='div').length,40);
 for(let i=1;i<15;i++){const more=warning.children.find(x=>x.tag==='button');eq(!!more,true);more.onclick();eq(warning.children.filter(x=>x.tag==='div').length,40*(i+1))}
 eq(warning.children.some(x=>x.tag==='button'),false);
 eq(area.value.split('\n').length,600);
 const changed=el('div');api.renderInkWordReview(changed,{value:original},lines,[],()=>{});
 eq(changed.children.some(x=>x.textContent.includes('Количество строк изменено')),true);
 eq(changed.children.some(x=>x.tag==='details'),false);
 const suggestArea={value:'brown fox',focus(){},setSelectionRange(a,b){this.selection=[a,b]}},suggestHolder=el('div');let applied=0;
 api.renderInkWordReview(suggestHolder,suggestArea,[{candidates:['brown fox','black fox']}],[],()=>applied++);
 const choice=suggestHolder.children.find(x=>x.cls==='bar ink-visible-suggestions');eq(!!choice,true);const replacement=choice.children.find(x=>x.tag==='button'&&x.textContent==='black');eq(!!replacement,true);replacement.onclick();eq(suggestArea.value,'black fox');eq(applied,1);eq(suggestArea.selection.join(','),'0,5');replacement.onclick();eq(applied,1);

 const hugeArea={value:Array.from({length:600},(_,i)=>'🙂 '+i+' brown fox').join('\n'),focus(){},setSelectionRange(a,b){this.selection=[a,b]}},hugeHolder=el('div');let largeEdits=0;
 const largeOriginal=hugeArea.value;
 api.renderInkWordReview(hugeHolder,hugeArea,[],[['brown','black']],()=>largeEdits++);
 const nav=hugeHolder.children.find(x=>x.cls==='bar ink-review-pages'),preview=hugeHolder.children.find(x=>x.cls==='ink-review-preview'),suggestions=hugeHolder.children.find(x=>x.cls==='bar ink-visible-suggestions');
 eq(!!nav,true);const [prev,pos,next]=nav.children;
 eq(prev.disabled,true);eq(pos['aria-live'],'polite');
 const oldChoice=suggestions.children.find(x=>x.tag==='button'&&x.textContent==='black');
 for(let p=0;p<15;p++){eq(preview.children.filter(x=>x.tag==='button').length,40);eq(pos.textContent,(p*40+1)+'–'+((p+1)*40)+' из 600');if(p<14)next.onclick()}
 eq(next.disabled,true);oldChoice.onclick();eq(largeEdits,0);eq(hugeArea.value,largeOriginal);
 prev.onclick();eq(pos.textContent,'521–560 из 600');next.onclick();eq(pos.textContent,'561–600 из 600');
 const lastWord=preview.children.filter(x=>x.tag==='button').at(-1);lastWord.onclick();suggestions.children.find(x=>x.tag==='button'&&x.textContent==='black').onclick();
 eq(largeEdits,1);const expected=largeOriginal.lastIndexOf('brown');eq(hugeArea.selection.join(','),expected+','+(expected+5));eq(hugeArea.value,largeOriginal.slice(0,expected)+'black'+largeOriginal.slice(expected+5));
 prev.onclick();eq(pos.textContent,'561–600 из 600');
 const staleWord=lastWord,staleText=hugeArea.value;
 api.renderInkWordReview(hugeHolder,hugeArea,[],[['brown','black']],()=>largeEdits++);
 const newNav=hugeHolder.children.find(x=>x.cls==='bar ink-review-pages');eq(newNav.children[1].textContent,'561–599 из 599');
 hugeArea.value=largeOriginal;staleWord.onclick();eq(largeEdits,1);eq(hugeArea.value,largeOriginal);hugeArea.value=staleText;

 const sparse={value:'brown '+'x'.repeat(100000)+' brown'},sparseHolder=el('div');
 api.renderInkWordReview(sparseHolder,sparse,[],[['brown','black']],()=>{});
 const excerpt=sparseHolder.children.find(x=>x.cls==='ink-review-preview');eq(excerpt.children.filter(x=>x.tag==='button').length,2);eq(excerpt.children.filter(x=>x.tag==='#text').map(x=>x.textContent).join('').length<300,true);eq(sparse.value.length,100012);

 const two={value:'brown fox',focus(){},setSelectionRange(a,b){this.selection=[a,b]}},twoHolder=el('div');let edits=0;
 for(let i=0;i<1000;i++){
  two.value='brown fox';
  api.renderInkWordReview(twoHolder,two,[],[['brown','black'],['fox','wolf']],()=>edits++);
  const words=twoHolder.children.find(x=>x.cls==='ink-review-preview').children.filter(x=>x.tag==='button');
  const controls=twoHolder.children.find(x=>x.cls==='bar ink-visible-suggestions');
  const firstOption=controls.children.find(x=>x.textContent==='black');
  eq(words[0]['aria-pressed'],'true');eq(words[1]['aria-pressed'],'false');eq(words[0]['aria-label'].includes('brown'),true);
  words[1].onclick();eq(words[0]['aria-pressed'],'false');eq(words[1]['aria-pressed'],'true');
  firstOption.onclick();eq(two.value,'brown fox');eq(edits,i);
  const oldOption=controls.children.find(x=>x.textContent==='wolf');
  controls.children.find(x=>x.textContent==='Оставить как есть').onclick();oldOption.onclick();
  eq(two.value,'brown fox');eq(words[1]['aria-pressed'],'false');eq(edits,i);
  words[1].onclick();controls.children.find(x=>x.textContent==='wolf').onclick();
  eq(two.value,'brown wolf');eq(edits,i+1);eq(two.selection.join(','),'6,10');
 }
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' review scale and structure checks');
