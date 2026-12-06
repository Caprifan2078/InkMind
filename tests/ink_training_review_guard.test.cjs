const fs=require('node:fs');
function run(source){
 let checks=0;const eq=(a,b)=>{if(a!==b)throw Error(JSON.stringify({actual:a,expected:b}));checks++};
 const a=source.indexOf('// BEGIN TRAINING REVIEW GUARD'),b=source.indexOf('// END TRAINING REVIEW GUARD',a);
 if(a<0||b<=a)throw Error('Missing production guard');
 const {trainingPreviewGate,bindTrainingVerification}=Function(source.slice(a,b)+';return {trainingPreviewGate,bindTrainingVerification}')();
 let releases=[],active=0,maxActive=0;const gate=trainingPreviewGate();
 const owners=Array.from({length:100},(_,i)=>({id:i}));
 for(const owner of owners){gate.open(owner,()=>{active--;releases.push(owner.id);gate.close(owner)});active++;maxActive=Math.max(maxActive,active)}
 eq(active,1);eq(maxActive,1);eq(releases.length,99);
 gate.close(owners[0]);gate.dispose();eq(active,0);eq(releases.length,100);gate.dispose();eq(releases.length,100);
 let duplicate=0;for(let i=0;i<1000;i++)eq(gate.open(owners[i%100],()=>duplicate++),false);gate.dispose();eq(duplicate,0);
 const fresh=trainingPreviewGate();eq(fresh.open(owners[0],()=>duplicate++),true);eq(fresh.open(owners[0],()=>duplicate+=10),true);fresh.dispose();eq(duplicate,1);
 const entries=Array.from({length:100},()=>({input:{value:''}})),settings=[{}, {}, {}],consent={checked:true},progress={};
 bindTrainingVerification(entries,settings,consent,progress);eq(consent.checked,false);eq(progress.textContent.includes('0 из 100'),true);
 entries[0].input.value='мама';consent.checked=true;entries[0].input.oninput();eq(consent.checked,false);eq(progress.textContent.includes('1 из 100'),true);
 entries[1].input.value=' ';consent.checked=true;entries[1].input.oninput();eq(progress.textContent.includes('1 из 100'),true);eq(consent.checked,false);
 for(const setting of settings){consent.checked=true;setting.onchange();eq(consent.checked,false);consent.checked=true;setting.oninput();eq(consent.checked,false)}
 eq(source.includes('if(!previewGate.open(show,release)){release();return}'),true);eq(source.includes("()=>previewGate.dispose(),{once:true}"),true);
 return checks;
}
console.log('PASS: '+run(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' training preview and verification checks');
