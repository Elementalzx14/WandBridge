async req => {
  const all=(s,p=document)=>[...p.querySelectorAll(s)], txt=e=>(e?.textContent||'').trim().replace(/\s+/g,' ');
  const shown=e=>e&&e.getClientRects().length&&getComputedStyle(e).visibility!=='hidden';
  const wait=ms=>new Promise(r=>setTimeout(r,ms));
  const games=all('button.sidebar-game-row').filter(b=>{
    const icon=b.querySelector('.sidebar-game-row-image');
    const img=icon?.querySelector?.('img')||icon;
    const paths=[icon?.style?.backgroundImage,img?.currentSrc,img?.src];
    return paths.some(path=>typeof path==='string'&&path.includes('/'+req.app+'/'));
  });
  const gameName=b=>txt(b.querySelector('.sidebar-game-row-title'));
  const choices=[...new Set(games.map(gameName).filter(Boolean))];
  const headings=all('h1').filter(shown);
  const offer=headings.find(h=>txt(h)==='Game customization is free for 2 hours every day');
  const skip=offer&&all('button',offer.parentElement?.parentElement?.parentElement||offer).find(b=>shown(b)&&txt(b)==='Skip for now');
  if(skip){
    if(req.op==='select'&&req.game==='free-offer'){
      skip.click();return {phase:'opening',message:'Returning to your game…'};
    }
    return {phase:'free',message:txt(offer)};
  }
  const title=txt(headings.find(h=>choices.includes(txt(h)))||document.querySelector('h1'));
  let game=choices.includes(title)?title:'';
  const result=(phase,message,more={})=>({phase,message,choices,game,...more});
  if(!games.length) {
    const welcome=document.body.innerText.includes('Already have an account?');
    if(!welcome&&req.elapsed>75)return result('unmatched','No matching Steam edition found in Wand. Check its library in window mode.');
    return result(welcome?'login':'waiting',welcome?'Open Show Wand window to check sign-in.':'Waiting for Wand to find this Steam game.');
  }
  if(req.op==='select'){
    const matches=games.filter(b=>gameName(b)===req.game);
    if(matches.length>1)return result('blocked','Multiple editions have the same name. Open Show Wand window.');
    const item=matches[0];
    if(!item)return result('choose','Choose the game in Wand.');
    item.click();return result('opening','Opening '+req.game);
  }
  let rows=all('[data-mod-type]').filter(r=>r.querySelector('[data-part=name]'));
  const pending=globalThis.__wandBridgePending;
  const same=pending&&pending.app===req.app&&pending.game===game;
  if(same&&!rows.length&&Date.now()-pending.time<30000)
    return result('loading','Waiting for Wand to restore the trainer view…');
  if(game&&!rows.length&&req.elapsed>75)return result('unmatched','No trainer controls found for this edition. Check Wand in window mode.');
  if(!game||!rows.length)return result('choose','Select the game to show its trainer.');
  const label=b=>(b.innerText?.trim()||b.ariaLabel||b.getAttribute?.('aria-label')||'').trim();
  const playable=b=>!b.disabled&&b.getAttribute?.('aria-disabled')!=='true';
  const plays=all('button').filter(b=>shown(b)&&/^play$/i.test(label(b)));
  const play=plays[0];
  const dialog=all('[role=dialog],dialog[open],[role=alertdialog]').find(shown);
  const error=document.body.innerText.includes('trouble loading the mods');
  if(dialog||error)return result('blocked',error?'Trainer failed to load. Open Show Wand window for details.':'Wand needs attention. Open Show Wand window to review the dialog.');
  const category=r=>{
    let e=r;
    for(let i=0;i<8&&e;i++,e=e.parentElement){
      const s=e.previousElementSibling?.innerText?.trim();
      if(s&&s.length<32&&!s.includes('\n')&&!/^(Pin|Apply|F\d+)$/i.test(s)&&!e.previousElementSibling.querySelector('[data-mod-type]'))return s;
    }
    return 'Mods';
  };
  const describe=(r,id)=>{
    const name=txt(r.querySelector('[data-part=name]')), kind=r.dataset.modType;
    const field=r.querySelector('input[role=switch],input[role=spinbutton],input[role=slider],input[type=range]');
    const apply=all('button',r).find(b=>/^(Set|Add|Subtract|Apply)$/i.test(b.ariaLabel||txt(b)));
    const ctrl=kind==='button'?apply:field;
    const min=field?.getAttribute('aria-valuemin'),max=field?.getAttribute('aria-valuemax');
    return {id,name,kind,group:category(r),disabled:!ctrl||ctrl.disabled||ctrl.getAttribute('aria-disabled')==='true'||(kind==='number'&&(apply?apply.disabled:!r.querySelector('button[aria-label=Increase]'))),checked:!!field?.checked,
        value:field?.value??'',min,max,verb:apply?.ariaLabel||'Apply'};
  };
  const key=r=>JSON.stringify([r.dataset.modType,txt(r.querySelector('[data-part=name]'))]);
  const normal=new Set(rows.filter(r=>category(r)!=='Pinned').map(key));
  rows=rows.filter(r=>category(r)!=='Pinned'||!normal.has(key(r)));
  const items=rows.map(describe);
  const stops=all('button[aria-label="Stop playing"]').filter(shown);
  if(plays.length>1||stops.length>1||games.filter(b=>gameName(b)===game).length!==1)
    return result('blocked','More than one match. Open Show Wand window and choose the edition there.');
  const stop=stops[0];
  const ready=stop&&items.some(x=>!x.disabled)&&!play;
  if(same&&(pending.stop?!!play&&!stop:ready))delete globalThis.__wandBridgePending;
  else if(same){
    if(Date.now()-pending.time<30000)
      return result('loading',pending.stop?'Waiting for Wand to stop…':'Waiting for Wand to confirm the trainer…');
    if(!pending.stop&&stop&&!play&&playable(stop)&&req.op!=='stop')
      return result('timeout','Wand shows a running session but no usable controls. Check Show Wand window.',{retry:'stop'});
    if(!stop&&!play)return result('blocked','No trainer action available. Open Show Wand window.');
    if(req.op!=='start'&&req.op!=='stop')
      return result('timeout','Wand did not confirm. Check Show Wand window before retrying.',{retry:pending.stop?'stop':'start'});
  }
  if(req.op==='start'||req.op==='stop'){
    const stopping=req.op==='stop';
    const target=stopping?stop:play;
    if(req.game!==game)return result('changed','The selected edition changed. Choose again.');
    if(!target||!playable(target)||(stopping?!!play:!!stop))
      return result('blocked','Wand is not ready for this action. Open Show Wand window.');
    globalThis.__wandBridgePending={app:req.app,game,time:Date.now(),stop:stopping};
    target.click();
    return result('loading',stopping?'Stopping trainer…':'Starting the trainer…');
  }
  if(!ready&&play&&!playable(play))return result('blocked','Play is disabled in Wand. Open Show Wand window to check why.');
  if(!ready&&!play&&req.elapsed>120)return result('blocked','Trainer unavailable. Open Show Wand window.');
  if(!ready)return result(play&&!stop?'ready':'loading',play&&!stop?'Start when you’re ready to use your playtime.':'Waiting for the trainer…',{items});
  let note='';
  if(req.op==='change'){
    const m=items[req.id],r=rows[req.id];
    if(!m||m.disabled||game!==req.game||m.name!==req.name||m.kind!==req.kind)return result('changed','Controls changed. Refresh before retrying.');
    const field=r.querySelector('input[role=switch],input[role=spinbutton],input[role=slider],input[type=range]');
    const apply=()=>all('button',r).find(b=>/^(Set|Add|Subtract|Apply)$/i.test(b.ariaLabel||txt(b)));
    if(m.kind==='toggle'&&typeof req.value==='boolean'){
      if(m.checked!==req.value)r.querySelector('label[data-scope=switch]').click();
      await wait(300);
      if(field.checked!==req.value)note='Wand did not confirm the switch.';
    }else if(m.kind==='button'&&req.confirm===true){
      apply().click();note='Requested '+m.name;await wait(200);
    }else if(['number','slider'].includes(m.kind)&&req.confirm===true){
      const n=req.value;
      if(!Number.isFinite(n)||(m.min!=null&&n<Number(m.min))||(m.max!=null&&n>Number(m.max)))return result('changed','Outside the allowed range.');
      field.focus();
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype,'value').set.call(field,String(n));
      field.dispatchEvent(new Event('input',{bubbles:true}));
      await wait(120);field.blur();await wait(220);
      if(!field.isConnected||Number(field.value.replace(/,/g,''))!==n)note='Wand did not accept that value.';
      else if(m.kind==='number'&&apply()){
        const b=apply();
        if(b&&!b.disabled){b.click();note='Requested '+m.name;await wait(200);}
        else note='Wand did not enable Apply.';
      }
    }else note='Unsupported control.';
  }
  return result('active',note,{items:rows.map(describe)});
}
