const fs=require('node:fs'),assert=require('node:assert/strict'),vm=require('node:vm');
const h=fs.readFileSync('app/src/main/assets/index.html','utf8');
const read=(a,b)=>{let i=h.indexOf(a),j=h.indexOf(b,i);assert(i>=0&&j>i);return h.slice(i,j)};
const ctx=vm.createContext({});
vm.runInContext(read('function parseDictionary(','function correctText(')+read('function learningPairs(','function showReview(')+';this.pairs=learningPairs;this.append=appendLearningRules;',ctx);
const json=x=>JSON.stringify(x),pairs=(a,b,l)=>json(ctx.pairs(a,b,l));
assert.equal(pairs('эканомика 2026','экономика 2026','ru'),json([['эканомика','экономика']]));
assert.equal(pairs('recieve a note','receive a note','en-US'),json([['recieve','receive']]));
assert.equal(pairs('Москва 2026','Масква 2026','ru'),'[]');
assert.equal(pairs('test 2026','test 2027','en'),'[]');
assert.equal(pairs('teh note','the book','en'),'[]');
assert.equal(pairs('teh note','the note!','en'),'[]');
assert.equal(pairs('teh\nnote','the note','en'),'[]');
assert.equal(pairs('teh\nteh','the\nten','en'),'[]');
assert.equal(pairs('teh','the','ru'),'[]');
assert.equal(pairs('teh','the','de'),'[]');
assert.equal(ctx.append('teh => tea',[['teh','the']]).added,0);
assert.equal(ctx.append('note => notes',[['teh','the']]).dictionary,'note => notes\nteh => the\n');
assert.equal(ctx.append('x'.repeat(150000),[['teh','the']]).added,0);
for(let i=0;i<5000;i++){
 assert.equal(pairs('teh '+i,'the '+i,'en'),json([['teh','the']]));
 assert.equal(pairs('teh '+i,'the '+(i+1),'en'),'[]');
}
console.log('PASS 10000 personalized dictionary candidate assertions, conflict, language, numeric and storage boundaries');
