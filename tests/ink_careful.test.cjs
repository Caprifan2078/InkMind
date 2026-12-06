const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=fs.readFileSync('app/src/main/assets/index.html','utf8');
const range=(start,end)=>{
  const a=source.indexOf(start),b=source.indexOf(end,a+start.length);
  assert(a>=0&&b>a);return source.slice(a,b);
};
const bounds=source.match(/^function inkBounds\(s\).*$/m)[0];
const median=source.match(/^function median\(a\).*$/m)[0];
const segment=range('function inkColumnSplit(', '// Deliberately conservative:');
const helpers=range('function recognitionContext(', 'function nextRecognition(');
const learning=range('function learnedInkPairs(', 'const commonRules=');
const review=range('// BEGIN INK WORD REVIEW','// END INK WORD REVIEW');
for(const script of source.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/gi)) new vm.Script(script[1]);
const api=vm.runInNewContext(bounds+'\n'+median+'\n'+segment+'\n'+helpers+'\n'+learning+'\n'+review+'\n({segmentInk,recognitionContext,mergeInkCandidates,retryInkWithoutContext,deskewInk,learnedInkPairs,learnedInkBatchPairs,inkReviewMarks})');
const p=(x,y)=>({tool:'pen',points:[[x,y,0],[x+10,y+20,10]]});
const sloping=[p(0,0),p(12,21),p(24,22)];
assert.equal(api.segmentInk(sloping,'lines').length,2);
assert.equal(api.segmentInk(sloping,'careful').length,1);
assert.deepEqual(Array.from(api.segmentInk(sloping,'careful')[0].strokes),sloping);
const separate=[p(0,0),p(12,0),p(0,28),p(12,28)];
assert.equal(api.segmentInk(separate,'careful').length,2);
assert.equal(api.segmentInk([],'careful').length,0);
assert.equal(api.recognitionContext([{candidates:['первая']},{error:'timeout',candidates:[]}],2),'');
assert.equal(api.recognitionContext([{candidates:['первая']},{error:'timeout'},{candidates:['новая']}],3),'новая');
assert.equal(api.recognitionContext([{candidates:['один']},{candidates:['два']}],2),'один\nдва');
// Disagreement and uncertain column layout must not contaminate the next line.
for(const [rows,end,expected] of [[[{"candidates":["ошибочная строка"],"consensus":{"passes":2,"agreement":false}}],1,""],[[{"candidates":["проверено"],"consensus":{"passes":2,"agreement":true}},{"candidates":["ошибочная строка"],"consensus":{"passes":2,"agreement":false}}],2,""],[[{"candidates":["ошибочная строка"],"consensus":{"passes":2,"agreement":false}},{"candidates":["проверено"],"consensus":{"passes":2,"agreement":true}}],2,"проверено"],[[{"candidates":["проверено"],"consensus":{"passes":2,"agreement":true}},{"candidates":["проверено"],"consensus":{"passes":2,"agreement":true}}],2,"проверено\nпроверено"],[[{"candidates":["первая"],"layoutWarning":true}],1,""],[[{"candidates":["один"],"column":1},{"column":2}],1,""],[[{"candidates":["обычная"]}],1,"обычная"]])assert.equal(api.recognitionContext(rows,end),expected);
console.log('PASS: 7 context isolation checks; disagreement remains a review signal, not calibrated confidence');
assert.equal(api.recognitionContext([{candidates:['длинная строка из нескольких слов']}],1).length,20);
assert.deepEqual(Array.from(api.mergeInkCandidates(['мама','мама'],['мама','рама',''])),['мама','рама']);
assert.equal(api.mergeInkCandidates(Array.from({length:12},(_,i)=>String(i)),[]).length,10);
assert.equal(api.retryInkWithoutContext('careful','контекст',false,true,['слово']),true);
assert.equal(api.retryInkWithoutContext('careful','контекст',true,true,[]),false);
assert.equal(api.retryInkWithoutContext('lines','контекст',false,true,[]),false);
assert.equal(api.retryInkWithoutContext('careful','',false,true,[]),false);
assert.equal(api.retryInkWithoutContext('careful','контекст',false,false,[]),false);
const tilted=Array.from({length:6},(_,i)=>p(i*25,i*5));
const original=JSON.stringify(tilted),fixed=api.deskewInk({strokes:tilted});
assert.ok(fixed);
assert.equal(JSON.stringify(tilted),original);
assert.equal(fixed.length,tilted.length);
assert.equal(fixed[0].points[1][2],tilted[0].points[1][2]);
assert.ok(Math.abs(fixed[0].points[0][1]-fixed[5].points[0][1])<1e-8);
assert.equal(api.deskewInk({strokes:Array.from({length:6},(_,i)=>p(i*25,0))}),null);
assert.equal(api.deskewInk({strokes:[p(0,0)]}),null);
assert.equal(api.retryInkWithoutContext('careful','',false,true,[],true),true);
assert.equal(api.retryInkWithoutContext('careful','',true,true,[],true),false);
const pairs=(a,b)=>JSON.parse(JSON.stringify(api.learnedInkPairs(a,b)));
assert.deepEqual(pairs('эканомика','экономика'),[['эканомика','экономика']]);
assert.deepEqual(pairs('пять 2024','пять 2025'),[]);
assert.deepEqual(pairs('мама','Мама'),[]);
assert.deepEqual(pairs('мама','мама дома'),[]);
assert.deepEqual(pairs('мама мама','рама дама'),[]);
for(const [raw,accepted] of [['мама мама','мама рама'],['Мама мама','Рама мама'],['mother-in-law','mather-in-law'],['some_word','same_word'],['мама\nмама дома','рама\nмама'],["they're","their're"]]){
 assert.deepEqual(pairs(raw,accepted),[],'unsafe learned correction: '+raw);
}
assert.deepEqual(pairs('мама мама','рама рама'),[['мама','рама']]);
const batchPairs=records=>JSON.parse(JSON.stringify(api.learnedInkBatchPairs(records)));
const edited={raw:'мама',accepted:'рама',edited:true};
assert.deepEqual(batchPairs([edited,{raw:'мама',accepted:'мама',edited:false}]),[]);
assert.deepEqual(batchPairs([edited,{raw:'Мама',accepted:'Дама',edited:true}]),[]);
assert.deepEqual(batchPairs([edited,edited]),[['мама','рама']]);
assert.deepEqual(batchPairs([edited,{raw:'мама',accepted:'мама\nдома',edited:true}]),[]);
assert.deepEqual(batchPairs([{...edited,edited:false}]),[]);
assert.ok(source.includes('learnedInkBatchPairs(fields.filter(f=>f.enabled.checked)'));
// Known rules must not consume the limited batch of new suggestions.
const learningRecords=n=>Array.from({length:n},(_,i)=>{
 const prefix='word'+String.fromCharCode(97+Math.floor(i/26)%26,97+i%26);
 return {raw:prefix+'x',accepted:prefix+'y',edited:true};
});
const verifyLearningCapacity=(knownCount,total,capacity)=>{
 const records=learningRecords(total),known=new Map(records.slice(0,knownCount).map(r=>[r.raw,r.accepted]));
 const expected=records.slice(knownCount,knownCount+Math.max(0,Math.min(30,capacity))).map(r=>[r.raw,r.accepted]);
 assert.deepEqual(JSON.parse(JSON.stringify(api.learnedInkBatchPairs(records,known,capacity))),expected);
};
for(const [known,total,capacity] of [[30,60,40],[29,60,40],[60,70,4],[0,40,0],[0,40,40]])verifyLearningCapacity(known,total,capacity);
for(let i=0;i<1000;i++){
 const total=35+i%80;
 verifyLearningCapacity(i%(total+1),total,i%51-5);
}
const learningConflict=learningRecords(40);
const existingLearning=new Map(learningConflict.slice(0,30).map(r=>[r.raw,r.accepted]));
learningConflict.push({raw:learningConflict[30].raw,accepted:learningConflict[30].raw,edited:false});
const remainingLearning=api.learnedInkBatchPairs(learningConflict,existingLearning,30);
assert.equal(remainingLearning.length,9);
assert.ok(!remainingLearning.some(([x])=>x===learningConflict[30].raw));
assert.ok(source.includes('edited:!!f.area.dataset.edited})),known,1000-existing.length)'));
console.log('PASS: 1000 correction capacity scenarios and conflict preservation');

