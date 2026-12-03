const fs=require('node:fs');
async function run(source){
 const assert=(condition,label)=>{if(!condition)throw Error(label)};
 const extract=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x+a.length);assert(x>=0&&y>x,'Missing '+a);return source.slice(x,y)};
 const merge=Function(extract('function mergeInkCandidates(', 'function retryInkWithoutContext(')+';return mergeInkCandidates')();
 const audio=Function(extract('const AudioCapture =', 'const audioCapture =')+';return AudioCapture')();
 let checks=0;const eq=(a,b,label)=>{assert(JSON.stringify(a)===JSON.stringify(b),label);checks++};
 eq(merge(['  ёлка','е\u0308лка','ёлка','hello  world'],['hello world','ёлки','hello\nworld']),['  ёлка','hello  world','ёлки','hello\nworld'],'Canonical alternatives and original text');
 eq(merge(['мама','Мама','мама!','мама?'],['мама']),['мама','Мама','мама!','мама?'],'Do not collapse case or punctuation');
 eq(merge(Array.from({length:10000},(_,i)=>'word'+' '.repeat(i%100+1)+'test'),['distinct']),['word test','distinct'],'Repeated variants must not starve alternatives');
 eq(merge([null,1,'', '  '],['ok']),['ok'],'Ignore malformed candidates');
 eq(merge(Array.from({length:30},(_,i)=>String(i)),[]).length,10,'Bound alternatives');
 let pending=[],phases=[],notices=[],stopped=[],started=[],commits=[],timers=new Map(),seq=0;
 const c=audio.create({getStream:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),makeRecorder:stream=>({state:'inactive',start(){this.state='recording';started.push(stream.id)},stop(){this.state='inactive';this.onstop()}}),encode:async()=>'',commit:async(...a)=>commits.push(a),exists:()=>true,update:p=>phases.push(p),notice:m=>notices.push(m),schedule:fn=>{timers.set(++seq,fn);return seq},cancelTimer:i=>timers.delete(i)});
 const stream=id=>({id,getTracks:()=>[{stop:()=>stopped.push(id)}]});
 const a=c.toggle({id:'first'});eq(c.phase(),'permission','Permission pending');await c.toggle({id:'first'});eq(c.phase(),'idle','Cancel permission');eq(timers.size,0,'Cancel deadline');
 const b=c.toggle({id:'second'});pending[0].resolve(stream('first'));await a;eq(stopped,['first'],'Late permission releases old stream');eq(c.phase(),'permission','Old callback cannot affect new request');eq(started,[],'Canceled request never records');
 pending[1].resolve(stream('second'));await b;eq(c.phase(),'recording','New recording works');eq(started,['second'],'Only current stream records');await c.toggle({});eq(c.phase(),'idle','Stop current recording');eq(stopped,['first','second'],'Both streams released');eq(commits,[],'Empty recording not committed');
 const d=c.toggle({});await c.toggle({});pending[2].reject(Error('denied late'));await d;eq(c.phase(),'idle','Late rejection ignored');eq(timers.size,0,'No orphan deadlines');
 // Repeated permission cancellation with out-of-order late resolutions.
 for(let i=0;i<500;i++){const x=c.toggle({id:i});await c.toggle({id:i});pending.at(-1).resolve(stream(i));await x;eq(c.phase(),'idle','Cycle '+i);}
 eq(started,['second'],'Stress: no abandoned recorder started');eq(stopped.length,502,'Stress: all streams released');eq(timers.size,0,'Stress: no leaked timers');
 assert(source.includes("b.disabled=['stopping','saving'].includes(phase)")&&source.includes('Отменить запрос микрофона'),'Cancellation must be reachable and accessible');checks++;
 return checks;
}
run(fs.readFileSync('app/src/main/assets/index.html','utf8')).then(n=>console.log('PASS: '+n+' recognition and microphone lifecycle assertions')).catch(e=>{console.error(e);process.exitCode=1;});
