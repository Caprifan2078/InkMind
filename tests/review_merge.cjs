const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8'),a=h.indexOf('function mergeReviewChoice('),b=h.indexOf('function showReview(',a);
assert(a>=0&&b>a);
const ctx=vm.createContext({});vm.runInContext(h.slice(a,b)+';this.merge=mergeReviewChoice;this.previous=recognitionPreviousText',ctx);
for(let i=0;i<5000;i++){
 const old=['А'+i,'B'+i,'C'+i],edited=[old[0]+'!',old[1],old[2]+'?'],after=[old[0],'новая'+i,old[2]];
 assert.equal(ctx.merge(edited.join('\n'),old.join('\n'),after.join('\n')),[edited[0],after[1],edited[2]].join('\n'));
 assert.equal(ctx.merge(edited.join('\n'),old.join('\n'),['X',old[1],old[2]].join('\n')),null);
}
assert.equal(ctx.merge('a\nb\nc','a\nb','a\nB'),null);
assert.equal(ctx.merge('a\nb','a\nb','a\nB\nC'),'a\nB\nC');
assert.equal(ctx.merge('a\nB','a\nb','a\nB'),'a\nB');
assert.equal(ctx.merge('edited','old','old'),'edited');
for(const mode of ['replace','append',undefined]){
 const history={previousText:'старый',accepted:'новый',applyMode:mode};
 const p={text:mode==='append'?'старый\nновый':'новый',recognitionHistory:[history]};
 assert.equal(ctx.previous(p),'старый');p.text+='!';assert.equal(ctx.previous(p),null);
}
assert.equal(ctx.previous({text:'новый',recognitionHistory:[{previousText:'',accepted:'новый',applyMode:'append'}]}),'');
assert.equal(ctx.previous({text:'x',recognitionHistory:[]}),null);
console.log('PASS 10000 paired merge/conflict assertions; multiline boundaries and safe history restoration');
