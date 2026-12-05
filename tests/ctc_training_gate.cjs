// Conservative gate for expensive CPU CTC retraining. Unknown paths under
// tests trigger training by default; only explicitly UI-only files are exempt.
const research=new Set(['tests/train_ink_ctc.py','tests/ink_ctc_decode.py','tests/ink_benchmark.py','tests/ink_training_integrity.py','tests/ink_synthetic_curriculum.py','tests/ink_geometry_features.py','tests/ink_ctc_training_metrics.py','tests/import_tracked_words.py','tests/compare_ink_models.py','tests/run_ink_benchmark.sh','tests/ctc_training_gate.cjs','.github/workflows/ink-benchmark.yml']);
function needsTraining(paths,manual=false){
 if(manual||!Array.isArray(paths)||!paths.length)return true;
 return paths.some(p=>{
  if(typeof p!=='string'||!p)return true;
  if(research.has(p)||p.startsWith('tests/corpus/'))return true;
  if(p==='app/src/main/assets/index.html'||p.endsWith('.test.cjs')&&p.startsWith('tests/'))return false;
  // Never skip when a new training dependency is introduced.
  if(p.startsWith('tests/'))return true;
  if(/^app\/src\/main\/res\//.test(p)||/^docs\//.test(p)||/^(README|CHANGELOG)\.md$/.test(p))return false;
  return true;
 });
}
function selftest(){
 const cases=[
 [['app/src/main/assets/index.html'],false,false],
 [['tests/ink_careful.test.cjs'],false,false],
 [['app/src/main/res/layout/main.xml','docs/UI.md'],false,false],
 [['tests/train_ink_ctc.py'],false,true],
 [['tests/ink_geometry_features.py'],false,true],
 [['tests/ink_benchmark.py'],false,true],
 [['tests/corpus/new.jsonl'],false,true],
 [['tests/new_training_dependency.py'],false,true],
 [['app/src/main/java/org/inkmind/app/MainActivity.java'],false,true],
 [['app/src/main/assets/index.html','tests/import_tracked_words.py'],false,true],
 [['.github/workflows/ink-benchmark.yml'],false,true],
 [['README.md'],true,true],
 [[],false,true],
 [null,false,true]
 ];
 for(const [p,m,e] of cases)if(needsTraining(p,m)!==e)throw Error(JSON.stringify(p));
 return cases.length;
}
if(require.main===module){
 if(process.argv[2]==='--selftest')console.log('PASS',selftest());
 else{
  const paths=require('node:fs').readFileSync(0,'utf8').split('\0').filter(Boolean);
  console.log(needsTraining(paths,process.argv[2]==='--manual')?'true':'false');
 }
}
