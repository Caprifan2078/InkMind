const fs=require('node:fs');
function run(source){
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));n++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing production code');return source.slice(x,y)}
 function el(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],attrs:{},append(...items){this.children.push(...items)},setAttribute(k,v){this.attrs[k]=v}}}
 const btn=(text,fn)=>({...el('button',text),onclick:fn});
 const api=Function('el','btn',range('// BEGIN INK WORD REVIEW','// END INK WORD REVIEW')+range('// BEGIN REVIEW PRIORITY','// END REVIEW PRIORITY')+';return {inkReviewPriority,inkReviewNavigation}')(el,btn);
 const lines=[{candidates:['good']},{candidates:['word','ward'],consensus:{passes:2,agreement:false}},{candidates:[]},{candidates:['150 рублей','15 рублей'],consensus:{passes:3,agreement:false}},{candidates:['same'],consensus:{passes:2,agreement:true}},{candidates:['second','section'],consensus:{passes:1,agreement:false}}];
 const raw=JSON.stringify(lines),r=api.inkReviewPriority(lines);
 eq(JSON.stringify(r.items),JSON.stringify([{index:2,reason:'missing'},{index:3,reason:'critical'},{index:1,reason:'disputed'}]));
 eq(JSON.stringify(r.counts),JSON.stringify({missing:1,critical:1,disputed:1}));
 const opened=[],nav=api.inkReviewNavigation(lines,i=>opened.push(i)),button=nav.children.find(x=>x.tag==='button'),label=nav.children.find(x=>x.tag==='span');
 eq(opened.length,0);eq(label.attrs['aria-live'],'polite');
 for(let i=0;i<4;i++)button.onclick();eq(opened.join(','),'2,3,1,2');
 eq(label.textContent,'Фрагмент 3 · 1 из 3');eq(JSON.stringify(lines),raw);
 const quiet=api.inkReviewNavigation([{candidates:['correct']}],()=>{throw Error('Must not open')});eq(quiet.children.some(x=>x.tag==='button'),false);eq(quiet.children[0].textContent.includes('не гарантирует'),true);
 const many=Array.from({length:600},(_,i)=>i%3===0?{candidates:[]}:{candidates:['150','15']});
 const large=api.inkReviewPriority(many);eq(large.items.length,600);eq(large.counts.missing,200);eq(large.counts.critical,400);
 eq(source.includes('originalViews[index]'),true);eq(source.includes('view.scrollIntoView'),true);
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' review priority checks');
