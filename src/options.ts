export type Disk="bridge"|"legacy"|"custom"|"default"|"unknown";
export type Game={id:number,name:string,cmd:string,legacy:string[]};
export type Snapshot=Record<string,Disk>|null;
export function account(){
  try{
    const id=App.GetCurrentUser().strSteamID;
    if(!/^\d{17}$/.test(id))return 0;
    return Number(BigInt(id)&0xffffffffn);
  }catch{return 0}
}
export function remember(who:number,id:number,enabled?:boolean){
  if(!who)return false;
  const key="wand-bridge:selected:"+who+":"+id;
  try{
    if(enabled===true)localStorage.setItem(key,"1");
    if(enabled===false)localStorage.removeItem(key);
    return localStorage.getItem(key)==="1";
  }catch{return false}
}
export function currentGame(){
  try{return Number(SteamUIStore.MainRunningAppID)||0}catch{return 0}
}
export function disk(data:Snapshot,id:number):Disk{
  return data?(data[id]||"default"):"unknown";
}
export function classify(g:Game,value:string|undefined):Disk{
  return value===undefined?"unknown":value===""?"default":value===g.cmd?"bridge":g.legacy.includes(value)?"legacy":"custom";
}
export function switchOn(live:Disk){
  return live==="bridge"||live==="legacy";
}
export function observe(id:number,update:(value:string)=>void,apps=SteamClient.Apps){
  let active=true;
  const sub=apps.RegisterForAppDetails(id,d=>{
    if(active&&typeof d.strLaunchOptions==="string")update(d.strLaunchOptions);
  });
  return ()=>{active=false;sub.unregister()};
}
export function describe(live:Disk,saved:Disk){
  if(live==="custom"||saved==="custom")return "Custom launch options preserved";
  if(live==="unknown")return "Waiting for Steam";
  if(saved==="unknown")return "Cannot verify saved options";
  if(live==="bridge"&&saved!=="bridge")return "On in Steam · Waiting for disk save";
  if(live==="default"&&saved==="bridge")return "Off in Steam · Bridge still on disk";
  if(live!==saved)return "Steam and saved settings differ";
  if(live==="legacy")return "Legacy launcher · Update recommended";
  return live==="bridge"?"Verified · Saved by Steam":"Standard Steam launch";
}
export async function save(g:Game,enable:boolean,expected:string,who:number,
  read:()=>string|undefined,fetch:()=>Promise<Snapshot>,write:(v:string)=>void,
  user=account,wait=(ms:number)=>new Promise<void>(r=>setTimeout(r,ms))){
  const prev=classify(g,expected);
  const goal=enable?"bridge":"default";
  const target=enable?g.cmd:"";
  if(!who||prev==="custom")return "Cannot safely change this setting.";
  const before=disk(await fetch(),g.id);
  if(before==="custom"||before==="unknown")return "Saved options unavailable or custom. Nothing changed.";
  if(user()!==who||read()!==expected)return "Steam settings changed. Check again.";
  write(target);
  for(let i=0;i<10;i++){
    await wait(i<3?400:1100);
    if(user()!==who)return "Steam account changed. Check again.";
    const stored=disk(await fetch(),g.id);
    const value=read();
    if(user()!==who||stored==="custom"||classify(g,value)==="custom")return "Settings changed. Check again.";
    if(value===target&&stored===goal)return "";
    if(i===9){
      if(value===target||stored===goal)return describe(classify(g,value),stored);
      return "Steam did not apply the change. Recheck or try again.";
    }
  }
  return "";
}


export function setupStep(percent:number){
  const titles=["Checking your Deck","Getting prerequisites","Preparing Proton","Setting up .NET","Installing Wand","Finishing setup"];
  const index=[5,40,52,78,96].filter(mark=>percent>=mark).length;
  return {step:index+1,title:titles[index]};
}
export function duration(seconds:number){
  return Math.floor(seconds/60)+":"+String(seconds%60).padStart(2,"0");
}
