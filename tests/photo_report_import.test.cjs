const fs=require('node:fs');
const s=fs.readFileSync('app/src/main/assets/index.html','utf8');
const x=s.indexOf('// BEGIN PHOTO OCR REPORT IMPORT'),y=s.indexOf('// END PHOTO OCR REPORT IMPORT');
if(x<0||y<x)throw Error('Missing import core');
const api=Function(s.slice(x,y)+';return PhotoReport')();
let checks=0;function eq(a,b){if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++}
function reject(fn){let failed=false;try{fn()}catch{failed=true}eq(failed,true)}
const report={text:'Привет мир',alternative:'мир Привет',review_required:true,model:'Medium',model_sha256:'a'.repeat(64)};
for(let i=1;i<=1000;i++){
 const text=Array.from({length:3},(_,j)=>'слово'+(i+j)).join(' ');
 const alternate=text.split(' ').reverse().join(' ');
 const parsed=api.parse(JSON.stringify({...report,text,alternative:alternate}));
 eq(parsed.text,text);eq(parsed.alternative,alternate);
 eq(api.parse(JSON.stringify({...report,text,alternative:'другой'})).alternative,null);
 const added=api.append('старый','старый',text);eq(added.ok,true);eq(added.text,'старый\n\n'+text);
 eq(api.append(added.text,added.text,text).duplicate,true);
 eq(api.append('изменён','старый',text).reason,'changed');
}
for(const bad of [null,[],{}, {...report,text:''},{...report,text:'\u0000'},{...report,model:'other'},{...report,review_required:false},{...report,model_sha256:'bad'},{...report,text:'a'.repeat(200001)}])reject(()=>api.parse(JSON.stringify(bad)));
eq(api.append('a'.repeat(199999),'a'.repeat(199999),'b').reason,'limit');
eq(api.append('','','').reason,'invalid');
eq(api.append('','','текст').text,'текст');
console.log('PASS: '+checks+' photo report import checks');