const foldedCases=[
 ['Мама','Рама','мама','дама'],
 ['мама','рама','МАМА','ДАМА'],
 ['МАМА','РАМА','Мама','Рама'],
 ['cafe','case','CAFE','CAVE'],
 ['cafe','case','Cafe','Case']
];
for(const [raw,accepted,existing,target] of foldedCases){
 assert.deepEqual(JSON.parse(JSON.stringify(api.learnedInkBatchPairs([{raw,accepted,edited:true}],new Map([[existing,target]])))),[]);
}
for(let i=0;i<1000;i++){
 const records=learningRecords(40),known=new Map(records.slice(0,10).map(r=>[r.raw.toUpperCase(),r.accepted.toUpperCase()]));
 const input=records.map((r,j)=>j%2?{raw:r.raw[0].toUpperCase()+r.raw.slice(1),accepted:r.accepted[0].toUpperCase()+r.accepted.slice(1),edited:true}:r);
 const got=JSON.parse(JSON.stringify(api.learnedInkBatchPairs(input,known,30)));
 assert.deepEqual(got,input.slice(10).map(r=>[r.raw,r.accepted]));
}
console.log('PASS: 1005 existing dictionary case-variant scenarios');

const chain=(raw,accepted)=>({raw,accepted,edited:true});
const chainCases=[
 [[chain('рама','дама')],new Map([['мама','рама']]),[]],
 [[chain('мама','рама')],new Map([['рама','дама']]),[]],
 [[chain('мама','рама'),chain('рама','мама')],new Map(),[]],
 [[chain('мама','рама'),chain('рама','дама')],new Map(),[]],
 [[chain('Мама','Рама'),chain('рама','дама')],new Map(),[]],
 [[chain('ёлка','палка'),chain('е\u0308лка','е\u0308лка')],new Map(),[]],
 [[chain('мама','рама'),chain('эканомика','экономика')],new Map(),[['мама','рама'],['эканомика','экономика']]],
 [[chain('мама','рама'),chain('дама','рама')],new Map(),[['мама','рама'],['дама','рама']]],
 [[chain('рама','дама'),chain('эканомика','экономика')],new Map([['мама','рама']]),[['эканомика','экономика']]]
];
for(const [records,known,expected] of chainCases)assert.deepEqual(JSON.parse(JSON.stringify(api.learnedInkBatchPairs(records,known))),expected);
for(let i=0;i<1000;i++){
 const records=learningRecords(40),known=new Map([['мама','рама']]);
 const unsafe=[chain('рама','дама'),chain('cafe','case'),chain('case','cave')];
 const mixed=i%2?[...unsafe,...records]:[...records,...unsafe];
 assert.deepEqual(JSON.parse(JSON.stringify(api.learnedInkBatchPairs(mixed,known,30))),records.slice(0,30).map(r=>[r.raw,r.accepted]));
}
console.log('PASS: 1009 dictionary chain, cycle and normalized evidence scenarios');





