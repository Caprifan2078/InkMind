const fs=require('node:fs');
function verify(html){
 const rules=[...html.matchAll(/\.ink-transcript-review \.review-check\{([^}]*)\}/g)];
 if(rules.length<1)throw Error('Missing checkbox touch target');
 for(const m of rules){
  const height=/min-height:\s*(\d+)px/.exec(m[1]);
  if(height&&Number(height[1])<44)throw Error('Touch target overridden: '+height[1]);
 }
 const last=rules.at(-1)[1];
 if(!/min-height:\s*44px/.test(last))throw Error('Final target not 44px');
 return rules.length;
}
console.log('PASS: '+verify(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' review touch target rules');
