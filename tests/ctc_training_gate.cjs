// Conservative gate for expensive CPU CTC retraining. Unknown paths under
// tests trigger training by default; only explicitly UI-only files are exempt.
const research=new Set(['tests/train_ink_ctc.py','tests/ink_ctc_decode.py','tests/ink_benchmark.py','tests/ink_training_integrity.py','tests/ink_synthetic_curriculum.py','tests/ink_geometry_features.py','tests/ink_ctc_training_metrics.py','tests/import_tracked_words.py','tests/compare_ink_models.py','tests/run_ink_benchmark.sh','tests/ctc_training_gate.cjs','.github/workflows/ink-benchmark.yml']);
const nonCtcResearch=new Set(['tests/run_hwr200_page_benchmark.py','tests/probe_hwr200_annotations.py','tests/test_rapidocr_adapter.py']);
function needsTraining(paths,manual=false,versionOnly=false){
 if(manual||!Array.isArray(paths)||!paths.length)return true;
 return paths.some(p=>{
  if(typeof p!=='string'||!p)return true;
  if(nonCtcResearch.has(p))return false;
  if(research.has(p)||p.startsWith('tests/corpus/'))return true;
  if(p==='app/build.gradle'&&versionOnly)return false;
  if(p==='app/src/main/assets/index.html'||p.endsWith('.test.cjs')&&p.startsWith('tests/'))return false;
  // Never skip when a new training dependency is introduced.
  if(p.startsWith('tests/'))return true;
  if(/^app\/src\/main\/res\//.test(p)||/^docs\//.test(p)||/^(README|CHANGELOG)\.md$/.test(p))return false;
  return true;
 });
}
function isVersionOnlyGradle(before,after){
 if(typeof before!=='string'||typeof after!=='string'||before===after||!before||!after)return false;
 const strip=s=>{
  const code=[...s.matchAll(/\bversionCode\s+\d+\b/g)],name=[...s.matchAll(/\bversionName\s+['"][0-9]+(?:\.[0-9]+)*['"]/g)];
  if(code.length!==1||name.length!==1)return null;
  return s.replace(code[0][0],'versionCode <VERSION>').replace(name[0][0],'versionName <VERSION>');
 };
 const a=strip(before),b=strip(after);return a!==null&&a===b
}
function selftest(){
 const cases=[
 [['app/src/main/assets/index.html'],false,false],
 [['tests/ink_careful.test.cjs'],false,false],
 [['app/src/main/res/layout/main.xml','docs/UI.md'],false,false],
 [['tests/train_ink_ctc.py'],false,true],
 [['tests/ink_geometry_features.py'],false,true],
 [['tests/ink_benchmark.py'],false,true],
 [['tests/run_hwr200_page_benchmark.py'],false,false],
 [['tests/probe_hwr200_annotations.py'],false,false],
 [['tests/test_rapidocr_adapter.py'],false,false],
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
 const gradle="defaultConfig { versionCode 79; versionName '0.79.0' }\ndependencies { implementation 'foo:1' }";
 const next=gradle.replace('79;','80;').replace('0.79.0','0.80.0');
 const extra=[
 [isVersionOnlyGradle(gradle,next),true],
 [isVersionOnlyGradle(gradle,next.replace('foo:1','foo:2')),false],
 [isVersionOnlyGradle(gradle,gradle),false],
 [isVersionOnlyGradle('',next),false],
 [isVersionOnlyGradle(gradle, next+"\n// extra"),false],
 [needsTraining(['app/build.gradle','app/src/main/assets/index.html'],false,true),false],
 [needsTraining(['app/build.gradle'],false,false),true],
 [needsTraining(['app/build.gradle','tests/train_ink_ctc.py'],false,true),true],
 [needsTraining(['app/build.gradle'],true,true),true],
 ];
 for(const [actual,expected] of extra)if(actual!==expected)throw Error('version gate '+JSON.stringify([actual,expected]));
 return cases.length+extra.length;
}
if(require.main===module){
 if(process.argv[2]==='--selftest')console.log('PASS',selftest());
 else if(process.argv[2]==='--version-only'){const fs=require('node:fs');console.log(isVersionOnlyGradle(fs.readFileSync(process.argv[3],'utf8'),fs.readFileSync(process.argv[4],'utf8'))?'true':'false')}
 else{
  const paths=require('node:fs').readFileSync(0,'utf8').split('\0').filter(Boolean);
  console.log(needsTraining(paths,process.argv.includes('--manual'),process.argv.includes('--version-only-confirmed'))?'true':'false');
 }
}
