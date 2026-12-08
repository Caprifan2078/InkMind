const fs=require('node:fs');
function run(html){
 const get=(a,b)=>{const i=html.indexOf(a),j=html.indexOf(b,i);if(i<0||j<0)throw Error('Missing production code');return html.slice(i,j)};
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify([a,b]));checks++};
 const practice=Function(get('// BEGIN GUIDED INK PRACTICE','// END GUIDED INK PRACTICE')+';return InkPractice')();
 for(const lang of ['ru','en']){
  const sheets=practice.sheets(lang,'words'),counts=new Map();
  eq(sheets.length,6);
  for(const sheet of sheets){eq(sheet.length,6);eq(new Set(sheet).size,6);for(const word of sheet){eq((lang==='ru'?/^[а-яё]+$/u:/^[a-z]+$/u).test(word),true);counts.set(word,(counts.get(word)||0)+1)}}
  eq(counts.size,12);for(const n of counts.values())eq(n,3);
  const phrases=practice.sheets(lang,'phrases').flat();eq(phrases.length,18);eq(new Set(phrases).size,18);eq(phrases.some(t=>t.includes('150')&&t.includes('15')),true);eq(phrases.some(t=>t.includes('≤')),true);
  sheets[0][0]='modified';eq(practice.sheets(lang,'words')[0].includes('modified'),false);
  const corpus=practice.sheets(lang,'corpus'),flat=corpus.flat();
  eq(flat.length,lang==='ru'?131:143);
  eq(new Set(flat).size,flat.length);
  for(const sheet of corpus){eq(sheet.length>0&&sheet.length<=6,true);for(const word of sheet)eq((lang==='ru'?/^[а-яё]+$/u:/^[a-z]+$/u).test(word),true)}
  corpus[0][0]='modified';eq(practice.sheets(lang,'corpus')[0].includes('modified'),false);
  const letterSheets=practice.sheets(lang,'letters'),glyphs=letterSheets.flat(),alphabet=lang==='ru'?'абвгдеёжзийклмнопрстуфхцчшщъыьэюя':'abcdefghijklmnopqrstuvwxyz';
  eq(glyphs.join(''),alphabet+alphabet.toUpperCase());eq(new Set(glyphs).size,alphabet.length*2);
  eq(letterSheets.every(s=>s.length>=1&&s.length<=6),true);
  const joins=practice.sheets(lang,'joins'),pairs=joins.flat();eq(pairs.length,30);eq(new Set(pairs).size,30);
  eq(pairs.slice(0,20).every(s=>s.length===2),true);eq(pairs.slice(20).every(s=>s.length>=3),true);
  eq(pairs.every(s=>(lang==='ru'?/^[а-яё]+$/u:/^[a-z]+$/u).test(s)),true);
  for(let i=0;i<500;i++){const kind=i%2?'letters':'joins',a=practice.sheets(lang,kind),snapshot=JSON.stringify(a);a[i%a.length][0]='modified';eq(JSON.stringify(practice.sheets(lang,kind)),snapshot)}
  const connected=practice.sheets(lang,'connected'),reserved=practice.sheets(lang,'reserved'),train=connected.flat(),held=reserved.flat();
  eq(train.length,60);eq(held.length,12);eq(new Set(train).size,60);eq(new Set(held).size,12);
  eq(held.some(x=>train.includes(x)||phrases.includes(x)),false);
  const letters=new Set(train.join(' ').toLowerCase());for(const c of (lang==='ru'?'абвгдеёжзийклмнопрстуфхцчшщъыьэюя':'abcdefghijklmnopqrstuvwxyz'))eq(letters.has(c),true);
  for(const sheet of [...connected,...reserved]){eq(sheet.length,6);for(const line of sheet){eq(line.length<=100&&line.length>=15,true);eq(line.endsWith('.'),true)}}
  for(let i=0;i<1000;i++){const kind=i%2?'connected':'reserved',sheets=practice.sheets(lang,kind),snapshot=JSON.stringify(sheets);sheets[i%sheets.length][i%6]='modified';eq(JSON.stringify(practice.sheets(lang,kind)),snapshot)}

 }
 for(const [lang,kind] of [['__proto__','words'],['ru','bad']]){let rejected=false;try{practice.sheets(lang,kind)}catch{rejected=true}eq(rejected,true)}
 const key=Function(get('function inkCandidateKey(','// Only resample')+';return inkCandidateKey')();
 eq(key('a   b'),key('a\tb'));eq(key('a\nb')===key('a b'),false);eq(key('е\u0308'),key('ё'));eq(key('A')===key('a'),false);
 eq(html.includes('id="inkPractice"'),true);eq(html.includes("$('inkPractice').onclick=openInkPractice"),true);
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' guided practice checks');
