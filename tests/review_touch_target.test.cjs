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
 const selected=html.lastIndexOf('.ink-review-word[aria-pressed=true]{');
 const focus=html.lastIndexOf('.ink-review-word:focus-visible{');
 if(selected<0||focus<=selected)throw Error('Selected outline overrides keyboard focus');
 const focusRule=html.slice(focus,html.indexOf('}',focus));
 if(!focusRule.includes('outline:2px solid currentColor')||!focusRule.includes('outline-offset:2px'))throw Error('Missing distinct keyboard focus');
 if(!html.includes('.ink-transcript-review .reviewcard button:not(.ink-review-word){min-height:44px}'))throw Error('Review actions below 44px');
 return rules.length+3;
}
console.log('PASS: '+verify(fs.readFileSync('app/src/main/assets/index.html','utf8'))+' review touch target rules');
