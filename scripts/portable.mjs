// Capture a shot in a new directory. No endpoint listens on the network.
import fs from 'node:fs';
import path from 'node:path';
import {createRequire} from 'node:module';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
const [project,id,offset,count,output]=process.argv.slice(2);
if(!project||!output||![+id,+offset,+count].every(Number.isSafeInteger)||+id<1||+offset<0||+count<1)
  throw Error('node portable.mjs PROJECT SHOT_ID LOCAL_FRAME COUNT NEW_DIRECTORY');
const root=fs.realpathSync(project), out=path.resolve(output);
const modules=createRequire(path.join(root,'stage.mjs'));
const {chromium}=modules('playwright');
const three=path.resolve(path.dirname(modules.resolve('three')),'..');
const helper=fileURLToPath(new URL('./portable-browser.mjs',import.meta.url));
const stage=path.join(root,'stage.mjs');
if(!fs.existsSync(stage))throw Error('Expected stage.mjs in '+root);
fs.mkdirSync(out);
const browser=await chromium.launch({args:['--enable-gpu','--ignore-gpu-blocklist']});
try{
 const page=await browser.newPage(), sources={};
 const hash=b=>createHash('sha256').update(b).digest('hex');
 page.on('pageerror',e=>console.error(e.message));
 await page.route('**/*',r=>{
  const {origin,pathname}=new URL(r.request().url());
  if(origin!=='http://localhost')return r.abort();
  if(pathname==='/')return r.fulfill({contentType:'text/html',body:'<script type="importmap">'+JSON.stringify({imports:{three:'/three/build/three.module.js','three/addons/':'/three/examples/jsm/'}})+'</script>'});
  const key=pathname.slice(1);
  if(!/^[a-zA-Z0-9_./-]+\.m?js$/.test(key)||key.includes('..'))return r.abort();
  const base=key.startsWith('three/')?three:root;
  const file=key==='portable-browser.mjs'?helper:path.resolve(base,base===root?key:key.slice(6));
  if(file!==helper&&(!fs.existsSync(file)||!fs.realpathSync(file).startsWith(base+path.sep)))return r.abort();
  const body=fs.readFileSync(file);sources[key]=hash(body);
  return r.fulfill({body,contentType:'text/javascript'});
 });
 const cache=path.join(out,'scene.bin'), digest=createHash('sha256');
 await page.exposeFunction('storeScene',chunk=>{
   const b=Buffer.from(chunk,'base64');
   fs.appendFileSync(cache,b);digest.update(b);
 });
 await page.goto('http://localhost/');
 const result=await page.evaluate(async args=>(await import('/portable-browser.mjs')).capture(...args),[+id,+offset,+count]);
 if(result.bytes!==fs.statSync(cache).size)throw Error('Incomplete transfer');
 result.sources=sources;
 result.sha256=digest.digest('hex');
 fs.writeFileSync(path.join(out,'scene.json'),JSON.stringify(result),{flag:'wx'});
 console.log(JSON.stringify({id,offset,count,bytes:result.bytes,stats:result.stats}));
}finally{await browser.close()}
