/* Production review handlers with a simulated calibrated profile and DOM. */
const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 function range(a,b){const x=source.indexOf(a),y=source.indexOf(b,x+a.length);if(x<0||y<0)throw Error('Missing source');return source.slice(x,y)}
 function el(tag,text='',cls=''){return {tag,textContent:text,cls,children:[],append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items}}}
 const btn=(text,fn)=>({...el('button',text),onclick:fn});
 let profile={calibration:{en:{},ru:{}}},hint={word:'hello'},confirmed=false,messages=[],insertions=0;
 const InkExemplarCore={wordLabel:(word,lang)=>(lang==='en'?/^[a-z]+$/u:/^[а-яё]+$/u).test(word.toLowerCase())?word.toLowerCase():null,personalHintValidated:()=>hint};
 const loadPersonalInk=()=>profile,confirm=()=>confirmed,status=x=>messages.push(x);
 const core=Function('el','btn','InkExemplarCore','loadPersonalInk','confirm','status',range('// BEGIN PERSONAL DISPLAY CASE','// BEGIN GUIDED INK PRACTICE')+range('function replaceReviewedLine(','function renderInkWordReview(')+';return {personalInkReview,applyReviewedLine}')(el,btn,InkExemplarCore,loadPersonalInk,confirm,status);
 const line={candidates:['hallo'],choice:0,strokes:[]},lines=[{candidates:['first']},line,{candidates:['last']}];
 const raw=JSON.stringify(lines);
 const area={value:'first\nhallo\nlast',dataset:{},focus(){},setSelectionRange(a,b){this.selection=[a,b]}};
 const review=core.personalInkReview(line,'en-US',word=>{const ok=core.applyReviewedLine(area,lines,1,word);if(ok)insertions++;return ok});
 eq(review.children.length,2);
 review.children[0].onclick();eq(review.children.length,3);eq(area.value,'first\nhallo\nlast');eq(insertions,0);
 area.value='edited first\nhallo\nedited last';review.children[2].onclick();eq(area.value,'edited first\nhello\nedited last');eq(insertions,1);eq(area.dataset.edited,'1');eq(area.selection.join(','),'13,18');eq(JSON.stringify(lines),raw);eq(review.children.length,2);
 area.value='first\nmanual\nlast';review.children[0].onclick();review.children[2].onclick();eq(area.value,'first\nmanual\nlast');eq(insertions,1);
 confirmed=true;review.children[2].onclick();eq(area.value,'first\nhello\nlast');eq(insertions,2);
 review.children[0].onclick();profile={calibration:{en:{},ru:{}}};review.children[2].onclick();eq(insertions,2);eq(review.children.length,2);
 review.children[0].onclick();area.value='first\nmanual\nextra\nlast';review.children[2].onclick();eq(insertions,2);eq(area.value,'first\nmanual\nextra\nlast');
 hint={word:'hallo'};review.children[0].onclick();eq(review.children.length,2);
 hint={word:'two words'};review.children[0].onclick();eq(review.children.length,2);
 profile={calibration:{en:null,ru:null}};review.children[0].onclick();eq(review.children.length,2);
 profile={calibration:{en:{},ru:{}}};hint={word:'hello'};let recovered='';const failed=core.personalInkReview({candidates:[],strokes:[]},'EN-us',word=>{recovered=word;return true});
 failed.children[0].onclick();eq(recovered,'');failed.children[2].onclick();eq(recovered,'hello');
 eq(core.personalInkReview({candidates:['two words']},'en').children.length,0);eq(core.personalInkReview(line,'enochian').children.length,0);
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' personal hint insertion checks');
