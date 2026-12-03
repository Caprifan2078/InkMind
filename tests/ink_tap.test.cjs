const fs=require('node:fs');
const path=require('node:path');
const html=fs.readFileSync(path.join(__dirname,'../app/src/main/assets/index.html'),'utf8');
function run(source){
 const paint=Function(source+';return stroke')(),check=(v,m)=>{if(!v)throw Error(m)};
 const render=(points,tool='pen')=>{let ops=[];const ctx={save(){},restore(){},beginPath(){},arc(...x){ops.push(['arc',...x])},fill(){ops.push(['fill',this.globalAlpha])},moveTo(){},lineTo(){},stroke(){ops.push(['stroke',this.lineWidth,this.globalAlpha])}};let s={tool,color:'#123456',width:4,points};const before=JSON.stringify(s);paint(ctx,s);check(JSON.stringify(s)===before,'Ink samples changed');return ops};
 const tap=[[10,20,1,.8],[10,20,2,0]];
 const a=render(tap);check(a.length===2&&a[0][0]==='arc'&&Math.abs(a[0][3]-2.42)<1e-8,'Tap did not render as pressure-aware dot');
 const b=render(tap,'marker');check(b.length===2&&b[0][0]==='arc'&&b[1][1]===.29,'Marker tap opacity');
 check(render([[10,20,1,.5]]).length===2,'Single sample regression');
 check(render([[10,20,1,.5],[10,20,2,.5],[30,40,3,.5]]).filter(x=>x[0]==='stroke').length===1,'Redundant zero-length stroke');
 check(render([[10,20,1,.5],[30,40,2,.5]],'marker').length===1,'Normal marker path changed');
 check(render([]).length===0,'Empty ink rendered');
 return {cases:6};
}
console.log('Tap regression passed',run(html.slice(html.indexOf('function stroke(c,s)'),html.indexOf('\nlet framePending',html.indexOf('function stroke(c,s)')))));