assert.deepEqual(pairs('mama','мама'),[]);
assert.deepEqual(pairs('мама','университет'),[]);
assert.deepEqual(pairs('мама\nдома','рама'),[]);
console.log('PASS: 32 regression assertions and embedded JS syntax (not handwriting accuracy)');

const marks=(text,lines,rules=[])=>JSON.parse(JSON.stringify(api.inkReviewMarks(text,lines,rules)));
assert.deepEqual(marks('Я пишу превет.',[{candidates:['Я пишу превет.','Я пишу привет.']}],[['превет','привет']]),[{kind:'spelling',options:['привет'],word:'превет',start:7,end:13}]);
assert.deepEqual(marks('мама мыла раму',[{candidates:['мама мыла раму','мама мыла рану']}]),[{kind:'uncertain',options:['рану'],word:'раму',start:10,end:14}]);
assert.deepEqual(marks('The quick fox',[{candidates:['The quick fox','The quick box']}]),[{kind:'uncertain',options:['box'],word:'fox',start:10,end:13}]);
assert.deepEqual(marks('I fixed it',[{candidates:['I missed it','I kissed it']}]),[]);
assert.deepEqual(marks('мама мыла раму',[{candidates:['мама мыла раму','совсем другое слово']}]),[]);
assert.deepEqual(marks('мама\nпревет',[],[['превет','привет']]),[{kind:'spelling',options:['привет'],word:'превет',start:5,end:11}]);
assert.deepEqual(marks('hello hello',[{candidates:['hello hello','hello cello']}]),[{kind:'uncertain',options:['cello'],word:'hello',start:6,end:11}]);
assert.deepEqual(marks('2026',[],[['2026','2025']]),[]);
for(const text of ['превет12','12превет','превет_код','превет₂','превет１２','превет‑слово','превет‐слово']){
 assert.deepEqual(marks(text,[],[['превет','привет']]),[],'protected identifier '+text);
}
assert.deepEqual(marks('B12',[{candidates:['B12','D12']}]),[]);
assert.deepEqual(marks('B12',[{candidates:['B12','B13']}]),[]);
assert.deepEqual(marks('some_word',[],[['some','same']]),[]);
assert.deepEqual(marks('превет!',[],[['превет','привет']]),[{kind:'spelling',options:['привет'],word:'превет',start:0,end:6}]);

assert.deepEqual(marks('мама',[{candidates:['мама','Мама']}]),[]);
assert.deepEqual(marks('мама',[{candidates:['рама','мама'],choice:1}]),[{kind:'uncertain',options:['рама'],word:'мама',start:0,end:4}]);
console.log('PASS: 10 word review assertions (Russian and English, no actual accuracy claim)');

const reader=vm.runInNewContext(range('// BEGIN READ ONLY INK','// END READ ONLY INK')+'\n({inkReaderIndex,inkReaderScale,inkReaderStep,inkReaderFitScale,inkReaderSize})');
assert.equal(reader.inkReaderIndex(-1,5),0);
assert.equal(reader.inkReaderIndex(8,5),4);
assert.equal(reader.inkReaderIndex(2,5),2);
assert.equal(reader.inkReaderIndex(NaN,5),0);
assert.equal(reader.inkReaderIndex(3,0),0);
assert.equal(reader.inkReaderScale(0),.15);
assert.equal(reader.inkReaderScale(9),5);
assert.equal(reader.inkReaderScale(NaN),1);
assert.equal(reader.inkReaderScale(1.25),1.25);
for(const z of [.001,.04,.15,.25,1,4.9,5]){
 assert.ok(reader.inkReaderStep(z,-.25)<=z,'Zoom-out must not enlarge');
 assert.ok(reader.inkReaderStep(z,.25)>=z,'Zoom-in must not shrink');
}
assert.equal(reader.inkReaderStep(.04,-.25),.04);
assert.equal(reader.inkReaderStep(.15,-.25),.15);
assert.equal(reader.inkReaderStep(1,-.25),.75);
assert.equal(reader.inkReaderStep(5,.25),5);
assert.equal(reader.inkReaderFitScale(.04),.04);
assert.equal(reader.inkReaderFitScale(2),1);
assert.equal(reader.inkReaderFitScale(NaN),1);
assert.equal(reader.inkReaderFitScale(0),1);
for(const [available,height,w,h] of [[1000,400,400,4000],[600,500,800,1000],[600,1000,800,1000],[1000,400,800,1000]]){
 const base=available/w,z=reader.inkReaderFitScale(height/(h*base));
 assert.ok(Math.round(h*base*z)<=height&&Math.round(available*z)<=available,'Fit entire page must fit both dimensions');
}
assert.ok(reader.inkReaderScale(.04)>.04,'Manual zoom retains its minimum');
const big=reader.inkReaderSize(3200,2500,3);
assert.ok(big.w*big.h<=4000000);
assert.ok(Math.abs(big.w/big.h-3200/2500)<.002);
assert.equal(reader.inkReaderSize(800,1000,1).w,800);
for(const args of [[1,1e15,3],[1e15,1,3],[800,100000,2],[800,1000,1],[3200,2500,3],[0,100,2],[NaN,100,1],[800,1000,NaN],[1e308,1e308,2]]){
 const pixels=reader.inkReaderSize(...args);
 assert.ok(Number.isInteger(pixels.w)&&Number.isInteger(pixels.h)&&pixels.w>=1&&pixels.h>=1&&pixels.w<=8192&&pixels.h<=8192&&pixels.w*pixels.h<=4000000);
}

