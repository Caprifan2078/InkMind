const fs=require('node:fs');
const html=fs.readFileSync(require('node:path').join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(html){
 const check=(v,m)=>{if(!v)throw Error(m)};
 const a=html.indexOf('function recognitionButtons('),b=html.indexOf('function stopRecognition(',a);
 const nodes=new Map(),get=id=>{if(!nodes.has(id))nodes.set(id,{hidden:true,classList:{toggle(){}}});return nodes.get(id)};
 const status=html.match(/function status\(s\)\{[^}]+\}/)[0];
 const api=Function('$','native',html.slice(a,b)+status+';return {recognitionButtons,status}')(get,()=>true);
 api.recognitionButtons(true);check(!get('inkRecognitionStatus').hidden&&get('recognizeQuick').disabled,'Missing progress panel');
 api.status('Строка 2 из 4');check(get('inkRecognitionMessage').textContent==='Строка 2 из 4','Progress not reflected');
 api.recognitionButtons(false);check(get('inkRecognitionStatus').hidden&&!get('recognizeQuick').disabled,'Panel not reset');
 check(html.includes("$('recognizeQuick').onclick=()=>startRecognition(false)")&&html.includes("$('inkRecognitionStop').onclick=()=>stopRecognition(true)"),'Direct controls disconnected');
 return {cases:4};
}
console.log('Writing recognition controls passed',run(html));
