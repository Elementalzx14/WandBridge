const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const source=require('fs').readFileSync(__dirname+'/controls.js','utf8');
function fixture(){
  const title='A New Game';
  const field={checked:false,disabled:false,getAttribute:()=>null};
  const el={getClientRects:()=>[{}],click(){this.clicks=(this.clicks||0)+1}};
  const stop={...el},play={...el,innerText:'Play'};
  const sidebar={...el,querySelector:s=>s.endsWith('image')?{style:{backgroundImage:'url("/steam_community/987654/client_icon/icon.webp")'}}:{textContent:title}};
  const row=group=>({dataset:{modType:'toggle'},previousElementSibling:{innerText:group,querySelector:()=>null},
    querySelector:s=>s.includes('name')?{textContent:'Extra lives'}:s.startsWith('label')?{click(){field.checked=!field.checked}}:field,
    querySelectorAll:()=>[]});
  const selectors={'button.sidebar-game-row':[sidebar],'[data-mod-type]':[row('Pinned'),row('Player')],button:[play]};
  const doc={body:{innerText:''},querySelectorAll:s=>selectors[s]||[],querySelector:()=>({textContent:title})};
  let now=0;const run=vm.runInNewContext('('+source+')',{Date:{now:()=>now},document:doc,getComputedStyle:()=>({visibility:'visible'}),setTimeout:f=>f()});
  return {advance:n=>now+=n,doc,selectors,play,stop,field,sidebar,run:args=>run({app:'987654',game:title,op:'status',...args}),
    activate(){selectors.button=[];selectors['button[aria-label="Stop playing"]']=[stop]}};
}
test('unknown AppID and partial IDs never select a trainer',async()=>{
  const f=fixture();
  assert.equal((await f.run({op:'start',app:'98765',elapsed:80})).phase,'unmatched');
  assert.equal(f.play.clicks,undefined);
});
test('missing sign-in is distinct from no match',async()=>{
  const f=fixture(); f.doc.body.innerText='Already have an account?';
  assert.equal((await f.run({app:'1',elapsed:90})).phase,'login');
});
test('generic matching, pinned deduplication and explicit start',async()=>{
  const f=fixture();const status=await f.run({});
  assert.equal(status.phase,'ready');assert.equal(status.items.length,1);assert.equal(status.items[0].group,'Player');
  assert.equal(f.play.clicks,undefined);
  await f.run({op:'start',game:'different'});assert.equal(f.play.clicks,undefined);
  await f.run({op:'start'});assert.equal(f.play.clicks,1);
});
test('requires playing indicator before active',async()=>{
  const f=fixture();f.selectors.button=[];
  assert.notEqual((await f.run({})).phase,'active');
  f.activate();assert.equal((await f.run({})).phase,'active');
  await f.run({op:'stop'});assert.equal(f.stop.clicks,1);
});
test('stale selection cannot change the wrong field',async()=>{
  const f=fixture();f.activate();
  const action={op:'change',id:0,name:'Old title',kind:'toggle',value:true};
  await f.run(action);assert.equal(f.field.checked,false);
  await f.run({...action,name:'Extra lives'});assert.equal(f.field.checked,true);
});
test('trainer error stops actions',async()=>{
  const f=fixture();f.doc.body.innerText='We are having trouble loading the mods';
  assert.equal((await f.run({op:'start'})).phase,'blocked');assert.equal(f.play.clicks,undefined);
});
test('missing controls expire to actionable status',async()=>{
  const f=fixture();f.selectors['[data-mod-type]']=[];
  assert.equal((await f.run({elapsed:82})).phase,'unmatched');
});

test('free offer waits for explicit skip',async()=>{
  const f=fixture(),skip={...f.play,textContent:'Skip for now'};
  f.selectors.h1=[{...f.play,textContent:'Game customization is free for 2 hours every day',querySelectorAll:()=>[skip]}];
  assert.equal((await f.run({})).phase,'free');
  assert.equal(skip.clicks,undefined);
  assert.equal((await f.run({op:'select',game:'free-offer'})).phase,'opening');
  assert.equal(skip.clicks,1);
  assert.equal(f.play.clicks,undefined);
});

test('a delayed start stays pending across polls and cannot double click',async()=>{
  const f=fixture();
  await f.run({op:'start'});
  assert.equal((await f.run({})).phase,'loading');
  await f.run({op:'start'});
  assert.equal(f.play.clicks,1);
  f.activate();
  assert.equal((await f.run({})).phase,'active');
});
test('timeout gives explicit retry without automatically spending playtime',async()=>{
  const f=fixture();
  await f.run({op:'start'});
  f.advance(31000);
  const r=await f.run({});
  assert.equal(r.phase,'timeout');
  assert.equal(r.retry,'start');
  assert.equal(f.play.clicks,1);
  await f.run({op:'start'});
  assert.equal(f.play.clicks,2);
});
test('disabled, duplicate and modal actions cannot start',async()=>{
  for(const issue of ['aria','duplicate','dialog','disabled']){
    const f=fixture();
    if(issue==='aria')f.play.getAttribute=k=>k==='aria-disabled'?'true':null;
    if(issue==='disabled')f.play.disabled=true;
    if(issue==='duplicate')f.selectors.button.push({...f.play});
    if(issue==='dialog')f.selectors['[role=dialog],dialog[open],[role=alertdialog]']=[f.stop];
    assert.equal((await f.run({op:'start'})).phase,'blocked');
    assert.equal(f.play.clicks,undefined);
  }
});
test('unrelated editions and names never replace the exact Steam ID',async()=>{
  for(const [id,title] of [['721','Example RPG'],['84312','Distant Moon Deluxe'],['9988001','星の舟']]){
    const f=fixture();
    f.selectors['button.sidebar-game-row'].push({...f.sidebar,querySelector:s=>s.endsWith('image')?
      {style:{backgroundImage:'url("/steam_community/'+id+'/client_icon/icon.webp")'}}:{textContent:title}});
    f.doc.querySelector=()=>({textContent:title});
    f.play.innerText='';
    f.play.ariaLabel='Play';
    assert.equal((await f.run({app:id,game:title})).phase,'ready');
    await f.run({app:id,game:title,op:'start'});
    assert.equal(f.play.clicks,1);
    f.activate();
    assert.equal((await f.run({app:id,game:title})).phase,'active');
  }
});
test('duplicate title for a single app is ambiguous',async()=>{
  const f=fixture();
  f.selectors['button.sidebar-game-row'].push({...f.sidebar});
  assert.equal((await f.run({op:'start'})).phase,'blocked');
  assert.equal(f.play.clicks,undefined);
});

test('image-based game artwork matches the complete ID only',async()=>{
  const f=fixture();
  f.sidebar.querySelector=s=>s.endsWith('image')?{src:'https://example.invalid/apps/987654/icon.jpg'}:{textContent:'A New Game'};
  assert.equal((await f.run({})).phase,'ready');
  assert.notEqual((await f.run({app:'98765'})).phase,'ready');
});
test('temporarily missing controls do not cancel a start',async()=>{
  const f=fixture();
  await f.run({op:'start'});
  f.selectors['[data-mod-type]']=[];
  assert.equal((await f.run({elapsed:90})).phase,'loading');
});
test('unusable active trainer offers stop instead of another play',async()=>{
  const f=fixture();
  await f.run({op:'start'});
  f.activate();f.field.disabled=true;f.advance(32000);
  assert.equal((await f.run({})).retry,'stop');
  await f.run({op:'stop'});
  assert.equal(f.stop.clicks,1);
  assert.equal(f.play.clicks,1);
});