const viewer=range('let inkReaderState=null','function renderBook(){');
assert.ok(!/\b(?:changed|save|goto|pushHistory|appendPen|erase)\s*\(/.test(viewer),'Reader must not mutate editor or save history');
assert.ok(viewer.includes('paintInk(x,p.strokes||[])'));
assert.ok(viewer.includes('gen!==inkReaderGeneration'));
assert.ok(viewer.includes("r.mode==='page'?inkReaderFitScale(height/(h*base))"));
assert.ok(viewer.includes('c.width=1;c.height=1'));
assert.ok(viewer.includes("$('inkReaderMinus').disabled=z<=.15"));
assert.ok(viewer.includes('if(next===inkReaderState.zoom)return'));
assert.ok(source.includes('id="inkReader"'));
console.log('PASS: reader geometry, full-page fit and structural safety assertions (not UI device test)');

const sample=vm.runInNewContext(range('// BEGIN VERIFIED INK EXPORT','// END VERIFIED INK EXPORT')+'\nverifiedInkSample');
const sourceLine={strokes:[{tool:'pen',points:[[20,30,1000,.4],[30,40,1010,.6]]},{tool:'pen',points:[[40,25,1005],[45,20,1030]]},{tool:'marker',points:[[0,0,0]]}]};
const snapshot=JSON.stringify(sourceLine);
const rec=sample(sourceLine,'привет','ru','messy','writer_1','id1');
assert.equal(rec.kind,'human');
assert.equal(rec.text,'привет');
assert.equal(rec.writer_id,'writer_1');
assert.equal(rec.stroke_boundaries,'recorded');
assert.equal(rec.strokes.length,2);
assert.deepEqual(JSON.parse(JSON.stringify(rec.strokes)),[[[4,14,0],[14,24,10]],[[24,9,10],[29,4,30]]]);
assert.equal(rec.width,33);
assert.equal(rec.height,28);
assert.equal(JSON.stringify(sourceLine),snapshot);
assert.equal(sample(sourceLine,'hello','en','unknown','anon','id2').language,'en');
assert.throws(()=>sample(sourceLine,'','ru','messy','anon','id'));
assert.throws(()=>sample(sourceLine,'one\ntwo','en','messy','anon','id'));
assert.throws(()=>sample(sourceLine,'слово','ru','other','anon','id'));
assert.throws(()=>sample(sourceLine,'слово','ru','messy','email@example.com','id'));
assert.throws(()=>sample({strokes:[]},'слово','ru','messy','anon','id'));
assert.throws(()=>sample({strokes:[{tool:'pen',points:[[0,0,NaN]]}]},'слово','ru','messy','anon','id'));
assert.ok(!JSON.stringify(rec).includes('0.4'));
assert.ok(source.includes('id="trainingExport"'));
console.log('PASS: 18 verified export assertions; no automatic labels, no source modification');

const local=vm.runInNewContext(range('function localLineInk(', 'function nextRecognition(')+'\nlocalLineInk');
const originalLine={width:800,height:50,strokes:[{tool:'pen',points:[[100,240,1000,.4],[140,260,1020,.6]]},{tool:'pen',points:[[120,232,1030,.5]]}]};
const beforeLocal=JSON.stringify(originalLine),cropped=local(originalLine);
assert.equal(JSON.stringify(originalLine),beforeLocal);
assert.equal(cropped.strokes.length,2);
assert.equal(cropped.width,44);
assert.equal(cropped.height,32);
assert.deepEqual(JSON.parse(JSON.stringify(cropped.strokes[0].points[0])),[2,10,1000,.4]);
assert.deepEqual(JSON.parse(JSON.stringify(cropped.strokes[1].points[0])),[22,2,1030,.5]);
assert.equal(local({strokes:[]}),null);
assert.equal(local({strokes:[{points:[[NaN,2,0]]}]}),null);
assert.equal(local({strokes:[{points:[[1,2,0]]}]}).width,8);
assert.ok(source.includes('line.candidates=candidates;line.retryWithoutContext=true'));
console.log('PASS: 10 local line geometry and partial recognition retention assertions');

const adaptive=vm.runInNewContext(range('// BEGIN ADAPTIVE INK','// END ADAPTIVE INK')+'\n({densifyInk,inkPassConsensus,shouldThirdInkPass})');
const densify=adaptive.densifyInk;
const sourceStrokes=[{tool:'pen',points:[[0,0,100,.4],[12,0,112,.7],[12,12,124,.9]]},{tool:'pen',points:[[3,-2,160,.5]]}];
const sourceSnapshot=JSON.stringify(sourceStrokes),dense=densify(sourceStrokes,4);
assert.ok(dense);
assert.equal(JSON.stringify(sourceStrokes),sourceSnapshot);
assert.equal(dense.length,2);
assert.equal(dense[0].points.length,7);
assert.equal(JSON.stringify(dense[0].points[0]),JSON.stringify(sourceStrokes[0].points[0]));
assert.equal(JSON.stringify(dense[0].points[3]),JSON.stringify(sourceStrokes[0].points[1]));
assert.equal(JSON.stringify(dense[0].points[6]),JSON.stringify(sourceStrokes[0].points[2]));
assert.equal(JSON.stringify(dense[1].points),JSON.stringify(sourceStrokes[1].points));
assert.equal(dense[0].points[2][2],108);
assert.equal(densify(sourceStrokes,4,2),null);
assert.equal(densify([{points:[[NaN,0,1]]}],4),null);
assert.equal(densify([{points:[[0,0,2],[9,0,1]]}],4),null);
assert.equal(densify([{points:[[0,0,1],[1,1,2]]}],4),null);
const c=adaptive.inkPassConsensus;
assert.equal(c([['съешь','съест'],['съешь']]).agreement,true);
assert.equal(c([['the fox'],['the box']]).agreement,false);
assert.equal(c([['булок','булак'],['булак','булок'],['булак']]).suggested,'булак');
assert.equal(c([['булок','булак'],['булак','булок'],['булак']]).candidates[0],'булок');
assert.equal(c([['a','b','b'],['b'],[]]).suggested,null);
assert.equal(c([['hello world',' hello  world '],['hello world']]).candidates[0],'hello world');
assert.equal(c([[],['read'],[]]).primary,'read');
for(const passes of [[['read'],[]],[[],['read'],['read']],[['read'],['read'],[]]]){
 const consensus=c(passes);
 assert.equal(consensus.primary,'read');
 assert.equal(consensus.agreement,false);
 assert.equal(consensus.emptyPasses,1);
 assert.equal(api.recognitionContext([{candidates:consensus.candidates,consensus}],1),'');
}
assert.equal(c([['read'],['read']]).emptyPasses,0);
assert.equal(api.recognitionContext([{candidates:['read'],consensus:c([['read'],['read']])}],1),'read');
assert.ok(source.includes('один или несколько проходов не вернули текст'));

assert.equal(adaptive.shouldThirdInkPass([['one'],['two']],'careful'),true);
assert.equal(adaptive.shouldThirdInkPass([['one'],['one']],'careful'),false);
assert.equal(adaptive.shouldThirdInkPass([['one'],['two'],['three']],'careful'),false);
assert.equal(adaptive.shouldThirdInkPass([['one'],['two']],'lines'),false);
console.log('PASS: 24 adaptive recognition geometry and voting assertions (not OCR accuracy)');

const reviewV2=vm.runInNewContext(range('// BEGIN INK WORD REVIEW','// END INK WORD REVIEW')+'\n({inkReviewTokens,inkReviewAlign,inkCriticalSignature,inkReviewIssues,inkReviewMarks})');
const v2=(text,alternatives)=>reviewV2.inkReviewIssues(text,[{candidates:[text,...alternatives]}]);
assert.equal(v2('Не менять цену на 5%',['Менять цену на 5%'])[0].kinds.join(','),'word_count,negations');
assert.equal(v2('Цена 150 рублей',['Цена 1500 рублей'])[0].kinds.join(','),'numbers');
assert.equal(v2('Do not open door',['Do open door'])[0].kinds.join(','),'word_count,negations');
assert.equal(v2("Don't change 10",["Do change 10"])[0].kinds.join(','),'negations');
assert.equal(v2('x ≤ 5',['x ≥ 5'])[0].kinds.join(','),'relations');
assert.equal(v2('x −5',['x -5']).length,0);
assert.equal(v2('Цена 12,5%',['Цена 12,6%'])[0].kinds.join(','),'numbers');
assert.equal(v2('same text',['same text']).length,0);
for(const [a,b] of [['B12','D12'],['some_word','same_word'],['B12','b12'],['CO₂','CO₃']]){
 assert.ok(v2(a,[b])[0].kinds.includes('identifiers'),'Identifier discrepancy '+a+' → '+b);
}
assert.ok(!v2('цена 150',['цена 1500'])[0].kinds.includes('identifiers'));
assert.equal(v2('мама',['рама']).length,0);
assert.ok(source.includes("identifiers:'коды и обозначения'"));

for(const [a,b] of [['H2O','H3O'],['B12','B13'],['x1','x2'],['CO₂','CO₃'],['A_15','A_16'],['номер １２','номер １３']]){
 assert.ok(v2(a,[b])[0].kinds.includes('numbers'),'Embedded numeric change: '+a+' → '+b);
}
assert.equal(v2('x −5',['x -5']).length,0);
assert.ok(!v2('abc',['abd']).some(i=>i.kinds.includes('numbers')));

assert.equal(reviewV2.inkReviewIssues('Manually changed',[{candidates:['Original text','Other text']}]).length,0);
const tok=reviewV2.inkReviewTokens;
let aligned=reviewV2.inkReviewAlign(tok('The brown fox jumps today'),tok('The quick brown fox leaps today'));
assert.equal(aligned.distance,2);
assert.equal(aligned.ambiguous,false);
assert.ok(aligned.pairs.some(x=>x.a===3&&x.b===4));
assert.ok(aligned.pairs.some(x=>x.a===null&&x.b===1));
assert.equal(reviewV2.inkReviewAlign(tok('word word'),tok('word')).ambiguous,true);
assert.equal(reviewV2.inkReviewAlign(tok('a '.repeat(129)),tok('a')),null);
const m2=reviewV2.inkReviewMarks('The brown fox jumps today',[{candidates:['The brown fox jumps today','The quick brown fox leaps today']}],[]);
assert.equal(m2.length,1);
assert.equal(m2[0].word,'jumps');
assert.equal(m2[0].options[0],'leaps');
assert.equal(m2[0].start,14);
assert.ok(source.includes('reviewOriginalLine(line,i+1)'));
console.log('PASS: 20 alternative alignment, critical-token, and source-review checks');

const lineEdit=vm.runInNewContext(range('// BEGIN LINE REVIEW EDIT','// END LINE REVIEW EDIT')+'\nreplaceReviewedLine');
const lineSet=[{candidates:['первая','Первая']},{candidates:['вторая','другая']},{candidates:['третья']}];
const l1=lineEdit('моя первая\nвторая\nмоя третья',lineSet,1,'другая');
assert.equal(l1.ok,true);
assert.equal(l1.text,'моя первая\nдругая\nмоя третья');
assert.equal(l1.start,11);
assert.equal(l1.end,17);
assert.equal(lineEdit('моя первая\nвторая\nтретья',lineSet,0,'Первая').reason,'edited');
assert.equal(lineEdit('моя первая\nвторая\nтретья',lineSet,0,'Первая',true).text,'Первая\nвторая\nтретья');
assert.equal(lineEdit('первая вторая\nтретья',lineSet,1,'другая').reason,'structure');
assert.equal(lineEdit('первая\nвторая\nтретья',lineSet,1,'bad\nline').reason,'invalid');
assert.equal(lineEdit('первая\nвторая\nтретья',lineSet,9,'bad').reason,'invalid');
assert.equal(lineEdit('A\n[не распознано]',[{candidates:['A']},{}],1,'B').text,'A\nB');
assert.equal(lineEdit('первая\nдругая\nтретья',[lineSet[0],{...lineSet[1],choice:1},lineSet[2]],1,'вторая').text,'первая\nвторая\nтретья');
assert.ok(source.includes('applyReviewedLine(area,item.lines,i,line.candidates[index])'));
assert.ok(!source.includes('Заменить ручные правки выбранными вариантами?'));
console.log('PASS: 13 non-destructive line replacement checks');

const planSave=vm.runInNewContext(range('// BEGIN REVIEW SAVE PLAN','// END REVIEW SAVE PLAN')+'\nplanReviewedSave');
const p1={id:'a',text:'Исходный текст'},p2={id:'b',text:'Другой текст'};
const f1={item:{id:'a',number:1,pageRef:p1,oldText:p1.text},enabled:true,text:'Распознано',raw:'raw'};
const f2={item:{id:'b',number:2,pageRef:p2,oldText:p2.text},enabled:true,text:'[не распознано]',raw:''};
const beforePlan=JSON.stringify([p1,p2]);
assert.equal(planSave([p1,p2],[f1,f2],true).reason,'unresolved');
assert.equal(JSON.stringify([p1,p2]),beforePlan);
const appendPlan=planSave([p1,p2],[f1,{...f2,enabled:false}],false);
assert.equal(appendPlan.ok,true);
assert.equal(appendPlan.patches.length,1);
assert.equal(appendPlan.patches[0].next,'Исходный текст\nРаспознано');
assert.equal(planSave([p1,p2],[f1,{...f2,text:''}],true).reason,'empty');
assert.equal(planSave([p1,p2],[{...f1,enabled:false}],false).reason,'none');
assert.equal(planSave([{...p1},p2],[f1],true).reason,'stale');
assert.equal(planSave([p1,p2],[f1,f1],true).reason,'stale');
assert.equal(planSave([p1,p2],[f1,{...f2,text:'Recovered'}],true).patches[1].next,'Recovered');
p1.text='Новая ручная правка';
assert.equal(planSave([p1,p2],[f1],true).conflicts.join(','),'1');
assert.equal(planSave([p1,p2],[f1],false).patches[0].next,'Новая ручная правка\nРаспознано');
assert.equal(planSave([p1,p2],[f1],false).conflicts.length,0);
assert.ok(source.includes('enabled.checked=hasResults'));
assert.ok(!source.includes("div.append(card);continue}let area=el('textarea')"));
assert.ok(source.includes('for(const f of fields)f.dispose()'));
console.log('PASS: 16 atomic review save and recovery checks');

assert.ok(source.includes("validation.setAttribute('role','alert')"));
assert.ok(source.includes("return reviewError((plan.page?"));
const stressPages=Array.from({length:2000},(_,i)=>({id:String(i),text:'Original '+i}));
const stressFields=stressPages.map((p,i)=>({item:{id:p.id,number:i+1,pageRef:p,oldText:p.text},text:'New '+i,enabled:true,raw:''}));
assert.equal(planSave(stressPages,stressFields,true).patches.length,2000);
stressFields[1999].text='[не распознано]';
assert.equal(planSave(stressPages,stressFields,true).reason,'unresolved');
assert.ok(stressPages.every((p,i)=>p.text==='Original '+i));
console.log('PASS: 2000-page preflight stress, late failure and accessible validation checks');

const budgetCore=vm.runInNewContext(range('function inkBounds(', '// Deliberately conservative:')+'\n'+range('// BEGIN RECOGNITION BUDGET','// END RECOGNITION BUDGET')+'\n({inkBudget,recognitionRange})');
const pStroke={tool:'pen',points:[[10,10,0],[20,30,10],[30,12,20]]},pPage={id:'p',text:'Keep',strokes:[pStroke]};
const limits={pages:2,points:9,strokes:3,lines:3,linePoints:6,lineStrokes:2};
assert.equal(budgetCore.inkBudget([pStroke],3,1).ok,true);
assert.equal(budgetCore.inkBudget([pStroke],2,1).ok,false);
assert.equal(budgetCore.inkBudget([{tool:'marker',points:Array(100)}],1,1).points,0);
assert.equal(budgetCore.recognitionRange([pPage],0,0,'lines',()=>800,limits).ok,true);
assert.equal(budgetCore.recognitionRange([pPage],-1,0,'lines',()=>800,limits).reason,'range');
assert.equal(budgetCore.recognitionRange([pPage,pPage,pPage],0,2,'lines',()=>800,limits).reason,'pages');
assert.equal(budgetCore.recognitionRange([pPage,{...pPage,strokes:[pStroke,pStroke,pStroke]}],0,1,'lines',()=>800,limits).reason,'budget');
assert.equal(budgetCore.recognitionRange([{...pPage,strokes:[pStroke,pStroke,pStroke]}],0,0,'page',()=>800,limits).reason,'line');
assert.equal(budgetCore.recognitionRange([pPage,{id:'empty',strokes:[]}],0,1,'lines',()=>800,limits).items.length,1);
assert.equal(budgetCore.recognitionRange([pPage],0,0,'lines',()=>800,limits).items[0].pageRef,pPage);
assert.ok(source.includes('chooseRecognitionRange(n,options,plan)'));
assert.ok(source.includes('if(!inkBudget(p.strokes,100000,10000).ok)'));
assert.ok(source.includes('while(batch.index<batch.items.length&&batch.line>=batch.items[batch.index].lines.length)'));
console.log('PASS: 13 recognition budget and safe range checks');

assert.ok(source.includes("el('div',undefined,'ink-transcript-review')"));
assert.ok(source.includes("el('label',undefined,'review-check')"));
assert.ok(source.includes('.review-check input[type=checkbox]{width:18px;height:18px;'));
assert.ok(source.includes('.review-check{display:flex;align-items:center;gap:8px;min-height:44px;'));
assert.match(source,/card\.append\(area,actions,(?:priority,)?details,info,wordReview\)/,'Review keeps the editor, actions and original details in order');
assert.ok(source.includes("el('div',undefined,'review-actions')"));
console.log('PASS: 6 review layout and touch target contracts (actual layout checked separately on Android)');

const staleInk=vm.runInNewContext(range('// BEGIN REVIEW SAVE PLAN','// END REVIEW SAVE PLAN')+'\n({planReviewedSave,sameRecognitionInk})');
const capture=vm.runInNewContext(range('function inkBounds(', '// Deliberately conservative:')+'\n'+range('// BEGIN RECOGNITION BUDGET','// END RECOGNITION BUDGET')+'\n({recognitionRange,snapshotRecognitionItems})');
const sa={tool:'pen',points:[[10,10,0],[20,15,10]],color:'black'},sb={tool:'pen',points:[[10,80,20],[20,90,30]]},marker={tool:'marker',points:[[0,0,0]]};
const live={id:'snap',text:'Original',strokes:[sb,marker,sa]};
const rplan=capture.recognitionRange([live],0,0,'lines',()=>800);
let copied=0;const [snap]=capture.snapshotRecognitionItems(rplan.items,s=>{copied++;return JSON.parse(JSON.stringify(s))});
assert.equal(copied,2);
assert.equal(snap.sourceInk[0].points[0][1],80);
assert.equal(snap.sourceInk[1].points[0][1],10);
assert.ok(snap.lines.some(l=>l.strokes.includes(snap.sourceInk[0])));
assert.equal(staleInk.sameRecognitionInk(live.strokes,snap.sourceInk),true);
assert.equal(staleInk.sameRecognitionInk([sb,sa],snap.sourceInk),true);
assert.equal(staleInk.sameRecognitionInk([sb,{...sa,color:'red'}],snap.sourceInk),true);
assert.equal(staleInk.sameRecognitionInk([sa,sb],snap.sourceInk),false);
assert.equal(staleInk.sameRecognitionInk([sb],snap.sourceInk),false);
const field={item:snap,enabled:true,text:'Recognized',raw:'raw'};
assert.equal(staleInk.planReviewedSave([live],[field],true).ok,true);
sa.points[0][0]=11;
assert.equal(staleInk.planReviewedSave([live],[field],true).reason,'ink_changed');
assert.equal(live.text,'Original');
assert.equal(snap.sourceInk[1].points[0][0],10);
assert.equal(staleInk.planReviewedSave([live],[field],false).reason,'ink_changed');
assert.ok(source.includes('snapshotRecognitionItems(plan.items,clone)'));
const timeExport=vm.runInNewContext(range('// BEGIN VERIFIED INK EXPORT','// END VERIFIED INK EXPORT')+'\nverifiedInkSample');
const malformedTime={strokes:[{tool:'pen',points:[[1,2,'10']]}]};
assert.throws(()=>timeExport(malformedTime,'test','en','unknown','w','x'));
assert.throws(()=>timeExport({strokes:[{tool:'pen',points:[[1,2,-Number.MAX_SAFE_INTEGER],[3,4,Number.MAX_SAFE_INTEGER]]}]},'test','en','unknown','w','x'));
console.log('PASS: 17 snapshot integrity, no duplicate cloning, and export time validation checks');

const colStrokes=[p(20,0),p(440,0),p(20,45),p(440,45),p(60,0),p(480,0),p(60,45),p(480,45)];
assert.equal(api.segmentInk(colStrokes,'lines',800).length,2);
const columns=api.segmentInk(colStrokes,'columns',800);
assert.equal(columns.length,4);
assert.equal(columns.map(x=>x.column).join(','),'1,1,2,2');
assert.equal(columns[0].strokes.length,2);
assert.equal(columns[2].strokes[0],colStrokes[1]);
assert.equal(new Set(columns.flatMap(x=>x.strokes)).size,colStrokes.length);
assert.equal(api.segmentInk([p(20,0),p(60,0)],'columns',800)[0].layoutWarning,true);
const crossing={tool:'pen',points:[[20,-40,0],[780,-30,10]]};
assert.ok(api.segmentInk([...colStrokes,crossing],'columns',800).every(x=>x.layoutWarning));
assert.ok(api.segmentInk([p(20,0),p(440,500)],'columns',800).every(x=>x.layoutWarning));
assert.equal(api.recognitionContext([{column:1,candidates:['первая']},{column:2,candidates:['вторая']}],1),'');
assert.equal(api.recognitionContext([{column:1,candidates:['первая']},{column:2,candidates:['вторая']},{column:2}],2),'вторая');
assert.ok(source.includes('value="columns"'));
const modePolicy=vm.runInNewContext(range('function defaultInkMode(', 'function nextRecognition(')+'\ndefaultInkMode');
for(const mode of ['lines','page','careful','columns'])assert.equal(modePolicy('ru',mode),mode);
assert.equal(modePolicy('ru',undefined),'careful');
assert.equal(modePolicy('en-US',undefined),'lines');
assert.ok(source.includes('defaultInkMode(tag,n.recognitionMode)'));
console.log('PASS: 13 explicit column segmentation and context isolation checks');

assert.ok(source.includes("$('recognitionMode').value==='columns'?'columns':'lines'"));
assert.ok(source.includes("Не удалось разделить колонки для обучения"));
console.log('PASS: training export uses explicit column order and refuses ambiguous layout');

{
// Explicit columns: a centered word gap must not defeat a broader gutter.
const split=vm.runInNewContext(range('function inkColumnSplit(', 'function segmentInk(')+'\ninkColumnSplit');
const rect=(id,x0,x1,y0=0,y1=20)=>({id,x0,x1,y0,y1});
const fixture=[rect('r2',400,510),rect('l',30,200),rect('r1',350,380)];
const ids=items=>Array.from(items,x=>x.id);
assert.deepEqual(ids(split(fixture,800,20).left),['l']);
assert.deepEqual(ids(split(fixture,800,20).right),['r2','r1']);
assert.equal(split([...fixture,rect('heading',10,600,-40,-20)],800,20),null);
assert.equal(split([rect('a',20,200,0,20),rect('b',450,600,100,120)],800,20),null);
// A central gap with no vertical overlap must not suppress a valid alternative.
const fallback=[rect('a',20,300,0,20),rect('b',350,390,0,20),rect('c',410,500,100,120)];
assert.deepEqual(ids(split(fallback,800,20).left),['a']);
for(let run=0;run<1000;run++){
 const xs=Array.from({length:50},(_,i)=>rect(i,i%2?460+(i%7)*10:20+(i%7)*10,i%2?468+(i%7)*10:28+(i%7)*10,Math.floor(i/2)*25,Math.floor(i/2)*25+20));
 const input=xs.slice().sort((a,b)=>((a.id*37+run)%51)-((b.id*37+run)%51));
 const result=split(input,800,20);assert.ok(result);
 assert.deepEqual(ids(result.left),ids(input.filter(x=>x.id%2===0)));
 assert.deepEqual(ids(result.right),ids(input.filter(x=>x.id%2===1)));
}
const large=Array.from({length:10000},(_,i)=>rect(i,i%2?460:20,i%2?500:100,i%100*20,i%100*20+20));
assert.equal(split(large,800,20).left.length,5000);
assert.equal(split(large,800,20).right.length,5000);
console.log('PASS: gutter choice, conservative fallback, original stroke order, 1000 layouts and 10000-stroke stress');
}
