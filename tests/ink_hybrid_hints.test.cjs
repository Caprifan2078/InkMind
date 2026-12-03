/* Actual production hybrid rule plus controlled UI adapter. */
const fs=require('node:fs');
function run(source){
 let n=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));n++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing production code');return source.slice(x,y)}
 function el(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items}}}
 const btn=(text,fn)=>({...el('button',text),onclick:fn});
 let ranked=[{word:'мама',distance:.01},{word:'рама',distance:.03}],descriptor=true;
 const core={wordLabel:(v,l)=>typeof v==='string'&&/^[а-яё]+$/iu.test(v)?v.toLowerCase():null,descriptor:()=>descriptor?{}:null,compactFeatures:x=>x,rank:()=>ranked,personalHintValidated:()=>null};
 let profile={items:[{language:'ru',word:'мама'},{language:'ru',word:'мама'},{language:'ru',word:'рама'}],calibration:{ru:null,en:null}};
 const api=Function('el','btn','InkExemplarCore','loadPersonalInk',range('// BEGIN PERSONAL DISPLAY CASE','// BEGIN GUIDED INK PRACTICE')+';return {candidatePersonalHint,personalInkReview}')(el,btn,core,()=>profile);
 const line={candidates:['Рама','Мама','Папа'],choice:0,strokes:[]};
 const hint=(p=profile,l=line,lang='ru',primary='Рама')=>api.candidatePersonalHint(core,p,l,lang,primary);
 eq(hint().word,'Мама');eq(hint().distance,.01);
 eq(hint(profile,line,'en'),null);eq(hint(profile,line,'ru',''),null);eq(hint(profile,line,'ru','150'),null);
 eq(hint(profile,{...line,candidates:['Рама','Папа']}),null);
 eq(hint(profile,line,'ru','Мама'),null);
 eq(hint({...profile,items:profile.items.slice(1)}),null);
 eq(hint({...profile,items:profile.items.slice(0,2)}),null);
 ranked=[{word:'мама',distance:.0251}];eq(hint(),null);
 ranked=[{word:'мама',distance:.01},{word:'рама',distance:.011}];eq(hint(),null);
 ranked=[{word:'мама',distance:.025}];eq(hint().word,'Мама');
 descriptor=false;eq(hint(),null);descriptor=true;
 ranked=[{word:'мама',distance:.01},{word:'рама',distance:.03}];
 let applied=[];const before=JSON.stringify(line),ui=api.personalInkReview(line,'ru-RU',w=>{applied.push(w);return true});
 ui.children[0].onclick();eq(applied.length,0);eq(ui.children.length,3);eq(ui.children[1].textContent.includes('Экспериментальная'),true);
 eq(JSON.stringify(line),before);ui.children[2].onclick();eq(applied.join(','),'Мама');
 ui.children[0].onclick();line.choice=2;ui.children[2].onclick();eq(applied.length,1);eq(ui.children.length,2);
 ui.children[0].onclick();eq(ui.children.length,3);ui.children[2].onclick();eq(applied.join(','),'Мама,Мама');
 ui.children[0].onclick();profile={...profile};ui.children[2].onclick();eq(applied.length,2);
 const production=Function(range('// BEGIN PERSONAL INK CORE','// END PERSONAL INK CORE')+';return InkExemplarCore')();
 const shape=[[[0,0],[10,0],[10,10]],[[5,-2]]],other=[[[0,0],[0,20],[5,20]],[[10,2]]];
 const jitter=shape.map(st=>st.map(([x,y],i)=>[x+i*.12,y+i*.25]));
 const trained=production.learnPersonal(null,[{text:'мама',strokes:shape},{text:'мама',strokes:jitter},{text:'рама',strokes:other}],'ru').profile;
 const actual=api.candidatePersonalHint(production,trained,{...line,strokes:shape},'ru','Рама');
 eq(actual?.word,'Мама');eq(trained.calibration.ru,null);
 return n;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' constrained personal hint checks');
