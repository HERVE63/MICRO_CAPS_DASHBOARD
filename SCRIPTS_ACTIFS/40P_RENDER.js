// Render the existing application against a deterministic local DOM, without network.
const fs=require('fs'),vm=require('vm');
async function main(){
 const [kind,source,input]=process.argv.slice(2);
 if(kind==='momentum'){
  const html=fs.readFileSync(source,'utf8');
  const initial=html.match(/<script id="initial" type="application\/json">([\s\S]*?)<\/script>/)[1];
  const code=html.match(/<\/script>\s*<script>([\s\S]*?)let refreshing=false;/)[1];
  const els={initial:{textContent:initial}};
  const document={getElementById(id){return els[id]??=({innerHTML:'',textContent:'',value:'',href:'',replaceChildren(){}})}};
  vm.runInNewContext(code+'\nrender();',{document,console},{timeout:10000});
  delete els.initial;
  console.log(JSON.stringify(els));
 }else if(kind==='jumeau'){
  const data=JSON.parse(fs.readFileSync(input,'utf8')),view={},status={};
  const document={getElementById(id){return id==='view'?view:status}};
  vm.runInNewContext(fs.readFileSync(source,'utf8'),{document,fetch:async()=>({ok:true,json:async()=>data}),AbortSignal,Date});
  await new Promise(resolve=>setImmediate(resolve));
  if(!view.innerHTML||!status.textContent)throw Error('Rendu incomplet');
  console.log(JSON.stringify({view:view.innerHTML,status:status.textContent}));
 }else throw Error('Type de rendu inconnu');
}
main().catch(e=>{console.error(e.message);process.exit(1)});
