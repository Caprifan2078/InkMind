const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing source');return source.slice(x,y)}
 function el(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],append(...items){for(const item of items){if(typeof item==='object'){item.parent=this;}this.children.push(item)}},replaceChildren(...items){this.children=[];this.append(...items)},remove(){if(this.parent)this.parent.children=this.parent.children.filter(x=>x!==this)},closest(){return null}}}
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
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' review scale and structure checks');
