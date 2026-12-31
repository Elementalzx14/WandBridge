const test=require('node:test'),assert=require('node:assert/strict');
const ts=require('typescript'),fs=require('node:fs'),vm=require('node:vm');
const mod={},storage=new Map();
vm.runInNewContext(ts.transpile(fs.readFileSync(__dirname+'/src/options.ts','utf8'),{target:ts.ScriptTarget.ES2020,module:ts.ModuleKind.CommonJS}),{exports:mod,localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});
const g={id:21,cmd:'bridge 21',name:'fixture',legacy:['old']};
function setup(){
 const state={live:'',stored:{},writes:[],account:17,step:0};
 state.save=(enable=true,expected='')=>mod.save(g,enable,expected,17,()=>state.live,async()=>state.stored,
 v=>state.writes.push(v),()=>state.account,async()=>state.tick?.(++state.step));
 return state;
}
test('only exact live and disk matches are verified',()=>{
 for(const a of ['bridge','unknown','default','custom','legacy'])
 for(const b of ['bridge','unknown','default','custom','legacy'])
 assert.equal(mod.describe(a,b).startsWith('Verified'),a==='bridge'&&b==='bridge');
});
test('delayed save verifies after both signals',async()=>{
 const s=setup();s.tick=i=>{s.live=g.cmd;if(i===5)s.stored[21]='bridge'};
 assert.equal(await s.save(),'');assert.equal(s.step,5);assert.deepEqual(s.writes,[g.cmd]);
});
test('ignored write reports failure without replaying a stale request',async()=>{
 const s=setup();assert.match(await s.save(),/did not apply/);assert.equal(s.writes.length,1);
});
test('live change without disk cannot pass',async()=>{
 const s=setup();s.tick=()=>s.live=g.cmd;assert.match(await s.save(),/Waiting for disk/);
});
test('external settings and unavailable disk are preserved',async()=>{
 for(const [live,stored] of [['mine',{}],['',{21:'custom'}],['',null]]){
 const s=setup();s.live=live;s.stored=stored;assert.ok(await s.save());assert.equal(s.writes.length,0)}
});
test('account switch cancels retry',async()=>{
 const s=setup();s.tick=()=>s.account=20;assert.match(await s.save(),/account changed/);assert.equal(s.writes.length,1);
});
test('remembered choices stay scoped to the current account and game',()=>{
 assert.equal(mod.remember(1,55,true),true);
 assert.equal(mod.remember(2,55),false);
 assert.equal(mod.remember(1,56),false);
 assert.equal(mod.remember(1,55,false),false);
});
test('disable awaits removal',async()=>{
 const s=setup();s.live=g.cmd;s.stored[21]='bridge';s.tick=()=>{s.live='';s.stored={}};
 assert.equal(await s.save(false,g.cmd),'');assert.deepEqual(s.writes,['']);
});

test('delayed disk save leaves live switch on and verifies later',async()=>{
 const s=setup();s.tick=()=>s.live=g.cmd;await s.save();
 const live=mod.classify(g,s.live);assert.equal(mod.switchOn(live),true);
 assert.match(mod.describe(live,mod.disk(s.stored,21)),/Waiting for disk/);
 s.stored[21]='bridge';assert.match(mod.describe(live,mod.disk(s.stored,21)),/^Verified/);
 assert.equal(s.writes.length,1);
});
test('disk-only enable never claims verified',async()=>{
 const s=setup();s.tick=()=>s.stored[21]='bridge';
 assert.match(await s.save(),/Off in Steam/);assert.equal(mod.switchOn('default'),false);
});
test('late old subscription cannot replace fresh app details',()=>{
 const events=[];let live;const apps={RegisterForAppDetails(id,cb){events.push(cb);return {unregister(){}}}};
 const start=()=>mod.observe(21,v=>live=v,apps);
 const stop=start();events[0]({strLaunchOptions:''});stop();start();
 events[1]({strLaunchOptions:g.cmd});events[0]({strLaunchOptions:''});
 assert.equal(live,g.cmd);
});
test('removal waiting on disk stays off',async()=>{
 const s=setup();s.live=g.cmd;s.stored[21]='bridge';s.tick=()=>s.live='';
 assert.match(await s.save(false,g.cmd),/Off in Steam/);assert.equal(mod.switchOn(mod.classify(g,s.live)),false);
});


test('one game toggle immediately requests one save in either direction',()=>{
 const source=fs.readFileSync(__dirname+'/src/index.tsx','utf8').split('function Entry(')[1].split('type Mod=')[0];
 const js=ts.transpile('function Entry('+source,{jsx:ts.JsxEmit.React,target:ts.ScriptTarget.ES2020},'entry.tsx');
 for(const initial of ['default','bridge','custom']){
  let field,index=0;
  const calls=[];
  const ctx={...mod,account:()=>17,remember:()=>false,useEffect:()=>{},useRef:current=>({current}),
   useState:value=>[index++===0?(initial==='bridge'?g.cmd:initial==='custom'?'mine':''):value,()=>{}],
   React:{createElement:(type,props)=>{if(type==='toggle')field=props}},PanelSectionRow:'row',ToggleField:'toggle',
   save:async(game,enable)=>{calls.push([game.id,enable]);return ''}};
  vm.runInNewContext(js,ctx);
  ctx.Entry({g,ready:true,saved:initial,verify:async()=>({})});
  assert.equal(field.disabled,initial==='custom');
  field.onChange(!field.checked);
  field.onChange(!field.checked);
  assert.deepEqual(calls,initial==='custom'?[]:[[g.id,initial==='default']]);
 }
});
test('setup stages label milestones rather than guessing completion',()=>{
 for(const [at,step] of [[1,1],[5,2],[36,2],[40,3],[52,4],[66,4],[76,4],[78,5],[96,6],[100,6]])
 assert.equal(mod.setupStep(at).step,step);
 assert.equal(mod.duration(331),'5:31');
 assert.equal(mod.duration(60),'1:00');
});
